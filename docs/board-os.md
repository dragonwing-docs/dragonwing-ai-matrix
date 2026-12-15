# Choose your board OS

Your board can run Canonical Ubuntu, Qualcomm Linux or Debian. The choice decides how you get an
image, where you build code and which profile you install.

| | **Canonical Ubuntu 24.04 IoT** | **Qualcomm Linux (QLI)** | **Debian (qcom-deb-images)** |
|---|---|---|---|
| Who it is for | App and product developers who want a standard, maintained distribution | Teams that build their own OS image: BSP, kernel and Yocto engineers | Developers who want a Debian userspace and build the image themselves |
| How you get an image | Download a prebuilt Canonical image and flash it | Build with Yocto/meta-qcom, or download a QLI prebuilt | Build with debos on a Linux host, then flash it or write an SD card |
| Where you build code | **On the device**, with `apt` and standard toolchains | On a Linux build host, cross-compiled | On the device with `apt`, like any Debian system |
| Typical first success | Same afternoon | Days, once a build host is in place | A day; the first build needs tens of GB of disk |
| Products you ship on it | Products built as applications and packages on a maintained, long-term-supported distribution, with Ubuntu Pro for long-term security maintenance | Products that need a custom OS image, kernel or BSP | Products on Debian, with an image you build and maintain |
| Install | `./install.sh --profile ubuntu` | `./install.sh --profile qualcomm-linux` | `./install.sh --profile debian` |

**Rule of thumb:** if you are not sure, start with **Ubuntu**. It is a good starting point and a good place to stay: you flash a prebuilt image, develop and deploy with `apt`, and can ship a product built as applications and services on it. Use **Qualcomm Linux** when you need to build the OS image itself, with your own Yocto layers, kernel patches or devicetree. Pick **Debian** when you want a Debian userspace and are happy to build the image yourself. Switching later means a re-flash, but your application code mostly carries over.

Only flashing a board that someone else builds images for? Use the narrower [`board-bringup`](profiles.md#board-bringup) profile instead of the full Qualcomm Linux set.

**Terms.** QLI is Qualcomm Linux, Qualcomm's Yocto-based distribution. A BSP (board support package) is the kernel, drivers and firmware for a board. EDL is the board's USB download mode, and QDL is the open-source tool that flashes a board over it. debos builds Debian images from a recipe.
