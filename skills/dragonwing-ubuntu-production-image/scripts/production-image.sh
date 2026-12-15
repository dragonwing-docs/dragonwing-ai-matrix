#!/usr/bin/env bash
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
#
# Customize Canonical's preinstalled Ubuntu image for Dragonwing boards inside a chroot, producing
# one production image (a "golden image") that QDL flashes onto many boards.
#
# Run as root on a Linux machine: an arm64 machine (a spare Dragonwing board works) runs the
# image's programs natively; an x86_64 machine needs qemu-user-static.
#
#   production-image.sh check
#   production-image.sh grow     <image.img> <size>          add <size> (e.g. 6G) to the root partition
#   production-image.sh mount    <image.img> <mnt>           attach, mount and guard the chroot
#   production-image.sh add-user <mnt>                       create the image's cloud-init default user
#   production-image.sh run      <mnt> <script> [args...]    run a host script inside the chroot as root
#   production-image.sh shell    <mnt>                       interactive root shell inside the chroot
#   production-image.sh finalize <mnt> <manifest-out>        remove guards and per-device identity
#   production-image.sh dtb      <mnt> <stock-dtb.bin> <out-dtb.bin> [--model "<model>"]
#   production-image.sh umount   <mnt>
#
# The image layout this expects (Canonical's Dragonwing x15 images): a GPT disk with 4096-byte
# sectors and three partitions, system-boot (ESP, /boot/efi), persist (/var/persist) and writable
# (/). Anything else is refused.

set -euo pipefail

SECTOR=4096
MARK='# production-image.sh guard'
GUARDED=(reboot poweroff halt shutdown)
CHROOT_PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

die() { printf 'production-image: %s\n' "$*" >&2; exit 1; }
say() { printf '==> %s\n' "$*"; }
need_root() { [ "$(id -u)" -eq 0 ] || die "run as root: sudo $0 $*"; }
need() { command -v "$1" >/dev/null 2>&1 || die "missing '$1' (sudo apt install $2)"; }

in_chroot() {
	local mnt=$1; shift
	chroot "$mnt" /usr/bin/env -i HOME=/root TERM="${TERM:-dumb}" PATH="$CHROOT_PATH" \
		LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive "$@"
}

check_binfmt() {
	[ "$(uname -m)" = aarch64 ] && return 0
	local f=/proc/sys/fs/binfmt_misc/qemu-aarch64
	[ -r "$f" ] || die "this $(uname -m) host cannot run arm64 programs: sudo apt install qemu-user-static"
	grep -q '^enabled' "$f" || die "the qemu-aarch64 binfmt handler is disabled"
	# F (fix-binary) lets the chroot use the host's emulator without copying it into the image.
	grep -q '^flags:.*F' "$f" || die "the qemu-aarch64 binfmt handler lacks the F flag; use Ubuntu's qemu-user-static package"
}

# Attach an image with 4096-byte sectors and partition scanning; print the loop device.
attach() {
	local img=$1 loop i
	[ -z "$(losetup -j "$img")" ] || die "$img is already attached ($(losetup -j "$img")); run umount first"
	loop=$(losetup --find --show --sector-size "$SECTOR" --partscan "$img")
	for i in $(seq 50); do [ -b "${loop}p3" ] && break; sleep 0.1; done
	if [ "$(blkid -s LABEL -o value "${loop}p1" 2>/dev/null)" != system-boot ] ||
		[ "$(blkid -s LABEL -o value "${loop}p2" 2>/dev/null)" != persist ] ||
		[ "$(blkid -s LABEL -o value "${loop}p3" 2>/dev/null)" != writable ] ||
		[ -b "${loop}p4" ]; then
		losetup -d "$loop"
		die "$img is not a Canonical Dragonwing image (expected system-boot, persist, writable on 4096-byte sectors)"
	fi
	printf '%s\n' "$loop"
}

loop_of() {
	local mnt=$1
	[ -f "$mnt/run/production-image.loop" ] || die "$mnt is not mounted by this script (no $mnt/run/production-image.loop)"
	cat "$mnt/run/production-image.loop"
}

