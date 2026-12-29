#!/usr/bin/env python3
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from common import (
    ensure_tool,
    find_image,
    load_catalog,
    repo_root_from_script,
    sha256_file,
    write_json,
)

CATALOG = repo_root_from_script(Path(__file__)) / "images.json"
BOOT_FILES = {"kernel": 128 << 20, "initrd": 256 << 20, "cmdline": 4096}


def validate_boot(boot: Path) -> None:
    for name, limit in BOOT_FILES.items():
        path = boot / name
        if not path.is_file() or not 0 < path.stat().st_size <= limit:
            raise SystemExit(f"Missing or invalid boot file: {path}")
    with (boot / "kernel").open("rb") as kernel:
        header = kernel.read(0x238)
    if (
        len(header) != 0x238
        or header[0x202:0x206] != b"HdrS"
        or int.from_bytes(header[0x206:0x208], "little") < 0x20C
        or not header[0x236] & 1
    ):
        raise SystemExit("Expected an x86_64 Linux kernel")
    cmdline = (boot / "cmdline").read_text(encoding="utf-8").strip()
    if not cmdline or not cmdline.isprintable():
        raise SystemExit("Expected a single line of kernel parameters in cmdline")


def validate_disk(disk: Path) -> None:
    if not disk.is_file() or not 0 < disk.stat().st_size <= 32 << 30:
        raise SystemExit("Expected a raw GPT disk of at most 32 GiB")
    sfdisk = ensure_tool("sfdisk")
    subprocess.run([sfdisk, "--verify", disk], check=True)
    table = json.loads(subprocess.check_output([sfdisk, "--json", disk]))["partitiontable"]
    names = [item.get("name") for item in table["partitions"]]
    if table["label"] != "gpt" or names.count("super") != 1 or names.count("userdata") != 1:
        raise SystemExit("Expected one super and one userdata partition on a GPT disk")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Package local x86_64 Googlebook VM files for native QEMU and NVMe."
    )
    parser.add_argument("--disk", required=True, type=Path, help="Complete raw GPT disk")
    parser.add_argument(
        "--boot-dir", required=True, type=Path, help="Matching kernel, initrd and cmdline"
    )
    parser.add_argument("--out", required=True, type=Path, help="New package directory")
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink():
        parser.error(f"Output already exists: {args.out}")
    entry = find_image(load_catalog(CATALOG), "googlebook-x86_64-q35", kind="local_q35")
    disk = args.disk.absolute()
    validate_boot(args.boot_dir)
    validate_disk(disk)
    qemu_img = ensure_tool("qemu-img")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        package = Path(tmp) / "package"
        package.mkdir()
        for name in BOOT_FILES:
            shutil.copyfile(args.boot_dir / name, package / name)
        image = package / "super_disk.qcow2"
        subprocess.run([qemu_img, "convert", "-f", "raw", "-O", "qcow2", disk, image], check=True)
        subprocess.run([qemu_img, "check", "-f", "qcow2", image], check=True)
        subprocess.run([qemu_img, "compare", "-f", "raw", "-F", "qcow2", disk, image], check=True)
        write_json(
            package / "manifest.json",
            {
                "version": 1,
                "arch": entry["architecture"],
                "machine": entry["machine"],
                "storage": entry["storage"],
            },
        )
        sums = "".join(f"{sha256_file(path)}  {path.name}\n" for path in sorted(package.iterdir()))
        (package / "SHA256SUMS").write_text(sums, encoding="ascii")
        package.rename(args.out)
    print(f"Verified disk copy in {args.out}. Android boot has not been tested.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
