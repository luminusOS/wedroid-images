# wedroid-images

Build tooling for WeDroid LineageOS emulator-style image bundles.

This repository is intentionally separate from the application repository. The
app should consume released image bundles, while source sync, Android builds,
packaging, and release checks live here.

## Primary Direction

WeDroid is moving to a purpose-built LineageOS x86_64 image. The target artifact
is an emulator-style bundle, not an installed Bliss OS qcow2 disk:

```text
wedroid-lineage-x86_64/
  manifest.json
  images/
    kernel-ranchu
    ramdisk.img
    system.img
    vendor.img
    userdata.qcow2
```

LineageOS should be managed with Android's `repo` tool and manifests. Do not add
LineageOS as a git submodule; it is a multi-repository Android source tree and
submodules are the wrong maintenance model for it.

## Sources

- WeDroid LineageOS x86_64 emulator-style bundles are the primary release path.
- Waydroid OTA images remain useful as a reference for LineageOS userspace, but
  they are container images and are not bootable QEMU bundles by themselves.
- Android SDK system images are local/experimental research input only. The
  Android SDK license restricts copying and redistribution of SDK components, so
  GitHub release workflows must not publish SDK-derived images.
- Bliss OS / Android-x86 ISO tooling is legacy bootstrap material and is no
  longer the product direction.


## If Local Disk Is Too Small

A full LineageOS checkout/build usually needs several hundred GiB. Do not run
`repo sync` on a filesystem with only ~150 GiB free. Check first:

```bash
python3 scripts/build_lineage_bundle.py check-disk --workspace work/lineage
```

Use a larger mounted disk by moving the workspace path:

```bash
python3 scripts/build_lineage_bundle.py init \
  --workspace /mnt/android-build/lineage \
  --branch lineage-23.0

python3 scripts/build_lineage_bundle.py sync \
  --workspace /mnt/android-build/lineage \
  --branch lineage-23.0 \
  --jobs $(nproc)
```

For repeatable releases, prefer a remote or self-hosted builder with a large SSD.
The local laptop can keep only the `wedroid-images` repo and download final
release bundles.

## Build The LineageOS Bundle

The full guide is in
[docs/lineageos-emulator-style-images.md](docs/lineageos-emulator-style-images.md).

The short version for a self-hosted Android build machine:

```bash
python3 scripts/build_lineage_bundle.py init \
  --workspace work/lineage \
  --branch lineage-23.0

# init only creates .repo metadata; sync downloads the Android source tree.
python3 scripts/build_lineage_bundle.py sync \
  --workspace work/lineage \
  --branch lineage-23.0 \
  --jobs $(nproc)

python3 scripts/build_lineage_bundle.py build \
  --workspace work/lineage \
  --branch lineage-23.0 \
  --lunch lineage_sdk_phone_x86_64-userdebug

python3 scripts/build_lineage_bundle.py package \
  --workspace work/lineage \
  --branch lineage-23.0 \
  --lunch lineage_sdk_phone_x86_64-userdebug \
  --product sdk_phone_x86_64 \
  --output dist/lineage
```

The exact lunch target may change once the WeDroid-specific device target exists.
The workflow [build-lineage.yml](.github/workflows/build-lineage.yml) expects a
self-hosted runner labeled `android-build`.

## Research And Legacy Paths

Detailed notes live in [docs/README.md](docs/README.md):

- Waydroid OTA partition conversion is reference-only.
- Android SDK image conversion is reference-only and not redistributable by
  default.
- Bliss OS qcow2 installation is legacy bootstrap documentation.

## Release Policy

A GitHub release should contain:

- `wedroid-lineage-x86_64.tar.gz`;
- `manifest.json` inside the bundle with source/build metadata;
- `SHA256SUMS` for uploaded artifacts.

Do not publish Android SDK-derived artifacts unless redistribution is explicitly
allowed by the relevant license.
