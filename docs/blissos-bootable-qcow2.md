# Bliss OS bootable qcow2

This is the recommended way to create the first WeDroid-ready release image.
Bliss OS and Android-x86 are distributed as installer ISOs, so the final qcow2 is
created by installing Android into a virtual disk just like a normal operating
system.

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

## 2. Prepare the install kit

From this repository:

```bash
python3 scripts/build_bliss_qcow.py prepare \
  --image blissos-16.9.7-gapps \
  --out dist \
  --disk-gib 24
```

Use `blissos-16.9.7-foss` if you do not want Google apps in the base image.

This creates:

```text
dist/blissos-16.9.7-gapps/source.iso
dist/blissos-16.9.7-gapps/blissos-16.9.7-gapps.qcow2
dist/blissos-16.9.7-gapps/manifest.json
```

## 3. Boot the installer

```bash
python3 scripts/build_bliss_qcow.py run-installer \
  --image blissos-16.9.7-gapps \
  --out dist \
  --display gtk \
  --memory-mib 4096 \
  --cpus 4
```

In the Bliss OS / Android-x86 installer, install to the virtual hard disk:

1. Choose installation to hard disk.
2. Create one primary bootable partition on the qcow2 disk if the installer asks.
3. Format it as `ext4`.
4. Install GRUB when asked.
5. Skip EFI GRUB unless you intentionally booted the VM with UEFI firmware.
6. Allow read-write `/system` if you plan to preconfigure ADB or debugging.
7. Reboot after installation and shut down the VM when Android reaches setup.

Do not create a Linux username. Android will create its default owner profile
(user `0`) during first boot. For a public release image, avoid personal account
login and leave the setup as generic as possible.

## 4. Verify with a WeDroid-like QEMU command

Boot without the ISO:

```bash
qemu-system-x86_64 \
  -enable-kvm -cpu host -machine q35 \
  -smp 4 -m 4096M \
  -display gtk,gl=on \
  -device virtio-vga-gl \
  -device virtio-multitouch-pci \
  -device virtio-keyboard-pci \
  -device virtio-tablet-pci \
  -audiodev pipewire,id=snd0 \
  -device virtio-sound-pci,audiodev=snd0 \
  -netdev user,id=n0,hostfwd=tcp:127.0.0.1:5555-:5555 \
  -device virtio-net-pci,netdev=n0 \
  -drive file=dist/blissos-16.9.7-gapps/blissos-16.9.7-gapps.qcow2,if=virtio,format=qcow2
```

If this command boots, the disk matches the current WeDroid boot model.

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
python3 scripts/build_bliss_qcow.py package \
  --image blissos-16.9.7-gapps \
  --out dist \
  --installed
```

Upload the generated `*.qcow2.tar.gz`, `manifest.json`, and `SHA256SUMS` to the
GitHub release.

## 7. Use in WeDroid

The WeDroid device should point `image` to the installed qcow2 and should not set
`install_iso` anymore. The app will boot the disk directly.