boot_kernel() {
	# The kernel grub boots first, read the same way the image's zzz-update-dtb kernel hook does.
	local mnt=$1 ver
	ver=$(grep -m1 -o '/boot/vmlinuz-[^ ]*' "$mnt/boot/grub/grub.cfg" 2>/dev/null) || die "no kernel in $mnt/boot/grub/grub.cfg"
	ver=${ver#/boot/vmlinuz-}
	[ -f "$mnt/boot/vmlinuz-$ver" ] || die "grub.cfg boots $ver but $mnt/boot/vmlinuz-$ver is missing"
	printf '%s\n' "$ver"
}

cmd_check() {
	need losetup util-linux; need findmnt util-linux; need fstrim util-linux; need blkid util-linux
	need parted parted; need e2fsck e2fsprogs; need resize2fs e2fsprogs; need chroot coreutils
	grep -q -- --sector-size <<<"$(losetup --help)" || die "losetup is too old for --sector-size"
	check_binfmt
	say "host $(uname -m): ready (run the commands below as root)"
}

cmd_grow() {
	[ "$#" -eq 2 ] || die "usage: grow <image.img> <size>"
	local img=$1 size=$2 loop rc
	need_root grow; [ -f "$img" ] || die "no such image: $img"
	[[ $size =~ ^[0-9]+[MG]$ ]] || die "size must look like 6G or 512M"
	say "adding $size to $img"
	truncate -s +"$size" "$img"
	loop=$(attach "$img")
	# -f answers "fix" when parted sees the backup GPT is no longer at the end of the disk.
	parted -s -f "$loop" resizepart 3 100% || { losetup -d "$loop"; die "parted could not grow partition 3"; }
	partx -u "$loop" 2>/dev/null || true
	rc=0; e2fsck -f -p "${loop}p3" || rc=$?
	[ "$rc" -le 1 ] || { losetup -d "$loop"; die "e2fsck failed ($rc) on the root filesystem"; }
	resize2fs "${loop}p3"
	losetup -d "$loop"
	say "grown; the board grows the root filesystem again to fill its storage on first boot (cloud-init growpart)"
}

cmd_mount() {
	[ "$#" -eq 2 ] || die "usage: mount <image.img> <mnt>"
	local img=$1 mnt=$2 loop x
	need_root mount; [ -f "$img" ] || die "no such image: $img"
	check_binfmt
	mkdir -p "$mnt"; mnt=$(cd "$mnt" && pwd)
	! mountpoint -q "$mnt" || die "$mnt is already a mount point"
	[ -z "$(ls -A "$mnt")" ] || die "$mnt is not empty"
	loop=$(attach "$img")
	trap 'say "mount failed part-way; clean up with: sudo umount -R $mnt; sudo losetup -d $loop"' ERR
	mount "${loop}p3" "$mnt"
	mount "${loop}p1" "$mnt/boot/efi"
	mount "${loop}p2" "$mnt/var/persist"
	# Fresh proc and a read-only sysfs, not the host's: package scripts (grub-install) must not
	# reach the host's EFI variables.
	mount -t proc proc "$mnt/proc"
	mount -t sysfs -o ro sysfs "$mnt/sys"
	# /dev from the host (update-grub needs the loop partition nodes), made a slave so nothing
	# mounted below it leaks back. /dev/disk is hidden: on a Dragonwing build host, the image's
	# kernel hook would otherwise write the image's device tree into the HOST's dtb_a partition.
	mount --bind /dev "$mnt/dev"; mount --make-rslave "$mnt/dev"
	mount --bind /dev/pts "$mnt/dev/pts"
	[ -d "$mnt/dev/disk" ] && mount -t tmpfs -o mode=755,size=64k tmpfs "$mnt/dev/disk"
	# A private /run: nothing in it is saved into the image, and the host's systemd socket is not
	# visible, so a stray "systemctl reboot" cannot reach the build host.
	mount -t tmpfs -o mode=755 tmpfs "$mnt/run"
	mkdir -p "$mnt/run/lock" "$mnt/run/systemd/resolve"; chmod 1777 "$mnt/run/lock"
	if [ -r /run/systemd/resolve/resolv.conf ]; then
		cp /run/systemd/resolve/resolv.conf "$mnt/run/systemd/resolve/stub-resolv.conf"
	else
		cp -L /etc/resolv.conf "$mnt/run/systemd/resolve/stub-resolv.conf"
	fi
	case "$(readlink "$mnt/etc/resolv.conf" || true)" in
		*run/systemd/resolve/stub-resolv.conf) ;;
		*) say "warning: the image's /etc/resolv.conf is not the systemd-resolved link; DNS may fail in the chroot" ;;
	esac
	printf '%s\n' "$loop" >"$mnt/run/production-image.loop"
	# Guards: no services start during apt (policy-rc.d exit 101), and reboot/poweroff are no-ops.
	if [ ! -e "$mnt/usr/sbin/policy-rc.d" ]; then
		printf '#!/bin/sh\n%s\nexit 101\n' "$MARK" >"$mnt/usr/sbin/policy-rc.d"
		chmod 755 "$mnt/usr/sbin/policy-rc.d"
	fi
	for x in "${GUARDED[@]}"; do
		[ -e "$mnt/usr/sbin/$x.production-image" ] && continue
		in_chroot "$mnt" dpkg-divert --local --rename --divert "/usr/sbin/$x.production-image" --add "/usr/sbin/$x" >/dev/null
		printf '#!/bin/sh\n%s\necho "production-image: %s ignored while building the image" >&2\nexit 0\n' "$MARK" "$x" >"$mnt/usr/sbin/$x"
		chmod 755 "$mnt/usr/sbin/$x"
	done
	trap - ERR
	say "mounted $img at $mnt (loop $loop)"
	df -h "$mnt" | tail -n1
	local kernels=() k
	for k in "$mnt"/boot/vmlinuz-*; do [ -e "$k" ] && kernels+=("${k##*/vmlinuz-}"); done
	say "kernels in the image: ${kernels[*]:-none}"
}

