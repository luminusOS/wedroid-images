# WeDroid LineageOS emulator-style images

This is the primary WeDroid image path.

WeDroid should use a LineageOS-based image bundle built for QEMU/x86_64 instead
of installing a generic Android-x86 ISO into a qcow2 disk. The output is not a
single disk image; it is an emulator-style bundle with immutable Android images
plus a mutable per-device userdata qcow2.

## Why repo manifests, not git submodules

Do not add LineageOS as a git submodule. Android and LineageOS are composed of
hundreds of repositories that must be checked out at matching revisions. The
standard tool for that is `repo` with manifests:

```bash
repo init -u https://github.com/LineageOS/android.git -b lineage-23.0
repo sync -c --no-tags --no-clone-bundle -j$(nproc)
```

WeDroid-specific changes should live in normal repositories referenced by a local
manifest, such as `manifests/wedroid-lineage.xml` in this repo.

## Target output

A release artifact should look like this:

```text
wedroid-lineage-x86_64/
  manifest.json
  images/
    kernel-ranchu
    ramdisk.img
    system.img
    vendor.img
    userdata.qcow2
    advancedFeatures.ini
```

`userdata.qcow2` is mutable per device. `system.img`, `vendor.img`, kernel, and
ramdisk are release artifacts and should be treated as immutable.

## Host requirements

Use a self-hosted Linux builder. Android builds need substantial CPU, RAM, and
disk; GitHub-hosted runners are not appropriate for full LineageOS builds.

Practical baseline:

- 16 CPU threads or more;
- 64 GiB RAM or more;
- 500 GiB free disk or more;
- fast SSD storage;
- `repo`, `git`, `git-lfs`, JDK required by the selected Lineage branch;
- QEMU tools for packaging userdata qcow2.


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

## Build commands

Initialize and sync:

```bash
python3 scripts/build_lineage_bundle.py init \
  --workspace work/lineage \
  --branch lineage-23.0

# init only creates .repo metadata; sync downloads the Android source tree.
python3 scripts/build_lineage_bundle.py sync \
  --workspace work/lineage \
  --branch lineage-23.0 \
  --jobs $(nproc)
```

Build:

```bash
python3 scripts/build_lineage_bundle.py build \
  --workspace work/lineage \
  --branch lineage-23.0 \
  --lunch lineage_sdk_phone_x86_64-userdebug
```

Package the product output:

```bash
python3 scripts/build_lineage_bundle.py package \
  --workspace work/lineage \
  --branch lineage-23.0 \
  --lunch lineage_sdk_phone_x86_64-userdebug \
  --product sdk_phone_x86_64 \
  --output dist/lineage
```

The exact lunch target may need adjustment once the WeDroid device target exists.
The intended target is a LineageOS x86_64 emulator/QEMU product, not Waydroid's
container image and not a generic Android-x86 installer ISO.

## WeDroid runtime direction

The app should gain an `emulator-style-images` backend that launches QEMU from
bundle metadata rather than a single `device.qcow2`:

```bash
qemu-system-x86_64 \
  -enable-kvm -cpu host -machine q35 \
  -display dbus,gl=on,p2p=on,addr=unix:path=$XDG_RUNTIME_DIR/wedroid/display.sock \
  -device virtio-gpu-rutabaga,gfxstream-vulkan=on,hostmem=4096M,cross-domain=on \
  -device virtio-multitouch-pci \
  -device virtio-keyboard-pci \
  -device virtio-tablet-pci \
  -netdev user,id=n0,hostfwd=tcp:127.0.0.1:5555-:5555 \
  -device virtio-net-pci,netdev=n0 \
  -kernel images/kernel-ranchu \
  -initrd images/ramdisk.img \
  -drive file=images/system.img,if=none,format=raw,readonly=on,id=system \
  -drive file=images/vendor.img,if=none,format=raw,readonly=on,id=vendor \
  -drive file=images/userdata.qcow2,if=virtio,format=qcow2
```

That command is a design target. The exact `-append`, block-device wiring, and
partition naming must be aligned with the generated LineageOS product.

## Image policy

- Build `userdebug` first; it keeps ADB/debugging practical while the VM target
  is being stabilized.
- Do not include Google apps in the base image.
- Do not include personal accounts or credentials.
- Configure ADB for WeDroid automation on guest TCP port `5555`.
- Keep per-device mutable state in `userdata.qcow2`.
- Publish manifests and SHA256SUMS with every release.

## References

- LineageOS source organization: https://github.com/LineageOS/android
- LineageOS wiki: https://wiki.lineageos.org/
- Android repo tool: https://gerrit.googlesource.com/git-repo
