# wedroid-images

Build x86_64 images for WeDroid's native QEMU/KVM and libmks backend.

## Package a Googlebook-compatible x86_64 VM

The local `googlebook-x86_64-q35` recipe takes a VM-ready raw GPT disk with
`super` and `userdata` partitions and a directory with matching `kernel`,
`initrd`, and `cmdline` files. Use trusted inputs for QEMU `q35` with NVMe
on PCI `04.0`. Install Python 3.11+, `sfdisk`, and `qemu-img` first.

From the repository root, choose a fresh destination and run:

```sh
python3 scripts/build_googlebook_qcow.py --disk disk.img \
  --boot-dir boot --out dist/googlebook-x86_64-q35
```

The script runs offline. It checks the kernel and disk layout, copies the boot
files unchanged, creates a sparse QCOW2, and uses `qemu-img check` and
`qemu-img compare` before writing the manifest and checksums. In WeDroid,
choose **Devices → New Device → Choose Folder**, select the output, and choose
**VirGL + Venus (Vulkan)** for guests with both drivers.

The `q35` and graphics configuration follows the hardware model described by
[gbos-vm-linux](https://github.com/chaitan3/gbos-vm-linux). This recipe
doesn't run its scripts, modify Android security settings, or download or
publish recovery images. The stock `lapis` recovery build `17068098` stops
at Verified Boot. A successful disk comparison only verifies the copy.

The [AOSP Desktop Cuttlefish target](docs/aosp-desktop-qemu.md) needs its
own machine profile.

## Package AluminiumOS for QEMU q35

This experimental recipe requires Python 3.11+, `sfdisk`, and `qemu-img` on
`PATH`. Supply these two inputs from the same x86_64 build:

- `super_disk.img`: a raw GPT disk up to 32 GiB with `super` and `userdata`.
- `x86_64-boot.zip`: exactly `kernel`, `initrd`, and `cmdline` at the archive
  root. The kernel must support the controller specified by `--storage`.

For an NVMe build, run this command from the repository root:

```sh
python3 scripts/build_aluminium_qcow.py --disk super_disk.img \
  --boot x86_64-boot.zip --storage nvme --out dist/aluminiumos-x86_64
```

Use `--storage virtio` for a VirtIO build. The script downloads the exporter
from [AluminiumOS PR #8](https://github.com/DangerousAndroid/AluminiumOS/pull/8)
and checks its pinned SHA-256 from `images.json` before executing it. To work
offline, pass `--exporter PATH` with a local copy of that revision. Both inputs
stay local. Choose a fresh output directory for each build.

The exporter checks the partition table and kernel, converts the disk, and
runs `qemu-img check` and `qemu-img compare`. The output directory contains
`super_disk.qcow2`, the three boot files, `manifest.json`, and `SHA256SUMS`.
In WeDroid, select **Devices → New Device → Choose Folder** and choose that
directory. Confirm that Android boots in **Game** before evaluating 3D.

The Googlebook `lapis` recovery build `17068098` passes disk checks but stops
at Android Verified Boot before mounting `/system`. See
[AluminiumOS issue #9](https://github.com/DangerousAndroid/AluminiumOS/issues/9).
The recipe stays out of releases pending a compatible and redistributable build.
The [SDK Desktop preview](docs/android-sdk-emulator-images.md) uses a different
virtual machine and cannot supply this package directly.

## Standalone QCOW2 disks

For an embedded display, WeDroid runs installed disks with QEMU `-display dbus`
and libmks. The installation ISO stays in the build workspace.

The release workflow uses the Bliss OS 14.3 x86_64 FOSS ISO from SourceForge:

```text
https://sourceforge.net/projects/blissos-dev/files/Android-Generic/PC/bliss/R/foss/
```

The release artifact expected by WeDroid is:

```text
blissos-14.3-x86_64-foss.qcow2.tar.gz
manifest.json
SHA256SUMS
```

The tarball contains a single installed qcow2 disk. The ISO stays in the build
workspace and is not used by the WeDroid app.

## Build A qcow2

Install host tools first:

```bash
sudo dnf install qemu-system-x86 qemu-img
sudo usermod -aG kvm "$USER"
```

Then log out/in and run:

```bash
python3 scripts/build_bliss_qcow.py prepare   --image blissos-14.3-x86_64-foss   --out dist   --disk-gib 24

python3 scripts/build_bliss_qcow.py run-installer   --image blissos-14.3-x86_64-foss   --out dist   --display gtk
```

Install Bliss OS into the virtual disk. After the installed disk boots without
the ISO, package it:

```bash
python3 scripts/build_bliss_qcow.py boot   --image blissos-14.3-x86_64-foss   --out dist   --display gtk

python3 scripts/build_bliss_qcow.py package   --image blissos-14.3-x86_64-foss   --out dist   --installed
```

Detailed steps are in [docs/blissos-bootable-qcow2.md](docs/blissos-bootable-qcow2.md).

## Release Policy

A GitHub release should contain:

- the installed `.qcow2.tar.gz`;
- `manifest.json` inside the tarball with source/build metadata;
- `SHA256SUMS` for uploaded release artifacts.

The catalog marks Bliss OS redistribution as `license_review_required`. Review
Bliss OS and SourceForge project terms before publishing binaries to a public
release.
