#!/usr/bin/env python3
"""Convert Android SDK system-image partition files to qcow2 for experiments."""

from __future__ import annotations

import argparse
import datetime as dt
import shutil
import zipfile
from pathlib import Path

from common import artifact_record, download, ensure_tool, run, verify_sha256, write_json

SDK_NOTICE = """
Android SDK system images are SDK components. This script is for local experiments
only and requires you to accept the Android SDK license. Do not publish the output
as GitHub release artifacts unless redistribution is explicitly allowed.
""".strip()


def extract_zip(zip_path: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(dest)


def convert_img(src: Path, dest: Path, work: Path) -> None:
    ensure_tool("qemu-img")
    candidate = src
    tmp_raw = work / f"{src.stem}.raw"

    try:
        run(["qemu-img", "convert", "-O", "qcow2", str(candidate), str(dest)])
        return
    except Exception:
        if not shutil.which("simg2img"):
            raise SystemExit(
                f"qemu-img could not convert {src}. Install android-sdk-libsparse-utils/simg2img "
                "if this is an Android sparse image."
            )

    run(["simg2img", str(src), str(tmp_raw)])
    run(["qemu-img", "convert", "-f", "raw", "-O", "qcow2", str(tmp_raw), str(dest)])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="artifact identifier, e.g. android-36-google-apis-x86_64")
    parser.add_argument("--url", required=True, help="official Android SDK package zip URL")
    parser.add_argument("--out", type=Path, default=Path("dist/android-sdk"))
    parser.add_argument("--sha256")
    parser.add_argument("--force-download", action="store_true")
    parser.add_argument("--accept-android-sdk-license", action="store_true")
    args = parser.parse_args()

    if not args.accept_android_sdk_license:
        raise SystemExit(SDK_NOTICE + "\n\nPass --accept-android-sdk-license to continue.")

    base = args.out / args.id
    downloads = base / "downloads"
    extracted = base / "extracted"
    qcow = base / "qcow2"
    qcow.mkdir(parents=True, exist_ok=True)

    zip_path = download(args.url, downloads / f"{args.id}.zip", force=args.force_download)
    zip_sha256 = verify_sha256(zip_path, args.sha256)
    extract_zip(zip_path, extracted)

    converted = []
    for src in sorted(extracted.rglob("*.img")):
        if src.name.startswith(("ramdisk", "kernel")):
            continue
        dest = qcow / f"{src.stem}.qcow2"
        convert_img(src, dest, base / "work")
        converted.append(dest)

    if not converted:
        raise SystemExit("No convertible .img files were found in the SDK package")

    manifest = {
        "schema": 1,
        "id": args.id,
        "kind": "android_sdk_partition_qcow2",
        "bootable": False,
        "redistributable": False,
        "notice": SDK_NOTICE,
        "source": {"url": args.url, "sha256": zip_sha256},
        "artifacts": [artifact_record(path) for path in converted],
        "build": {
            "created_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "tool": "scripts/build_android_sdk_qcow.py",
        },
    }
    write_json(base / "manifest.json", manifest)
    print(base / "manifest.json")


if __name__ == "__main__":
    main()
