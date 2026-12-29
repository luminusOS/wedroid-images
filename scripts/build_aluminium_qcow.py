#!/usr/bin/env python3
import argparse
import hashlib
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from common import download, ensure_tool, find_image, load_catalog, repo_root_from_script

CATALOG = repo_root_from_script(Path(__file__)) / "images.json"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Package a local AluminiumOS x86_64 build for WeDroid and QEMU q35."
    )
    parser.add_argument(
        "--disk", required=True, type=Path, help="Raw GPT disk with super and userdata"
    )
    parser.add_argument(
        "--boot", required=True, type=Path, help="Matching kernel, initrd and cmdline ZIP"
    )
    parser.add_argument("--storage", required=True, choices=("nvme", "virtio"))
    parser.add_argument("--out", required=True, type=Path, help="New package directory")
    parser.add_argument("--exporter", type=Path, help="Offline copy of the pinned PR #8 exporter")
    args = parser.parse_args()

    if args.out.exists() or args.out.is_symlink():
        parser.error(f"Output already exists: {args.out}")
    for path in [args.disk, args.boot]:
        if not path.is_file():
            parser.error(f"Missing input: {path}")
    entry = find_image(load_catalog(CATALOG), "aluminiumos-x86_64-q35", kind="aluminium_qemu")
    with TemporaryDirectory() as tmp:
        exporter = args.exporter or download(entry["exporter_url"], Path(tmp) / "export_qcow2.py")
        source = exporter.read_bytes()
    if hashlib.sha256(source).hexdigest() != entry["exporter_sha256"]:
        parser.error("Unexpected SHA-256 for the AluminiumOS exporter")

    ensure_tool("sfdisk")
    ensure_tool("qemu-img")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    # Execute only the bytes that passed verification, isolated from local Python modules.
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-",
            args.disk.absolute(),
            args.out.absolute(),
            "--boot",
            args.boot.absolute(),
            "--storage",
            args.storage,
        ],
        input=source,
        check=True,
    )
    print(f"QEMU package: {args.out}. Android boot still requires a separate test.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
