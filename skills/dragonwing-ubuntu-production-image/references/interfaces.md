# Interfaces: UART, I2C, SPI, GPIO, cameras

The Dragonwing docs document each interface per board under
`https://dragonwingdocs.qualcomm.com/Ubuntu/devices/<board>/peripherals-interfaces/`. Read the page
for the interface before you change anything:

- `peripheral_interface_overview`: which serial engine (QUP) carries which UART/I2C/SPI and which
  GPIOs;
- `Low-Speed-Connectors`: the 40-pin header pinout and the defaults on it;
- `UART`, `I2C`, `SPI`, `Camera`, `USB`, `PCIe`.

Answer pin and node questions from those pages. Don't guess pin numbers.

## Enabling a port: use a device tree overlay, not a kernel rebuild

The device tree tells Linux which hardware blocks exist and which are on. Many serial engines ship
with `status = "disabled"`; on the IQ-9075 EVK that includes `uart12` and `i2c4`.

The docs' peripheral overview enables a port by rebuilding the kernel and copying one rebuilt
`.dtb` into `/usr/lib/firmware/<kernel>/device-tree/`. For a product, use the image's own overlay
mechanism instead:

- These boards boot the **combined** device tree from their `dtb` partition, not the per-board
  files in that directory. That directory also belongs to one kernel version, so the next kernel
  update would bring back the stock tree.
- The `dragonwing-defaults` package ships the overlay hook
  `/etc/kernel/postinst.d/zzz-update-dtb`. On every kernel install, it applies the overlays listed
  in `/etc/dt-overlays/overlays.conf` to the board's device tree and writes the result to the
  `dtb` partition. It looks for each overlay in `/etc/dt-overlays/`, `/usr/lib/dt-overlays/`, then
  the kernel's own overlays. So the overlay survives BSP updates without anyone rebuilding a
  kernel.

### 1. Write and compile the overlay

An overlay changes nodes by their label; the labels come from the docs' pages (`uart12`, `i2c4`,
`spi10`, …). A serial engine runs one protocol at a time: to switch one, disable the old function
in the same overlay.

```dts
/dts-v1/;
/plugin/;

&uart12 {
	status = "okay";
};
```

```bash
sudo apt-get install -y device-tree-compiler
dtc -@ -I dts -O dtb -o uart12-enable.dtbo uart12-enable.dts
```

Enabling nodes that already exist is all a production image normally needs. If the docs' page shows
extra properties for your case (a `clock-frequency` for I2C, a child device on SPI), put them in
the same overlay.

### 2. Try it on one development board

```bash
sudo cp uart12-enable.dtbo /etc/dt-overlays/
echo 'uart12-enable.dtbo' | sudo tee -a /etc/dt-overlays/overlays.conf
sudo /etc/kernel/postinst.d/zzz-update-dtb "$(uname -r)"
sudo reboot
```

After the reboot, check the node and the device. To find the node path, compare the board's tree
with the docs' address table; for example `uart12` is `serial@a94000`:

```bash
find /proc/device-tree -path '*a94000*' -name status -exec sh -c 'echo "$1: $(tr -d "\0" < "$1")"' _ {} \;
ls /dev/ttyHS* /dev/i2c-* /dev/spidev* 2>/dev/null
dmesg | grep -i -E 'geni|qup'
```

To undo it, remove the name from `overlays.conf`, run the hook again and reboot.

### 3. Bake it into the production image

With the image mounted (SKILL.md step 4):

```bash
sudo cp uart12-enable.dtbo /mnt/image/etc/dt-overlays/
echo 'uart12-enable.dtbo' | sudo tee -a /mnt/image/etc/dt-overlays/overlays.conf
printf '#!/bin/bash\nset -euo pipefail\napt-get install -y device-tree-compiler\n' > dtc.sh
sudo <skill-dir>/scripts/production-image.sh run /mnt/image dtc.sh
```

`device-tree-compiler` must be in the image. The board's hook needs it to re-apply the overlay on
every future kernel update, and a missing tool there makes the kernel update fail.

In step 7, tell `dtb` which board the image is for. The combined device tree holds one tree per
board model, and the overlay goes on the one the board boots:

```bash
sudo <skill-dir>/scripts/production-image.sh dtb /mnt/image <stock>/dtb.bin release/dtb.bin.new \
    --model "Qualcomm Technologies, Inc. Addons IQ 9075 EVK"
```

Get the model with `tr -d '\0' < /proc/device-tree/model` from a booted board in the product's
exact configuration; a mezzanine board changes it. Run without `--model` to list the models in
the image's kernel. The example is the string an IQ-9075 EVK without a mezzanine has reported.

## GPIO

Plain GPIO lines need no device tree change, unless another function claims the pin. The docs'
`Low-Speed-Connectors` page uses sysfs numbers: base 560 on the IQ-9075 EVK, from
`/sys/kernel/debug/gpio`, plus the header pin's GPIO. Its examples use `python3-periphery`.
Install the packages your app uses in the image (SKILL.md step 6).

Check after each BSP update that the base number is unchanged, because the app depends on it.
Addressing lines by chip and line offset with libgpiod (the `gpiod` package) avoids that
dependency.

## Access for the app's user

Device nodes belong to groups (`ls -l /dev/ttyHS* /dev/i2c-*` shows which). If the app does not run
as root, add its user to those groups, or install a udev rule in the image as part of the app
script. Don't change permissions by hand on each board.

## Cameras

Camera routing is hardware: DIP switches SW1-5…SW1-8 route each CSI port to the main board or the
GMSL mezzanine (docs `Camera` page). An image cannot set them, so include them in the factory
setup instructions. A mezzanine also changes which device tree the board boots (see `--model`
above). The camera stack comes from the docs' `install_ppa_pkgs.sh`. Verify with the `Camera`
page's `gst-launch-1.0 … qtiqmmfsrc` pipeline on the first flashed board.

## CAN

The IQ-9075 low-speed connector carries CAN, but the Ubuntu docs have no CAN setup page. Don't
improvise one. Tell the user it is undocumented for Ubuntu, and ask them to raise it with the
board's documentation owners.
