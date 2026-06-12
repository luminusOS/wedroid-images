# Waydroid OTA partition artifacts

Waydroid is a container runtime. Its official images are LineageOS-based
`system.img` and `vendor.img` files mounted into an LXC container that uses the
host Linux kernel, binder devices, and Wayland integration.

That means Waydroid images are useful, but they are not a single bootable QEMU
disk. Converting them with `qemu-img` gives partition artifacts, not a complete
WeDroid-ready qcow2.

## 1. Generate partition qcow2 artifacts

```bash
python3 scripts/build_waydroid_qcow.py \
  --system-type VANILLA \
  --out dist/waydroid
```

For the GApps system image:

```bash
python3 scripts/build_waydroid_qcow.py \
  --system-type GAPPS \
  --out dist/waydroid
```

Output layout:

```text
dist/waydroid/waydroid-lineage-vanilla-mainline-x86_64/qcow2/system.qcow2
dist/waydroid/waydroid-lineage-vanilla-mainline-x86_64/qcow2/vendor.qcow2
dist/waydroid/waydroid-lineage-vanilla-mainline-x86_64/manifest.json
```

## 2. Why this is not bootable yet

A current WeDroid disk needs:

- a bootloader or direct kernel boot configuration;
- a kernel that can boot Android in the QEMU hardware model;
- boot/ramdisk/init configuration;
- system and vendor partitions;
- userdata partition;
- ADB/debug settings compatible with WeDroid.

Waydroid supplies only the Android userspace partitions for a container. It does
not supply the QEMU boot chain required for a standalone VM disk.

## 3. What would be required to make Waydroid boot in WeDroid

There are two realistic paths:

1. Add a container backend to WeDroid and run Waydroid-style images as containers.
   This would not use QEMU qcow2 disks.
2. Build a real QEMU Android target, probably using Android Generic Project or an
   Android-x86/Bliss-style boot chain, then integrate compatible system/vendor
   content into that disk.

Path 2 is not a simple `qemu-img convert`. It is an Android platform bring-up
project: kernel, init, fstab, graphics, input, binder, audio, network, and ADB
all need to match the QEMU device model.

## 4. User/account guidance

There is no Android installer user to create for Waydroid artifacts. If these are
used for research, treat them as system/vendor partitions. Do not add personal
accounts or credentials to any image intended for release.

## 5. References

- Waydroid install docs list the OTA channels: https://docs.waydro.id/usage/install-on-desktops
- Waydroid README describes the runtime as a LineageOS-based Android image in a container: https://github.com/waydroid/waydroid
