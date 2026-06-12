# Image build tutorials

These tutorials describe which image sources can produce a WeDroid-ready qcow2
right now and which ones are only research inputs.

## Decision table

| Source | Can produce a single bootable qcow2 for current WeDroid? | Status |
| --- | --- | --- |
| Bliss OS / Android-x86 ISO | Yes | Recommended first release path |
| Waydroid OTA | Not directly | Produces `system.qcow2` and `vendor.qcow2` partition artifacts only |
| Android SDK / Android Emulator | Not directly | Boots with the Android Emulator, not as a single WeDroid disk |

Current WeDroid starts QEMU with one qcow2 disk at `-drive file=...,if=virtio,format=qcow2`.
A ready image therefore needs its own bootloader, kernel, system/vendor content,
userdata partition, and Android first-boot state inside that disk.

## Tutorials

- [Bliss OS bootable qcow2](blissos-bootable-qcow2.md)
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
