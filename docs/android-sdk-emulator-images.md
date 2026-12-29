# Android SDK images and native QEMU

WeDroid runs `qemu-system-x86_64` with KVM, D-Bus display, and libmks.
For Android 17 Desktop on QEMU, see the
[AOSP Cuttlefish target](aosp-desktop-qemu.md). The
[AluminiumOS package](../README.md#package-aluminiumos-for-qemu-q35)
uses a separate `q35` profile.

## Android 17 Desktop compatibility

The Google APIs Desktop 37.1 preview (revision 2) supplies `kernel-ranchu`,
`ramdisk.img`, `system.img`, and `vendor.img`. Google's Android Emulator
combines them with an Android Virtual Device (AVD). Its `-qcow2-for-userdata`
option stores changes in `userdata-qemu.img.qcow2` backed by
`userdata-qemu.img`. Neither file contains the full system.

Android Emulator 37.3.10 booted this image using KVM and the host GPU.
OpenGL ES 3.0, Vulkan 1.3 compute, and persistence worked in that runtime.
These tests provide no evidence of boot or 3D support on QEMU q35 with
libmks. WeDroid excludes the AVD from the catalog and rejects its boot profile.
The [SDK terms](https://developer.android.com/studio/terms) limit SDK use
to Android app development.

## Partition conversion for research

If you have a direct SDK system-image zip URL:

```bash
python3 scripts/build_android_sdk_qcow.py \
  --id android-36-google-apis-x86_64 \
  --url https://dl.google.com/android/repository/sys-img/google_apis/x86_64-36_r09.zip \
  --out dist/android-sdk \
  --accept-android-sdk-license
```

This converts partition images such as `system.img` or `vendor.img` to qcow2 when
possible. The output is not a complete bootable disk.

Do not publish SDK-derived artifacts to GitHub releases unless the license model
explicitly allows redistribution.

## References

- Android Emulator command line docs: https://developer.android.com/studio/run/emulator-commandline
- Android Virtual Device docs: https://developer.android.com/studio/run/managing-avds
- Android SDK terms: https://developer.android.com/studio/terms
