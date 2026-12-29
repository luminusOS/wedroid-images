# Bliss OS bootable qcow2

This is the recommended way to create the first WeDroid-ready release image.
Bliss OS is distributed as a bootable installer ISO, so the final qcow2 is
created by installing Android into a virtual disk just like a normal operating
system.

The current catalog entry uses the SourceForge FOSS build:

```text
BlissOS-14.3-x86_64-202107242243_k-android12-5.10.50-ax86_m-21.1.3_r-x86_foss_cros-hd.iso
```

Source folder:

```text
https://sourceforge.net/projects/blissos-dev/files/Android-Generic/PC/bliss/R/foss/
```

## 1. Install host tools

Fedora:

```bash
sudo dnf install qemu-system-x86 qemu-img
sudo usermod -aG kvm "$USER"
```

Ubuntu/Debian:

```bash
sudo apt install qemu-system-x86 qemu-utils
sudo usermod -aG kvm "$USER"
```

Log out and back in after changing groups. Verify:

```bash
test -r /dev/kvm && test -w /dev/kvm && echo kvm-ok
```

## 2. Prepare the install disk

From this repository:

```bash
python3 scripts/build_bliss_qcow.py prepare   --image blissos-14.3-x86_64-foss   --out dist   --disk-gib 24
```

This downloads the ISO, verifies the SourceForge SHA1 from `images.json`, and
creates:

```text
dist/blissos-14.3-x86_64-foss/BlissOS-14.3-x86_64-202107242243_k-android12-5.10.50-ax86_m-21.1.3_r-x86_foss_cros-hd.iso
dist/blissos-14.3-x86_64-foss/blissos-14.3-x86_64-foss.qcow2
dist/blissos-14.3-x86_64-foss/manifest.json
```

## 3. Boot the installer

```bash
python3 scripts/build_bliss_qcow.py run-installer   --image blissos-14.3-x86_64-foss   --out dist   --display gtk   --memory-mib 4096   --cpus 4
```

In the Bliss OS / Android-x86 installer, install to the virtual hard disk:

1. Choose installation to hard disk.
2. Create one primary bootable partition on the qcow2 disk if the installer asks.
3. Format it as `ext4`.
4. Install GRUB when asked.
5. Skip EFI GRUB unless you intentionally booted the VM with UEFI firmware.
6. Allow read-write `/system` if you plan to preconfigure ADB or debugging.
7. Reboot after installation and shut down the VM when Android reaches setup.

Do not create a Linux username. Android creates its default owner profile, user
`0`, during first boot. For a public release image, avoid personal account login
and leave setup generic.

If the installer does not see the disk with virtio, retry with SATA:

```bash
python3 scripts/build_bliss_qcow.py run-installer   --image blissos-14.3-x86_64-foss   --out dist   --display gtk   --disk-interface sata
```

## 4. Verify the installed qcow2

Boot without the ISO:

```bash
python3 scripts/build_bliss_qcow.py boot   --image blissos-14.3-x86_64-foss   --out dist   --display gtk
```

If this command boots, the disk matches the current WeDroid runtime model: the
application only needs the installed qcow2.

## 5. Preconfigure ADB over TCP

Current WeDroid forwards host `127.0.0.1:5555` to guest `:5555`. The guest image
must run `adbd` on TCP port 5555 for app install/logcat automation to work.

Check from the host while the VM is running:

```bash
adb connect 127.0.0.1:5555
adb shell getprop service.adb.tcp.port
```

If ADB over TCP is not enabled, use a root shell inside the guest if the image
allows it:

```bash
su
setprop service.adb.tcp.port 5555
setprop persist.adb.tcp.port 5555
stop adbd
start adbd
```

Then retry:

```bash
adb connect 127.0.0.1:5555
adb shell id
```

For public releases, prefer a debug/developer image with no personal accounts.

## 6. Package the installed image

After the installed qcow2 boots without the ISO and ADB behavior is acceptable:

```bash
python3 scripts/build_bliss_qcow.py package   --image blissos-14.3-x86_64-foss   --out dist   --installed
```

Upload the generated `*.qcow2.tar.gz` and `SHA256SUMS` to the GitHub release.
The manifest is included inside the tarball.

## 7. Use in WeDroid

The WeDroid device should point `image` to the installed qcow2. It should not set
or expect `install_iso`; the app boots the disk directly with QEMU/libmks.
