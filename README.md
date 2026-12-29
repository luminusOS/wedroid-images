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
`qemu-img compare` before writing the manifest and checksums. The output is a
direct-boot QEMU package consumed by WeDroid's image picker.

A boot ZIP with exactly `kernel`, `initrd`, and `cmdline` at its root can be
used instead of `--boot-dir`: pass `--boot-zip boot.zip`.

The `q35` and graphics configuration follows the hardware model described by
[gbos-vm-linux](https://github.com/chaitan3/gbos-vm-linux). This packaging
recipe alone does not modify Android security settings. The published
`googlebook-x86_64-q35` package uses the gbos-vm-linux security port (software
KeyMint, nonsecure Gatekeeper, Cuttlefish composer and VM boot-control
service), guest Mesa VirGL/Venus drivers, a 16 GiB userdata partition, and a
`libminigbm_gralloc.so` patch that clears the unsupported cross-device blob
flag on QEMU. Its first-stage fstab omits dm-verity for the rebuilt
`vendor_a`; `system`, `product`, `system_ext` and the other verified
partitions keep Android Verified Boot. The packaged `cmdline` includes the
`vbmeta_a` size, SHA-256 digest and hardware properties normally supplied by
the bootloader. To apply the libminigbm patch, extract
`lib64/libminigbm_gralloc.so` from the package's `vendor_a` and run
`python3 scripts/patch_googlebook_minigbm.py INPUT OUTPUT` before overlaying
it. Raw stock recovery content still stops at Verified Boot before these
compatibility steps are applied.

## Package from GitHub Actions

The manual [Package x86_64 QCOW2 image](.github/workflows/package-qcow2.yml)
workflow packages a supplied x86_64 GPT disk and matching boot ZIP. The
`runner` input defaults to `ubuntu-24.04` and must name an Ubuntu-compatible
runner with enough free disk for the raw input, QCOW2 copy, and archive. It
supports `googlebook-x86_64-q35` and
`aluminiumos-x86_64-q35` (`nvme` or `virtio` storage for AluminiumOS). Both
inputs need HTTPS URLs and their expected SHA-256 hashes. The build job rejects
other values and verifies both downloads before conversion. Start it from the
Actions tab with **Run workflow**, or with `gh workflow run`.

The workflow never changes the guest operating system or Android Verified
Boot. The input ZIP must contain only `kernel`, `initrd`, and `cmdline`. Build
inputs must come from an x86_64 build compatible with QEMU `q35` and the chosen
disk controller. Check boot and graphics in WeDroid before publishing.

Each run uploads a workflow artifact containing the package archive split into
parts of at most 1800 MiB, plus `<recipe>.tar.gz.SHA256SUMS`. Publishing to a release is off by
default. To create or update a release, set `publish_release` and
`redistribute_confirmed` to true. The second option confirms that the inputs
may be redistributed and have been tested with Verified Boot enabled. Only
that job receives `contents: write`; it rechecks the release tag and part
checksums before uploading. A standard GitHub-hosted runner has limited disk
space (roughly 14 GB), so select a larger or self-hosted runner with room for
the full raw input, QCOW2, and archive parts when needed.

To download and reassemble the published parts (or a workflow artifact), put
the parts and `<recipe>.tar.gz.SHA256SUMS` in one directory. For
`googlebook-x86_64-q35`, run:

```sh
sha256sum --check --strict googlebook-x86_64-q35.tar.gz.SHA256SUMS
cat googlebook-x86_64-q35.tar.gz.part-* > googlebook-x86_64-q35.tar.gz
tar -xzf googlebook-x86_64-q35.tar.gz
(cd googlebook-x86_64-q35 && sha256sum --check --strict SHA256SUMS)
```

The extracted `googlebook-x86_64-q35` package can be placed under
`$XDG_DATA_HOME/wedroid/images/googlebook-x86_64-q35/` or downloaded by
WeDroid from the built-in catalog; the app verifies the archive SHA-256,
extracts and verifies `SHA256SUMS`, then configures QEMU automatically.
GitHub release assets have a 2 GiB limit, which is why large archives are
split. Replace the file prefix with `aluminiumos-x86_64-q35` if that recipe is
published. Republishing to the same tag replaces only parts for the selected
recipe and leaves other recipes in that release untouched.

The published `googlebook-x86_64-q35` package is in the
[`x86_64-qcow2` release](https://github.com/luminusOS/wedroid-images/releases/tag/x86_64-qcow2).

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
WeDroid's image picker consumes this package format after you place it under
`$XDG_DATA_HOME/wedroid/images/aluminiumos-x86_64-q35/` or serve it from the
catalog. Confirm that Android boots in **Game** before evaluating 3D.

The Googlebook `lapis` recovery build `17068098` is published using the
compatibility port described above. AluminiumOS remains out of releases
pending a native x86_64 q35 build with verified boot and redistribution
rights; see [AluminiumOS issue #9](https://github.com/DangerousAndroid/AluminiumOS/issues/9).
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
