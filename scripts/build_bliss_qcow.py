#!/usr/bin/env python3
"""Prepare, install, verify, and package Bliss OS qcow2 images for WeDroid."""

from __future__ import annotations

import argparse
import datetime as dt
import tarfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from common import (
    artifact_record,
    download,
    ensure_tool,
    find_image,
    load_catalog,
    repo_root_from_script,
    run,
    verify_sha1,
    verify_sha256,
    write_json,
)


def default_catalog() -> Path:
    return repo_root_from_script(Path(__file__)) / "images.json"


def source_file_name(image: dict[str, Any]) -> str:
    if image.get("file"):
        return image["file"]
    name = Path(urlparse(image["url"]).path).name
    return name if name else "source.iso"


def image_paths(out: Path, image: dict[str, Any]) -> dict[str, Path]:
    image_id = image["id"]
    base = out / image_id
    return {
        "base": base,
        "iso": base / source_file_name(image),
        "disk": base / f"{image_id}.qcow2",
        "manifest": base / "manifest.json",
        "archive": out / f"{image_id}.qcow2.tar.gz",
        "checksums": out / "SHA256SUMS",
    }


def verify_source_image(iso: Path, image: dict[str, Any]) -> dict[str, str]:
    hashes: dict[str, str] = {}
    if image.get("sha256"):
        hashes["sha256"] = verify_sha256(iso, image["sha256"])
    if image.get("sha1"):
        hashes["sha1"] = verify_sha1(iso, image["sha1"])
    if not hashes:
        hashes["sha256"] = verify_sha256(iso, None)
    if image.get("md5"):
        hashes["md5"] = image["md5"]
    return hashes


def base_manifest(
    image: dict[str, Any],
    iso: Path,
    disk: Path,
    source_hashes: dict[str, str],
    *,
    installed: bool,
) -> dict[str, Any]:
    return {
        "schema": 1,
        "id": image["id"],
        "name": image["name"],
        "kind": "bliss_qcow2",
        "installed": installed,
        "bootable": installed,
        "architecture": image.get("architecture"),
        "android_version": image.get("android_version"),
        "source": {
            "kind": image["kind"],
            "project": image.get("source_project"),
            "url": image["url"],
            "file": iso.name,
            "hashes": source_hashes,
        },
        "disk": {
            "file": disk.name,
            "format": "qcow2",
            "size_bytes": disk.stat().st_size if disk.exists() else 0,
        },
        "runtime": {
            "hypervisor": "qemu",
            "display": "dbus via WeDroid/libmks after installation",
            "app_consumes_iso": False,
        },
        "build": {
            "created_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "tool": "scripts/build_bliss_qcow.py",
        },
    }


def prepare(args: argparse.Namespace) -> dict[str, Path]:
    catalog = load_catalog(args.catalog)
    image = find_image(catalog, args.image, kind="bliss_iso")
    paths = image_paths(args.out, image)
    paths["base"].mkdir(parents=True, exist_ok=True)

    iso = download(image["url"], paths["iso"], force=args.force_download)
    source_hashes = verify_source_image(iso, image)

    ensure_tool("qemu-img")
    disk = paths["disk"]
    if disk.exists() and args.force_disk:
        disk.unlink()
    if not disk.exists():
        disk_size = f"{args.disk_gib or image.get('default_disk_gib', 24)}G"
        run(["qemu-img", "create", "-f", "qcow2", str(disk), disk_size])

    manifest = base_manifest(image, iso, disk, source_hashes, installed=False)
    manifest["notes"] = [
        "The qcow2 disk exists but is not an installed Android system yet.",
        "Run the Bliss OS installer into this disk before publishing a release artifact.",
    ]
    write_json(paths["manifest"], manifest)
    return paths


def append_disk_args(qemu: list[str], disk: Path, interface: str) -> None:
    if interface == "virtio":
        qemu.extend(["-drive", f"file={disk},format=qcow2,if=virtio"])
    elif interface == "ide":
        qemu.extend(["-drive", f"file={disk},format=qcow2,if=ide"])
    elif interface == "sata":
        qemu.extend([
            "-device",
            "ahci,id=ahci0",
            "-drive",
            f"file={disk},format=qcow2,if=none,id=systemdisk",
            "-device",
            "ide-hd,drive=systemdisk,bus=ahci0.0",
        ])
    else:
        raise SystemExit(f"Unsupported disk interface: {interface}")


def base_qemu_args(args: argparse.Namespace) -> list[str]:
    qemu = ["qemu-system-x86_64"]
    if args.kvm:
        qemu.extend(["-enable-kvm", "-cpu", "host"])
    else:
        qemu.extend(["-machine", "accel=tcg"])
    qemu.extend(["-m", str(args.memory_mib), "-smp", str(args.cpus)])
    return qemu


def append_display_args(qemu: list[str], display: str) -> None:
    if display == "none":
        qemu.extend(["-display", "none", "-serial", "mon:stdio"])
    elif display == "vnc":
        qemu.extend(["-display", "vnc=:1"])
    else:
        qemu.extend(["-display", display])


