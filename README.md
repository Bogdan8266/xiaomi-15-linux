# Xiaomi 15 (dada) — Standalone Linux Bringup

> **Status: Experimental / WIP (updates below are currently UNTESTED on a fresh clone)**

Experimental standalone Linux (Alpine Edge / postmarketOS GNOME Mobile and Debian Sid Lomiri/Phosh) bringup for **Xiaomi 15** (`dada`, Qualcomm Snapdragon 8 Elite / SM8750).

Everything in the current mainline `7.3.0-rc5+` flow runs **RAM-only** via `fastboot boot` — it does **not** flash Android partitions.

---

## Current Status

| Component | Status | Notes |
| :--- | :---: | :--- |
| **Display** | ✅ Working | OLED panel at 120 Hz; DPMS off/on (`PowerSaveMode = 3`) currently wedges DPU `enc35` (backlight-blank workaround prepared, **untested**) |
| **Touchscreen** | ✅ Working | Synaptics TCM2 |
| **Wi-Fi** | ✅ Working | FastConnect 7900 (`ath12k` / `ath12k_wifi7`) |
| **Audio** | ✅ Working | Speakers / PipeWire in GNOME Mobile |
| **Battery / Power** | ✅ Working | Fuel gauge & battery percentage |
| **Auto-rotation** | 🟡 WIP (untested fix) | SSC accelerometer works; inverted Y-axis / `ORIENTATION_BOTTOM_UP` fix prepared locally |
| **Front Camera (`ov32b40`)** | 🟡 WIP (untested fix) | Works at 15 fps with `LIBCAMERA_SOFTISP_MODE=cpu`; gain/black-level/orientation fixes prepared locally (rear sensors remain disabled in DTS) |
| **Updated `boot_linux.py`** | ⚠️ Untested | Hardcoded `/home/bodya/...` paths removed and pure-Python TCP streaming added |

---

## Required External Assets (GitHub Releases)

Large binary images and rootfs bundles are **not** stored in git. Place the downloaded files in the repository directory (or override paths via env vars `BOOT_IMG`, `ALPINE_MOBILE_TAR_ZST`, `ROOTFS_TAR_ZST`):

* **Mainline kernel boot image** (choose one; `boot_linux.py` prefers `camera`):
  * `boot-dada-mainline-camera.img` (`~34.5 MiB`) — mainline `7.3.0-rc5+` with `ov32b40` front camera support
  * `boot-dada-mainline-step1-final.img` (`~34.0 MiB`) — earlier mainline `7.3.0-rc5+` image referenced by the older repo commit
* **Rootfs bundle** (matching the menu option in `boot_linux.py`):
  * `alpine_gnome_mobile_bundle.tar.gz` (`~1.24 GiB`) — option `[3]` GNOME Mobile 48 (Alpine Edge / postmarketOS)
  * `debian_lomiri_bundle.tar.zst` (`~231.6 MiB`) — options `[1]` Lomiri / `[2]` Phosh Mobile (Debian Sid) — *note: `.tar.zst` requires `zstd` CLI on the host*
* **Legacy only (not needed for mainline 7.3 `fastboot boot`)**:
  * `ksu_stage2_final.img` (`8.0 MiB`) — older Android GKI 6.6 stage-2 ramdisk (`init_boot_b`, slot B)
  * `alpine-phosh-ready.tar.gz` (`~434.2 MiB`) — older script `launch_phosh_mainline.sh`

---

## Quick Start (Mainline 7.3 — RAM-only, **untested after path cleanup**)

### Prerequisites
* Unlocked bootloader on Xiaomi 15 (`dada`).
* Host machine with Python 3 and `fastboot` (plus `adb` optional).
* Downloaded `boot-dada-mainline-camera.img` (or `boot-dada-mainline-step1-final.img`) and rootfs bundle placed in this directory.

### Booting into Linux

1. Put the phone in **Fastboot mode** (Volume Down + Power) and keep it connected over USB.
2. Run:
   ```bash
   ./start_linux.sh
   # or directly (including on Windows):
   python3 boot_linux.py
   ```
   Optional overrides:
   ```bash
   BOOT_IMG=/path/to/boot-dada-mainline-camera.img \
   ALPINE_MOBILE_TAR_ZST=/path/to/alpine_gnome_mobile_bundle.tar.gz \
   python3 boot_linux.py
   ```
3. `boot_linux.py` calls `fastboot boot <BOOT_IMG>` directly (nothing is flashed to disk), waits for USB networking (`172.16.42.1:23`), streams the rootfs bundle into tmpfs RAM, and launches the selected shell.

### Returning to Android
Simply reboot the phone (hold Power until restart) — since mainline 7.3 runs strictly from RAM, your Android installation is untouched.

---

## Kernel Source Notes
The mainline `7.3.0-rc5+` kernel tree is based on [`7Night-kqx/linux`](https://github.com/7Night-kqx/linux) (`dada-mainline` branch) with local DTS / `ov32b40` bringup changes. A reproducible kernel/initramfs build script has not been published yet.
