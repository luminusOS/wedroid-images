#!/usr/bin/env python3
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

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


def extract_boot_zip(boot_zip: Path, dest: Path) -> None:
    if not boot_zip.is_file():
        raise SystemExit(f"Missing boot ZIP: {boot_zip}")
    try:
        with ZipFile(boot_zip) as archive:
            names = archive.namelist()
            if sorted(names) != sorted(BOOT_FILES):
                raise SystemExit("Expected a boot ZIP with only kernel, initrd and cmdline")
            for name, limit in BOOT_FILES.items():
                info = archive.getinfo(name)
                if info.is_dir() or not 0 < info.file_size <= limit:
                    raise SystemExit(f"Invalid size for boot file: {name}")
                written = 0
                with archive.open(info) as source, (dest / name).open("xb") as target:
                    while chunk := source.read(65536):
                        written += len(chunk)
                        if written > limit:
                            raise SystemExit(f"Oversized boot file: {name}")
                        target.write(chunk)
                if written == 0:
                    raise SystemExit(f"Empty boot file: {name}")
    except BadZipFile as error:
        raise SystemExit(f"Invalid boot ZIP: {error}") from error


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


def build(disk: Path, boot: Path, out: Path) -> None:
    validate_boot(boot)
    validate_disk(disk)
    entry = find_image(load_catalog(CATALOG), "googlebook-x86_64-q35", kind="local_q35")
    qemu_img = ensure_tool("qemu-img")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        package = Path(tmp) / "package"
        package.mkdir()
        for name in BOOT_FILES:
            shutil.copyfile(boot / name, package / name)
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
        package.rename(out)
    print(f"Verified disk copy in {out}. Android boot has not been tested.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Package local x86_64 Googlebook VM files for native QEMU and NVMe."
    )
    parser.add_argument("--disk", required=True, type=Path, help="Complete raw GPT disk")
    boot = parser.add_mutually_exclusive_group(required=True)
    boot.add_argument("--boot-dir", type=Path, help="Directory with kernel, initrd and cmdline")
    boot.add_argument("--boot-zip", type=Path, help="ZIP with only kernel, initrd and cmdline")
    parser.add_argument("--out", required=True, type=Path, help="New package directory")
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink():
        parser.error(f"Output already exists: {args.out}")
    disk = args.disk.absolute()
    if args.boot_zip:
        with TemporaryDirectory() as tmp:
            boot_dir = Path(tmp) / "boot"
            boot_dir.mkdir()
            extract_boot_zip(args.boot_zip, boot_dir)
            build(disk, boot_dir, args.out)
    else:
        build(disk, args.boot_dir, args.out)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