def append_common_devices(qemu: list[str], *, adb: bool) -> None:
    qemu.extend([
        "-device",
        "virtio-vga",
        "-device",
        "virtio-tablet-pci",
        "-device",
        "virtio-keyboard-pci",
    ])
    hostfwd = ",hostfwd=tcp:127.0.0.1:5555-:5555" if adb else ""
    qemu.extend([
        "-netdev",
        f"user,id=net0{hostfwd}",
        "-device",
        "virtio-net-pci,netdev=net0",
    ])


def run_installer(args: argparse.Namespace) -> None:
    paths = prepare(args)
    ensure_tool("qemu-system-x86_64")

    qemu = base_qemu_args(args)
    append_disk_args(qemu, paths["disk"], args.disk_interface)
    qemu.extend(["-cdrom", str(paths["iso"]), "-boot", "d"])
    append_common_devices(qemu, adb=False)
    append_display_args(qemu, args.display)
    run(qemu)


def boot(args: argparse.Namespace) -> None:
    catalog = load_catalog(args.catalog)
    image = find_image(catalog, args.image, kind="bliss_iso")
    paths = image_paths(args.out, image)
    if not paths["disk"].exists():
        raise SystemExit(f"Missing qcow2 disk: {paths['disk']}")
    ensure_tool("qemu-system-x86_64")

    qemu = base_qemu_args(args)
    append_disk_args(qemu, paths["disk"], args.disk_interface)
    append_common_devices(qemu, adb=not args.no_adb_forward)
    append_display_args(qemu, args.display)
    run(qemu)


def package(args: argparse.Namespace) -> None:
    catalog = load_catalog(args.catalog)
    image = find_image(catalog, args.image, kind="bliss_iso")
    paths = image_paths(args.out, image)
    if not paths["disk"].exists():
        raise SystemExit(f"Missing qcow2 disk: {paths['disk']}")
    if not args.installed and not args.allow_uninstalled:
        raise SystemExit("Refusing to package an image that was not marked --installed")

    source_hashes: dict[str, str] = {}
    if paths["iso"].exists():
        source_hashes = verify_source_image(paths["iso"], image)
    manifest = base_manifest(image, paths["iso"], paths["disk"], source_hashes, installed=args.installed)
    if not args.installed:
        manifest["notes"] = ["Packaged with --allow-uninstalled; do not publish as a final image."]
    write_json(paths["manifest"], manifest)

    with tarfile.open(paths["archive"], "w:gz") as archive:
        archive.add(paths["disk"], arcname=paths["disk"].name)
        archive.add(paths["manifest"], arcname=paths["manifest"].name)

    records = [artifact_record(paths["archive"]), artifact_record(paths["manifest"])]
    lines = [f"{item['sha256']}  {item['path']}" for item in records]
    paths["checksums"].write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(paths["archive"])


def add_common_image_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--catalog", type=Path, default=default_catalog())
    p.add_argument("--image", default="blissos-14.3-x86_64-foss")
    p.add_argument("--out", type=Path, default=Path("dist"))


def add_qemu_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--display", choices=["gtk", "sdl", "vnc", "none"], default="gtk")
    p.add_argument("--memory-mib", type=int, default=4096)
    p.add_argument("--cpus", type=int, default=4)
    p.add_argument("--disk-interface", choices=["virtio", "sata", "ide"], default="virtio")
    p.add_argument("--no-kvm", dest="kvm", action="store_false")
    p.set_defaults(kvm=True)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    root.set_defaults(func=None)
    sub = root.add_subparsers(required=True)

    prepare_p = sub.add_parser("prepare", help="download ISO and create a qcow2 install disk")
    add_common_image_options(prepare_p)
    prepare_p.add_argument("--disk-gib", type=int)
    prepare_p.add_argument("--force-download", action="store_true")
    prepare_p.add_argument("--force-disk", action="store_true")
    prepare_p.set_defaults(func=prepare)

    install_p = sub.add_parser("run-installer", help="boot the Bliss OS installer against the qcow2 disk")
    add_common_image_options(install_p)
    add_qemu_options(install_p)
    install_p.add_argument("--disk-gib", type=int)
    install_p.add_argument("--force-download", action="store_true")
    install_p.add_argument("--force-disk", action="store_true")
    install_p.set_defaults(func=run_installer)

    boot_p = sub.add_parser("boot", help="boot the installed qcow2 without the ISO")
    add_common_image_options(boot_p)
    add_qemu_options(boot_p)
    boot_p.add_argument("--no-adb-forward", action="store_true")
    boot_p.set_defaults(func=boot)

    package_p = sub.add_parser("package", help="package an installed qcow2 disk and manifest")
    add_common_image_options(package_p)
    package_p.add_argument("--installed", action="store_true")
    package_p.add_argument("--allow-uninstalled", action="store_true")
    package_p.set_defaults(func=package)
    return root


def main() -> None:
    args = parser().parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    args.func(args)


if __name__ == "__main__":
    main()
