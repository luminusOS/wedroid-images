# Image build tutorials

These tutorials describe which image sources can produce a WeDroid-ready qcow2
right now and which ones are only research inputs.

## Decision table

| Source | Target artifact | Status |
| --- | --- | --- |
| WeDroid LineageOS x86_64 | Emulator-style bundle | Primary direction |
| Waydroid OTA | `system.qcow2` and `vendor.qcow2` partition artifacts | Reference/research only |
| Android SDK / Android Emulator | AVD/emulator image set | Reference/research only |
| Bliss OS / Android-x86 ISO | Single installed qcow2 | Legacy bootstrap only |

The new WeDroid runtime should launch emulator-style image bundles instead of a
single installed qcow2. A bundle includes kernel, ramdisk, system/vendor images,
and a per-device userdata qcow2.

## Tutorials

- [WeDroid LineageOS emulator-style images](lineageos-emulator-style-images.md)
- [Bliss OS bootable qcow2](blissos-bootable-qcow2.md) legacy
- [Waydroid OTA partition artifacts](waydroid-partitions.md)
- [Android SDK and qemu-android images](android-sdk-emulator-images.md)

## User model

Use your normal Linux desktop user on the host. That user needs access to KVM:

```bash
ls -l /dev/kvm
```

If your distro uses a `kvm` group, add your user and log out/in:

```bash
sudo usermod -aG kvm "$USER"
```

If you use libvirt/virt-manager, add `libvirt` too, but the scripts in this repo
use QEMU directly and do not require libvirt.

Inside Android there is no Linux-style installer username/password to create.
Android has an owner profile, internally user `0`. For release images, do not log
in with personal Google accounts and do not store personal credentials in the disk.
