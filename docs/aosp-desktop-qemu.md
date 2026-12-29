# Android 17 Desktop AOSP on native QEMU

Use `aosp_cf_x86_64_desktop` to investigate Android 17 Desktop on QEMU/KVM.
The public [Android 17 QPR2 product definition](https://android.googlesource.com/device/google/cuttlefish/+/2258630a0f683a875b0d84c387e9c4cddd69c406/vsoc_x86_64_only/desktop/aosp_cf.mk)
selects `vsoc_x86_64_only`. Its [device metadata](https://android.googlesource.com/device/google/cuttlefish/+/2258630a0f683a875b0d84c387e9c4cddd69c406/shared/desktop/android-info-common.txt)
declares desktop mode, gfxstream, mouse, keyboard, and gamepad support.
The [Android Emulator SDK image](android-sdk-emulator-images.md) uses a different device model.

## Obtain matching build artifacts

The [public CI target list](https://ci.android.com/builds/branches/aosp-android-latest-release/status.json)
at build `17174557` listed x86_64 Auto and Phone targets. No Desktop entry was
available there. A phone image doesn't establish Desktop compatibility.

For a local source build, start with a trusted, synced `android17-qpr2-release`
tree. Check [AOSP host requirements](https://source.android.com/docs/setup/start/requirements)
first: at least 400 GB of free storage and 64 GB of RAM. This build command
hasn't been run on the WeDroid test host:

```sh
source build/envsetup.sh
lunch aosp_cf_x86_64_desktop-aosp_current-userdebug
m -j4 updatepackage hosttar
```

Check that `TARGET_PRODUCT` is `aosp_cf_x86_64_desktop` and `TARGET_ARCH`
is `x86_64`. Keep the image ZIP and `cvd-host_package.tar.gz` from the same
build. Verify that the ZIP contains `android-info.txt` with `config=desktop`.
The [host package build rule](https://android.googlesource.com/device/google/cuttlefish/+/2258630a0f683a875b0d84c387e9c4cddd69c406/build/cvd-host-package.go)
includes the tools used to assemble a virtual device.

## Check the QEMU configuration

The [QEMU manager](https://android.googlesource.com/device/google/cuttlefish/+/2258630a0f683a875b0d84c387e9c4cddd69c406/host/libs/vm_manager/qemu_manager.cpp)
selects `qemu-system-x86_64` and KVM on compatible Linux hosts. Preserve the
following requirements when testing an assembled instance:

| Area | Cuttlefish behavior |
| --- | --- |
| Machine | `pc,nvdimm=on` with a read-only firmware drive and a writable pflash drive |
| Disks | Ordered VirtIO devices for the OS, persistent state, and optional SD card |
| Host services | VSOCK and virtio consoles, including service channels for Keymaster and Gatekeeper |
| Display | The upstream manager configures VNC for gfxstream and adds `egl-headless` for VirGL. WeDroid needs D-Bus and libmks. |

The [disk builder](https://android.googlesource.com/device/google/cuttlefish/+/2258630a0f683a875b0d84c387e9c4cddd69c406/host/commands/assemble_cvd/disk_builder.cpp)
aggregates partitions for QEMU and can create QCOW overlays. The
[instance configuration](https://android.googlesource.com/device/google/cuttlefish/+/2258630a0f683a875b0d84c387e9c4cddd69c406/host/commands/assemble_cvd/flags.cc#2189)
preserves the disk order. Check each layer and backing file with
`qemu-img info --backing-chain` while the instance is stopped. A single
QCOW2 file omits other required state. Keep the existing WeDroid `q35`
importer restricted to its own package format.

## Validation status

With QEMU 11.1.4 paused and no Android image attached, a host probe initialized
the `pc` machine, KVM, `vhost-vsock-pci-non-transitional`, and
`virtio-gpu-gl-pci` at PCI `02.0`. QMP reported `dbus` with `gl=on` and
libmks attached to the screen. The same probe with the upstream Rutabaga
gfxstream options failed with `gfxstream feature not enabled`. The installed
QEMU advertises the device even when the library lacks that feature.

Before publishing a device profile, verify a full Desktop boot, the ADB
property `sys.boot_completed=1`, input in the embedded display, a GPU-rendered
workload inside Android, and persistence after a cold restart. None of these
guest checks has passed for this target yet.
