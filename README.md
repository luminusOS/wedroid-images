# wedroid-images

Build tooling for WeDroid qcow2 image artifacts.

This repository is intentionally separate from the application repository. The app
should consume released qcow2 artifacts; the expensive and legally-sensitive image
preparation flow belongs here.

## Sources

- Bliss OS ISO builds are the default source for redistributable WeDroid images.
- Android SDK system images are supported only as a local/experimental conversion
  path. The Android SDK license restricts copying and redistribution of SDK
  components, so the GitHub release workflow does not publish SDK-derived images.
- The community index at <https://androidsdkmanager.azurewebsites.net/android_system_images.html>
  is useful for discovering Android SDK package URLs, but scripts should prefer
  official `dl.google.com/android/repository/...` URLs in checked-in config.

## Current limitation

Bliss OS is distributed as an interactive installer ISO. The scripts can download
and validate the ISO, create a qcow2 disk, and boot the installer against that
disk. A fully unattended CI build needs a tested installer automation profile or a
self-hosted runner where the installer can be driven reliably.

The GitHub Actions workflow therefore has two modes:

- prepare a Bliss OS qcow2 install kit on a hosted runner;
- run the installer step only when explicitly enabled, normally on a self-hosted
  runner with KVM and a known installer automation path.

Do not upload uninstalled qcow2 disks as final WeDroid device images.

## Local usage

Prepare a Bliss OS install kit:

```bash
python3 scripts/build_bliss_qcow.py prepare --image blissos-16.9.7-gapps --out dist
```

Boot the installer locally and install Bliss OS into the generated qcow2 disk:

```bash
python3 scripts/build_bliss_qcow.py run-installer --image blissos-16.9.7-gapps --out dist --display gtk
```

After the installer finishes and the qcow2 boots without the ISO, package it:

```bash
python3 scripts/build_bliss_qcow.py package --image blissos-16.9.7-gapps --out dist --installed
```

Convert Android SDK partition images for local experiments:

```bash
python3 scripts/build_android_sdk_qcow.py \
  --id android-36-google-apis-x86_64 \
  --url https://dl.google.com/android/repository/sys-img/google_apis/x86_64-36_r09.zip \
  --out dist/android-sdk \
  --accept-android-sdk-license
```

SDK-derived output is not a complete bootable WeDroid disk image. It is useful for
researching future AGP/emulator-image support.

## Release policy

A GitHub release should contain:

- `*.qcow2.tar.gz` for installed, boot-tested Bliss OS disks;
- `manifest.json` with source URLs, checksums, disk format, and build metadata;
- `SHA256SUMS` for uploaded artifacts.

Never publish artifacts derived from Android SDK system images from this repo
unless the licensing model changes and redistribution is explicitly allowed.
