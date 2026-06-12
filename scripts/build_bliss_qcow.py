#!/usr/bin/env python3
"""Prepare and package Bliss OS qcow2 images for WeDroid."""

from __future__ import annotations

import argparse
import datetime as dt
import tarfile
from pathlib import Path
from typing import Any

from common import artifact_record, download, ensure_tool, find_image, load_catalog, repo_root_from_script, run, verify_sha256, write_json


def default_catalog() -> Path:
    return repo_root_from_script(Path(__file__)) / "images.json"


def image_paths(out: Path, image_id: str) -> dict[str, Path]:
    base = out / image_id
    return {
        "base": base,
        "iso": base / "source.iso",
        "disk": base / f"{image_id}.qcow2",
        "manifest": base / "manifest.json",
        "archive": out / f"{image_id}.qcow2.tar.gz",
        "checksums": out / "SHA256SUMS",
    }


def base_manifest(image: dict[str, Any], iso: Path, disk: Path, iso_sha256: str, *, installed: bool) -> dict[str, Any]:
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
            "url": image["url"],
            "sha256": iso_sha256,
            "file": iso.name,
        },
        "disk": {
            "file": disk.name,
            "format": "qcow2",
            "size_bytes": disk.stat().st_size if disk.exists() else 0,
        },
        "build": {
            "created_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "tool": "scripts/build_bliss_qcow.py",
        },
    }


def prepare(args: argparse.Namespace) -> dict[str, Path]:
    catalog = load_catalog(args.catalog)
    image = find_image(catalog, args.image, kind="bliss_iso")
    paths = image_paths(args.out, image["id"])
    paths["base"].mkdir(parents=True, exist_ok=True)

    iso = download(image["url"], paths["iso"], force=args.force_download)
    iso_sha256 = verify_sha256(iso, image.get("sha256"))

    ensure_tool("qemu-img")
    disk = paths["disk"]
    if disk.exists() and args.force_disk:
        disk.unlink()
    if not disk.exists():
        disk_size = f"{args.disk_gib or image.get('default_disk_gib', 16)}G"
        run(["qemu-img", "create", "-f", "qcow2", str(disk), disk_size])

    manifest = base_manifest(image, iso, disk, iso_sha256, installed=False)
    manifest["notes"] = [
        "This qcow2 disk has been prepared for installation but is not marked as installed.",
        "Run the Bliss OS installer into this disk before publishing a final release artifact.",
    ]
    write_json(paths["manifest"], manifest)
    return paths


def run_installer(args: argparse.Namespace) -> None:
    paths = prepare(args)
    ensure_tool("qemu-system-x86_64")

    qemu = [
        "qemu-system-x86_64",
        "-enable-kvm" if args.kvm else "-machine",
    ]
    if not args.kvm:
        qemu.append("accel=tcg")
    qemu.extend([
        "-m", str(args.memory_mib),
        "-smp", str(args.cpus),
        "-drive", f"file={paths['disk']},format=qcow2,if=virtio",
        "-cdrom", str(paths["iso"]),
        "-boot", "d",
        "-device", "virtio-vga-gl" if args.display != "none" else "virtio-vga",
        "-device", "virtio-tablet",
        "-netdev", "user,id=net0",
        "-device", "virtio-net-pci,netdev=net0",
    ])

    if args.display == "none":
        qemu.extend(["-display", "none", "-serial", "mon:stdio"])
    elif args.display == "vnc":
        qemu.extend(["-display", "vnc=:1"])
    else:
        qemu.extend(["-display", args.display])

    run(qemu)


def package(args: argparse.Namespace) -> None:
    catalog = load_catalog(args.catalog)
    image = find_image(catalog, args.image, kind="bliss_iso")
    paths = image_paths(args.out, image["id"])
    if not paths["disk"].exists():
        raise SystemExit(f"Missing qcow2 disk: {paths['disk']}")
    if not args.installed and not args.allow_uninstalled:
        raise SystemExit("Refusing to package an image that was not marked --installed")

    iso_sha256 = "unknown"
    if paths["iso"].exists():
        iso_sha256 = verify_sha256(paths["iso"], image.get("sha256"))
    manifest = base_manifest(image, paths["iso"], paths["disk"], iso_sha256, installed=args.installed)
    if not args.installed:
        manifest["notes"] = ["Packaged with --allow-uninstalled; do not publish as a final device image."]
    write_json(paths["manifest"], manifest)

    with tarfile.open(paths["archive"], "w:gz") as archive:
        archive.add(paths["disk"], arcname=paths["disk"].name)
        archive.add(paths["manifest"], arcname=paths["manifest"].name)

    records = [artifact_record(paths["archive"]), artifact_record(paths["manifest"])]
    lines = [f"{item['sha256']}  {item['path']}" for item in records]
    paths["checksums"].write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(paths["archive"])


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    root.set_defaults(func=None)
    sub = root.add_subparsers(required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--catalog", type=Path, default=default_catalog())
        p.add_argument("--image", required=True)
        p.add_argument("--out", type=Path, default=Path("dist"))

    prepare_p = sub.add_parser("prepare", help="download ISO and create a qcow2 install disk")
    common(prepare_p)
    prepare_p.add_argument("--disk-gib", type=int)
    prepare_p.add_argument("--force-download", action="store_true")
    prepare_p.add_argument("--force-disk", action="store_true")
    prepare_p.set_defaults(func=prepare)

    install_p = sub.add_parser("run-installer", help="boot the Bliss OS installer against the qcow2 disk")
    common(install_p)
    install_p.add_argument("--disk-gib", type=int)
    install_p.add_argument("--force-download", action="store_true")
    install_p.add_argument("--force-disk", action="store_true")
    install_p.add_argument("--display", choices=["gtk", "sdl", "vnc", "none"], default="gtk")
    install_p.add_argument("--memory-mib", type=int, default=4096)
    install_p.add_argument("--cpus", type=int, default=4)
    install_p.add_argument("--no-kvm", dest="kvm", action="store_false")
    install_p.set_defaults(kvm=True, func=run_installer)

    package_p = sub.add_parser("package", help="package an installed qcow2 disk and manifest")
    common(package_p)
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
