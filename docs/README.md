# Image build tutorials

These tutorials describe the current WeDroid image pipeline and older research
inputs.

## Decision table

| Source | Target artifact | Status |
| --- | --- | --- |
| Local Googlebook-compatible x86_64 VM | QEMU q35, NVMe, QCOW2 and direct boot files | Packaging tested; stock recovery blocked at Verified Boot |
| Android 17 Desktop AOSP (`aosp_cf_x86_64_desktop`) | Cuttlefish `pc` machine, firmware, and VirtIO disks | Source target verified; guest boot pending |
| AluminiumOS x86_64 | QEMU q35 package with a QCOW2 disk and matching boot files | Experimental, pending a compatible guest |
| Bliss OS 14.3 x86_64 FOSS ISO | Single installed qcow2 | Standalone disk workflow |
| WeDroid LineageOS x86_64 | Emulator-style bundle | Deferred/research |
| Waydroid OTA | `system.qcow2` and `vendor.qcow2` partition artifacts | Reference only |
| Android 17 Desktop SDK | Android Emulator virtual device with QCOW2 userdata | Reference only |

WeDroid uses `qemu-system-x86_64` and an embedded libmks display. ISO files
are build inputs in `wedroid-images`.

## Tutorials

- [Package a Googlebook-compatible x86_64 VM](../README.md#package-a-googlebook-compatible-x86_64-vm)
- [Android 17 Desktop AOSP and QEMU](aosp-desktop-qemu.md)
- [Package AluminiumOS for QEMU q35](../README.md#package-aluminiumos-for-qemu-q35)
- [Bliss OS bootable qcow2](blissos-bootable-qcow2.md)
- [WeDroid LineageOS emulator-style images](lineageos-emulator-style-images.md) deferred
- [Waydroid OTA partition artifacts](waydroid-partitions.md) reference
- [Android Emulator and SDK partition images](android-sdk-emulator-images.md) reference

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
in with personal accounts and do not store personal credentials in the disk.
