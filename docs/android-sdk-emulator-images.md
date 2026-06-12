# Android SDK and qemu-android images

The official Android Emulator is QEMU-based, but it does not normally produce a
single bootable qcow2 disk for external QEMU. It boots an AVD from multiple files:
kernel, ramdisk, system image, vendor image, userdata image, and emulator-specific
configuration.

So `qemu-android`/`emulator` is good for testing Android, but it is not the same
artifact format that current WeDroid consumes.

## 1. Boot an official SDK image with the Android Emulator

Install SDK tools, then install one system image. Example package name:

```bash
sdkmanager \
  "platform-tools" \
  "emulator" \
  "system-images;android-36;google_apis;x86_64"
```

Create an AVD:

```bash
avdmanager create avd \
  -n wedroid_api36 \
  -k "system-images;android-36;google_apis;x86_64" \
  -d pixel_6
```

Boot it:

```bash
emulator @wedroid_api36 -no-snapshot -no-boot-anim
```

That proves the SDK image works with Google's emulator stack. It does not create
a WeDroid-ready disk.

## 2. Convert SDK partition images for research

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

## 3. Why a single qcow2 is not produced

The Android Emulator composes a virtual device from an AVD. Official docs describe
AVDs as including a hardware profile, system image, storage area, skin, and
properties. The emulator command-line docs also expose disk-image options such as
`-help-disk-images`, `-help-sdk-images`, and `-initdata`; `-initdata` seeds the
data partition, commonly from `userdata.img`/`userdata-qemu.img`.

That is a multi-file emulator model, not a bootloader-on-disk model.

## 4. What WeDroid would need to support SDK images directly

Instead of forcing these into one qcow2, WeDroid would need a second backend that
can launch emulator-style images:

- `kernel-ranchu` or the SDK kernel path;
- `ramdisk.img`;
- `system.img`;
- `vendor.img`;
- `userdata-qemu.img` or a generated userdata image;
- emulator-compatible kernel command line and devices.

That backend could run the official `emulator` binary or reproduce the required
QEMU/ranchu command line. It is a different device model from the current
single-qcow2 WeDroid launcher.

## 5. Root and users

Android does not ask for a Linux username during emulator setup. The default owner
profile is Android user `0`.

Google Play system images are not suitable if you need root. Official Android
Studio docs state that Play Store images are release-key signed and cannot get
elevated privileges. Use AOSP images without Google apps if root/debugging is
required.

## 6. References

- Android Emulator command line docs: https://developer.android.com/studio/run/emulator-commandline
- Android Virtual Device docs: https://developer.android.com/studio/run/managing-avds
- Android SDK terms: https://developer.android.com/studio/terms