cmd_add_user() {
	[ "$#" -eq 1 ] || die "usage: add-user <mnt>"
	local mnt=$1 seed user groups g
	need_root add-user; loop_of "$mnt" >/dev/null
	seed="$mnt/var/lib/cloud/seed/nocloud/user-data"
	[ -f "$seed" ] || die "no cloud-init seed at $seed; this image does not create its user the expected way"
	user=$(awk '/^[[:space:]]*-[[:space:]]*name:/ { print $3; exit }' "$seed")
	groups=$(awk -v u="$user" '
		/^[[:space:]]*-[[:space:]]*name:/ { inuser = ($3 == u); next }
		inuser && /^[[:space:]]+groups:/   { sub(/^[^:]*:[[:space:]]*/, ""); gsub(/[[:space:]]/, ""); print; exit }
	' "$seed")
	[ -n "$user" ] && [ -n "$groups" ] || die "could not read the default user and groups from $seed"
	if in_chroot "$mnt" getent passwd "$user" >/dev/null; then say "$user already exists in the image"; return 0; fi
	for g in ${groups//,/ }; do
		in_chroot "$mnt" getent group "$g" >/dev/null || in_chroot "$mnt" groupadd "$g"
	done
	in_chroot "$mnt" useradd --create-home --shell /bin/bash --groups "$groups" "$user"
	say "created $user (groups $groups) with a locked password"
	say "at first boot cloud-init finds $user present and still applies the seed's password (expired) and sudo rule"
}

cmd_run() {
	[ "$#" -ge 2 ] || die "usage: run <mnt> <script> [args...]"
	local mnt=$1 script=$2 name; shift 2
	need_root run; loop_of "$mnt" >/dev/null
	[ -f "$script" ] || die "no such script: $script"
	name=$(basename "$script")
	mkdir -p "$mnt/root/production-image-run"
	cp "$script" "$mnt/root/production-image-run/$name"; chmod 755 "$mnt/root/production-image-run/$name"
	say "running $name inside the image"
	# shellcheck disable=SC2016 # $0 and $@ expand in the chroot's bash, not here
	in_chroot "$mnt" /bin/bash -c 'cd /root/production-image-run && exec "./$0" "$@"' "$name" "$@"
}

cmd_shell() {
	[ "$#" -eq 1 ] || die "usage: shell <mnt>"
	need_root shell; loop_of "$1" >/dev/null
	in_chroot "$1" /bin/bash -l
}

cmd_finalize() {
	[ "$#" -eq 2 ] || die "usage: finalize <mnt> <manifest-out>"
	local mnt=$1 manifest=$2 loop x kver uuid
	need_root finalize; loop=$(loop_of "$mnt")
	in_chroot "$mnt" apt-get clean
	rm -rf "$mnt/root/production-image-run"
	for x in "${GUARDED[@]}"; do
		[ -e "$mnt/usr/sbin/$x.production-image" ] || continue
		grep -q "$MARK" "$mnt/usr/sbin/$x" || die "/usr/sbin/$x was replaced by something else; inspect it"
		rm -f "$mnt/usr/sbin/$x"
		in_chroot "$mnt" dpkg-divert --local --rename --divert "/usr/sbin/$x.production-image" --remove "/usr/sbin/$x" >/dev/null
	done
	if [ -f "$mnt/usr/sbin/policy-rc.d" ] && grep -q "$MARK" "$mnt/usr/sbin/policy-rc.d"; then rm -f "$mnt/usr/sbin/policy-rc.d"; fi
	# Per-device identity: every board must generate its own on first boot.
	: >"$mnt/etc/machine-id"
	[ -L "$mnt/var/lib/dbus/machine-id" ] || rm -f "$mnt/var/lib/dbus/machine-id"
	rm -f "$mnt"/etc/ssh/ssh_host_*
	if [ -x "$mnt/usr/bin/cloud-init" ]; then in_chroot "$mnt" cloud-init clean --logs >/dev/null; fi
	rm -f "$mnt/root/.bash_history" "$mnt"/home/*/.bash_history
	find "$mnt/tmp" "$mnt/var/tmp" -mindepth 1 -delete
	for x in "$mnt"/root/.ssh/authorized_keys "$mnt"/home/*/.ssh/authorized_keys; do
		[ -e "$x" ] && say "note: ${x#"$mnt"} is baked into the image; every board will accept those keys"
	done
	# The image must still boot its own root filesystem with the kernel it will run.
	kver=$(boot_kernel "$mnt")
	uuid=$(blkid -s UUID -o value "${loop}p3")
	grep -q "root=UUID=$uuid" "$mnt/boot/grub/grub.cfg" || die "grub.cfg does not boot root UUID $uuid; do not flash this image"
	# shellcheck disable=SC2016 # dpkg-query expands these, not the shell
	in_chroot "$mnt" dpkg-query -W -f='${Package}\t${Version}\n' | sort >"$manifest"
	fstrim "$mnt" >/dev/null 2>&1 || true
	say "boot kernel: $kver (root=UUID=$uuid)"
	say "held packages: $(in_chroot "$mnt" apt-mark showhold | tr '\n' ' ')"
	say "package manifest: $manifest ($(wc -l <"$manifest" | tr -d ' ') packages)"
	say "now build dtb.bin for $kver with: $0 dtb $mnt <stock dtb.bin> <out dtb.bin>"
}

cmd_dtb() {
	[ "$#" -ge 3 ] || die "usage: dtb <mnt> <stock-dtb.bin> <out-dtb.bin> [--model \"<model>\"]"
	local mnt=$1 stock=$2 out=$3 model="" kver combined="" dir names=() overlays=() n d found
	local work m f i matched=-1 dtbs fat
	shift 3
	[ "${1:-}" = --model ] && { model=${2:?--model needs a value}; shift 2; }
	[ "$#" -eq 0 ] || die "unexpected argument: $1"
	need_root dtb; loop_of "$mnt" >/dev/null
	[ -f "$stock" ] || die "no stock dtb.bin at $stock (it comes with the flash bundle)"
	[ ! -e "$out" ] || die "$out exists; pick a new file name"
	kver=$(boot_kernel "$mnt")
	for dir in "/lib/firmware/$kver/device-tree/qcom" "/usr/lib/linux-image-$kver/qcom"; do
		[ -f "$mnt$dir/combined-dtb.dtb" ] && { combined="$dir/combined-dtb.dtb"; break; }
	done
	[ -n "$combined" ] || die "no combined-dtb.dtb for kernel $kver in the image"
	if [ -f "$mnt/etc/dt-overlays/overlays.conf" ]; then
		read -ra names <<<"$(sed 's/#.*//' "$mnt/etc/dt-overlays/overlays.conf" | tr '\n' ' ')"
	fi
	work=/run/production-dtb
	rm -rf "${mnt:?}$work"; mkdir -p "$mnt$work"
	if [ "${#names[@]}" -eq 0 ]; then
		cp "$mnt$combined" "$mnt$work/final-combined.dtb"
		say "no overlays in /etc/dt-overlays/overlays.conf: using kernel $kver's device trees unchanged"
	else
		in_chroot "$mnt" sh -c 'command -v fdtoverlay && command -v fdtget' >/dev/null ||
			die "overlays need device-tree-compiler inside the image (the board's kernel hook uses it on every kernel update): run 'apt-get install -y device-tree-compiler' in the chroot"
		# Same search order as the image's /etc/kernel/postinst.d/zzz-update-dtb.
		for n in "${names[@]}"; do
			found=""
			for d in /etc/dt-overlays /usr/lib/dt-overlays "/lib/firmware/$kver/device-tree/qcom" "/usr/lib/linux-image-$kver/qcom"; do
				[ -f "$mnt$d/$n" ] && { overlays+=("$d/$n"); found=1; break; }
			done
			[ -n "$found" ] || die "overlay $n from overlays.conf not found in the image"
		done
		in_chroot "$mnt" /usr/lib/dragonwing-defaults/extract-dtbs.py "$combined" "$work"
		dtbs=("$mnt$work"/[0-9]*.dtb)
		if [ -z "$model" ]; then
			printf 'production-image: overlays need --model; device trees in kernel %s:\n' "$kver" >&2
			for f in "${dtbs[@]}"; do printf '  %s\n' "$(in_chroot "$mnt" fdtget -t s "${f#"$mnt"}" / model)" >&2; done
			die "pass --model with the target board's /proc/device-tree/model"
		fi
		for i in "${!dtbs[@]}"; do
			m=$(in_chroot "$mnt" fdtget -t s "${dtbs[$i]#"$mnt"}" / model 2>/dev/null) || continue
			[ "$m" = "$model" ] && { matched=$i; break; }
		done
		[ "$matched" -ge 0 ] || die "no device tree with model '$model' in kernel $kver"
		in_chroot "$mnt" fdtoverlay -i "${dtbs[$matched]#"$mnt"}" -o "$work/final.dtb" "${overlays[@]}"
		dtbs[matched]="$mnt$work/final.dtb"
		cat "${dtbs[@]}" >"$mnt$work/final-combined.dtb"
		say "applied ${names[*]} to '$model' (kernel $kver)"
	fi
	# Keep the stock FAT layout (4096-byte sectors); only the combined device tree changes.
	cp "$stock" "$out"
	fat=$(mktemp -d)
	mount -o loop "$out" "$fat"
	[ -f "$fat/combined-dtb.dtb" ] || { umount "$fat"; rmdir "$fat"; rm -f "$out"; die "$stock has no combined-dtb.dtb"; }
	cp "$mnt$work/final-combined.dtb" "$fat/combined-dtb.dtb"
	sync; umount "$fat"; rmdir "$fat"
	rm -rf "${mnt:?}$work"
	say "wrote $out for kernel $kver"
}

kill_chroot_procs() {
	# Package scripts can leave daemons (gpg-agent, dirmngr) running inside the chroot; they keep
	# the image busy.
	local mnt=$1 p pids=()
	for p in /proc/[0-9]*; do
		[ "$(readlink "$p/root" 2>/dev/null)" = "$mnt" ] && pids+=("${p#/proc/}")
	done
	[ "${#pids[@]}" -eq 0 ] && return 0
	say "stopping leftover processes in the chroot: ${pids[*]}"
	kill "${pids[@]}" 2>/dev/null || true; sleep 2; kill -9 "${pids[@]}" 2>/dev/null || true
}

cmd_umount() {
	[ "$#" -eq 1 ] || die "usage: umount <mnt>"
	local mnt loop
	need_root umount; mnt=$(cd "$1" && pwd); loop=$(loop_of "$mnt")
	[ -e "$mnt/usr/sbin/policy-rc.d" ] && grep -q "$MARK" "$mnt/usr/sbin/policy-rc.d" &&
		say "warning: build guards are still in the image; mount it again and run finalize before flashing"
	kill_chroot_procs "$mnt"
	sync
	umount -R "$mnt"
	losetup -d "$loop"
	say "unmounted $mnt and detached $loop"
}

[ "$#" -ge 1 ] || { sed -n '10,18p' "$0"; exit 1; }
cmd=$1; shift
case "$cmd" in
	check) cmd_check "$@" ;;
	grow) cmd_grow "$@" ;;
	mount) cmd_mount "$@" ;;
	add-user) cmd_add_user "$@" ;;
	run) cmd_run "$@" ;;
	shell) cmd_shell "$@" ;;
	finalize) cmd_finalize "$@" ;;
	dtb) cmd_dtb "$@" ;;
	umount) cmd_umount "$@" ;;
	-h|--help|help) sed -n '10,18p' "$0" ;;
	*) die "unknown command: $cmd" ;;
esac
