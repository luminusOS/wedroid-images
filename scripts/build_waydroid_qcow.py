#!/usr/bin/env python3
"""Convert Waydroid OTA system/vendor images to qcow2 partition artifacts."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from common import artifact_record, convert_img_to_qcow2, download, verify_sha256, write_json

DEFAULT_SYSTEM_CHANNEL = "https://ota.waydro.id/system"
DEFAULT_VENDOR_CHANNEL = "https://ota.waydro.id/vendor"


def retrieve_json(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": "wedroid-images/0.1"})
    with urllib.request.urlopen(request) as response:
        return json.loads(response.read().decode("utf-8"))


def latest_response(channel_url: str) -> dict[str, Any]:
    responses = retrieve_json(channel_url).get("response", [])
    if not responses:
        raise SystemExit(f"No OTA responses found at {channel_url}")
    return max(responses, key=lambda item: int(item["datetime"]))


def extract_member(zip_path: Path, member_name: str, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        matches = [name for name in archive.namelist() if Path(name).name == member_name]
        if not matches:
            raise SystemExit(f"{member_name} was not found in {zip_path}")
        source = matches[0]
        target = dest / member_name
        with archive.open(source) as src, target.open("wb") as out:
            while True:
                chunk = src.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
        return target


def ota_urls(args: argparse.Namespace) -> tuple[str, str]:
    system_url = (
        f"{args.system_channel.rstrip('/')}/{args.rom_type}/"
        f"waydroid_{args.arch}/{args.system_type}.json"
    )
    vendor_url = f"{args.vendor_channel.rstrip('/')}/waydroid_{args.arch}/{args.vendor_type}.json"
    return system_url, vendor_url


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", default="x86_64")
    parser.add_argument("--rom-type", default="lineage")
    parser.add_argument("--system-type", choices=["VANILLA", "GAPPS"], default="VANILLA")
    parser.add_argument("--vendor-type", default="MAINLINE")
    parser.add_argument("--system-channel", default=DEFAULT_SYSTEM_CHANNEL)
    parser.add_argument("--vendor-channel", default=DEFAULT_VENDOR_CHANNEL)
    parser.add_argument("--out", type=Path, default=Path("dist/waydroid"))
    parser.add_argument("--force-download", action="store_true")
    parser.add_argument("--metadata-only", action="store_true", help="resolve OTA metadata without downloading images")
    args = parser.parse_args()

    system_ota_url, vendor_ota_url = ota_urls(args)
    system = latest_response(system_ota_url)
    vendor = latest_response(vendor_ota_url)

    artifact_id = (
        f"waydroid-{args.rom_type}-{args.system_type.lower()}-"
        f"{args.vendor_type.lower()}-{args.arch}"
    )

    if args.metadata_only:
        print(json.dumps({
            "id": artifact_id,
            "system_ota": system_ota_url,
            "vendor_ota": vendor_ota_url,
            "system": system,
            "vendor": vendor,
        }, indent=2, sort_keys=True))
        return

    base = args.out / artifact_id
    downloads = base / "downloads"
    extracted = base / "extracted"
    qcow = base / "qcow2"

    system_zip = download(system["url"], downloads / system["filename"], force=args.force_download)
    vendor_zip = download(vendor["url"], downloads / vendor["filename"], force=args.force_download)
    verify_sha256(system_zip, system["id"])
    verify_sha256(vendor_zip, vendor["id"])

    system_img = extract_member(system_zip, "system.img", extracted / "system")
    vendor_img = extract_member(vendor_zip, "vendor.img", extracted / "vendor")

    system_qcow = qcow / "system.qcow2"
    vendor_qcow = qcow / "vendor.qcow2"
    convert_img_to_qcow2(system_img, system_qcow, base / "work")
    convert_img_to_qcow2(vendor_img, vendor_qcow, base / "work")

    manifest = {
        "schema": 1,
        "id": artifact_id,
        "kind": "waydroid_partition_qcow2",
        "bootable": False,
        "redistributable": True,
        "architecture": args.arch,
        "rom_type": args.rom_type,
        "system_type": args.system_type,
        "vendor_type": args.vendor_type,
        "notes": [
            "Waydroid images are LineageOS-based system/vendor images for an LXC container.",
            "The converted qcow2 files are partition artifacts, not a complete QEMU boot disk.",
        ],
        "ota": {
            "system_channel": system_ota_url,
            "vendor_channel": vendor_ota_url,
        },
        "source": {
            "system": system,
            "vendor": vendor,
        },
        "artifacts": [artifact_record(system_qcow), artifact_record(vendor_qcow)],
        "build": {
            "created_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "tool": "scripts/build_waydroid_qcow.py",
        },
    }
    write_json(base / "manifest.json", manifest)
    print(base / "manifest.json")


if __name__ == "__main__":
    main()
