#!/usr/bin/env python3
"""Build and package a LineageOS emulator-style image bundle for WeDroid."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import tarfile
from pathlib import Path
from typing import Any

from common import artifact_record, ensure_tool, repo_root_from_script, run, sha256_file, write_json

DEFAULT_MANIFEST_URL = "https://github.com/LineageOS/android.git"
DEFAULT_BRANCH = "lineage-23.0"
DEFAULT_LUNCH = "lineage_sdk_phone_x86_64-userdebug"
DEFAULT_PRODUCT = "sdk_phone_x86_64"
DEFAULT_MAKE_TARGETS = "dist"
BUNDLE_KIND = "wedroid_lineage_emulator_bundle"
MIN_SYNC_FREE_GIB = 250
MIN_BUILD_FREE_GIB = 500

CANDIDATE_ARTIFACTS = [
    "kernel-ranchu",
    "kernel",
    "ramdisk.img",
    "system.img",
    "vendor.img",
    "userdata.img",
    "vbmeta.img",
    "dtb.img",
    "advancedFeatures.ini",
    "build.prop",
]

REQUIRED_ARTIFACTS = ["ramdisk.img", "system.img"]


def repo_root() -> Path:
    return repo_root_from_script(Path(__file__))


def existing_path_for_usage(path: Path) -> Path:
    path = path.resolve()
    while not path.exists():
        parent = path.parent
        if parent == path:
            return Path("/")
        path = parent
    return path


def free_gib(path: Path) -> float:
    usage = shutil.disk_usage(existing_path_for_usage(path))
    return usage.free / (1024 ** 3)


def require_free_space(path: Path, min_free_gib: int, phase: str) -> None:
    available = free_gib(path)
    if available < min_free_gib:
        raise SystemExit(
            f"Not enough free disk space for LineageOS {phase}.\n"
            f"Path: {path}\n"
            f"Available: {available:.1f} GiB\n"
            f"Required minimum: {min_free_gib} GiB\n"
            "Use --workspace on a larger disk, for example /mnt/android-build/lineage, "
            "or run this on a remote/self-hosted builder."
        )


def maybe_check_disk(args: argparse.Namespace, default_min_gib: int, phase: str) -> None:
    if getattr(args, "skip_disk_check", False):
        return
    require_free_space(args.workspace, getattr(args, "min_free_gib", default_min_gib), phase)


def command_check_disk(args: argparse.Namespace) -> None:
    available = free_gib(args.workspace)
    print(f"workspace={args.workspace}")
    print(f"free_gib={available:.1f}")
    print(f"sync_min_gib={MIN_SYNC_FREE_GIB}")
    print(f"build_min_gib={MIN_BUILD_FREE_GIB}")


def copy_local_manifest(source: Path, workspace: Path) -> None:
    if not source.exists():
        return
    target = workspace / ".repo" / "local_manifests" / source.name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def require_repo_initialized(workspace: Path) -> None:
    if not (workspace / ".repo").exists():
        raise SystemExit(
            f"{workspace} is not initialized. Run:\n"
            f"  python3 scripts/build_lineage_bundle.py init --workspace {workspace}"
        )


def require_synced_tree(workspace: Path) -> None:
    require_repo_initialized(workspace)
    envsetup = workspace / "build" / "envsetup.sh"
    if not envsetup.exists():
        raise SystemExit(
            f"LineageOS sources are not synced yet: missing {envsetup}.\n"
            "repo init only creates .repo metadata; it does not download the source tree.\n"
            "Run this before build:\n"
            f"  python3 scripts/build_lineage_bundle.py sync --workspace {workspace} --jobs $(nproc)"
        )


def shell_build_command(lunch: str, make_targets: str) -> str:
    return (
        "set -euo pipefail; "
        "source build/envsetup.sh; "
        f"lunch {lunch}; "
        f"mka {make_targets}"
    )


def command_init(args: argparse.Namespace) -> None:
    ensure_tool("repo")
    args.workspace.mkdir(parents=True, exist_ok=True)
    run([
        "repo",
        "init",
        "-u",
        args.manifest_url,
        "-b",
        args.branch,
        "--git-lfs",
    ], cwd=args.workspace)
    copy_local_manifest(args.local_manifest, args.workspace)


def command_sync(args: argparse.Namespace) -> None:
    ensure_tool("repo")
    require_repo_initialized(args.workspace)
    maybe_check_disk(args, MIN_SYNC_FREE_GIB, "sync")
    copy_local_manifest(args.local_manifest, args.workspace)
    run([
        "repo",
        "sync",
        "-c",
        "--no-tags",
        "--no-clone-bundle",
        f"-j{args.jobs}",
    ], cwd=args.workspace)


def command_build(args: argparse.Namespace) -> None:
    ensure_tool("bash")
    require_synced_tree(args.workspace)
    maybe_check_disk(args, MIN_BUILD_FREE_GIB, "build")
    subprocess.run(
        ["bash", "-lc", shell_build_command(args.lunch, args.make_targets)],
        cwd=args.workspace,
        check=True,
    )


def product_out(workspace: Path, product: str) -> Path:
    return workspace / "out" / "target" / "product" / product


def collect_artifacts(out_dir: Path, extra: list[str]) -> list[Path]:
    names = list(dict.fromkeys(CANDIDATE_ARTIFACTS + extra))
    artifacts = [out_dir / name for name in names if (out_dir / name).exists()]
    missing_required = [name for name in REQUIRED_ARTIFACTS if not (out_dir / name).exists()]
    if missing_required:
        raise SystemExit(f"Missing required build artifacts in {out_dir}: {', '.join(missing_required)}")
    return artifacts


def make_userdata_qcow(out_dir: Path, dest: Path, size_gib: int) -> Path:
    ensure_tool("qemu-img")
    if dest.exists():
        return dest
    raw = out_dir / "userdata.img"
    if raw.exists():
        run(["qemu-img", "convert", "-O", "qcow2", str(raw), str(dest)])
    else:
        run(["qemu-img", "create", "-f", "qcow2", str(dest), f"{size_gib}G"])
    return dest


def command_package(args: argparse.Namespace) -> None:
    out_dir = args.out_dir or product_out(args.workspace, args.product)
    bundle_dir = args.output / args.bundle_id
    files_dir = bundle_dir / "images"
    files_dir.mkdir(parents=True, exist_ok=True)

    artifacts = collect_artifacts(out_dir, args.extra_artifact)
    copied: list[Path] = []
    for src in artifacts:
        dest = files_dir / src.name
        shutil.copy2(src, dest)
        copied.append(dest)

    userdata_qcow = make_userdata_qcow(out_dir, files_dir / "userdata.qcow2", args.userdata_gib)
    if userdata_qcow not in copied:
        copied.append(userdata_qcow)

    manifest: dict[str, Any] = {
        "schema": 1,
        "id": args.bundle_id,
        "kind": BUNDLE_KIND,
        "boot_model": "emulator_style",
        "lineage": {
            "manifest_url": args.manifest_url,
            "branch": args.branch,
            "lunch": args.lunch,
            "product": args.product,
        },
        "qemu": {
            "requires_backend": "emulator-style-images",
            "adb_guest_port": 5555,
            "userdata": "userdata.qcow2",
        },
        "artifacts": [artifact_record(path) for path in sorted(copied)],
        "build": {
            "created_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "tool": "scripts/build_lineage_bundle.py package",
        },
    }
    write_json(bundle_dir / "manifest.json", manifest)

    archive = args.output / f"{args.bundle_id}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(bundle_dir / "manifest.json", arcname=f"{args.bundle_id}/manifest.json")
        for path in sorted(copied):
            tar.add(path, arcname=f"{args.bundle_id}/images/{path.name}")

    sums = args.output / "SHA256SUMS"
    lines = [f"{sha256_file(archive)}  {archive.name}"]
    lines.extend(f"{sha256_file(path)}  {args.bundle_id}/images/{path.name}" for path in sorted(copied))
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(archive)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    sub = root.add_subparsers(required=True)

    def add_source_options(p: argparse.ArgumentParser) -> None:
        p.add_argument("--workspace", type=Path, default=Path("work/lineage"))
        p.add_argument("--manifest-url", default=DEFAULT_MANIFEST_URL)
        p.add_argument("--branch", default=DEFAULT_BRANCH)
        p.add_argument(
            "--local-manifest",
            type=Path,
            default=repo_root() / "manifests" / "wedroid-lineage.xml",
        )

    check_p = sub.add_parser("check-disk", help="show free disk space for the selected workspace")
    check_p.add_argument("--workspace", type=Path, default=Path("work/lineage"))
    check_p.set_defaults(func=command_check_disk)

    init_p = sub.add_parser("init", help="run repo init and install the WeDroid local manifest")
    add_source_options(init_p)
    init_p.set_defaults(func=command_init)

    sync_p = sub.add_parser("sync", help="run repo sync")
    add_source_options(sync_p)
    sync_p.add_argument("--jobs", type=int, default=os.cpu_count() or 8)
    sync_p.add_argument("--min-free-gib", type=int, default=MIN_SYNC_FREE_GIB)
    sync_p.add_argument("--skip-disk-check", action="store_true")
    sync_p.set_defaults(func=command_sync)

    build_p = sub.add_parser("build", help="run envsetup/lunch/mka inside a synced tree")
    add_source_options(build_p)
    build_p.add_argument("--lunch", default=DEFAULT_LUNCH)
    build_p.add_argument("--make-targets", default=DEFAULT_MAKE_TARGETS)
    build_p.add_argument("--min-free-gib", type=int, default=MIN_BUILD_FREE_GIB)
    build_p.add_argument("--skip-disk-check", action="store_true")
    build_p.set_defaults(func=command_build)

    package_p = sub.add_parser("package", help="package an existing Lineage product output")
    add_source_options(package_p)
    package_p.add_argument("--lunch", default=DEFAULT_LUNCH)
    package_p.add_argument("--product", default=DEFAULT_PRODUCT)
    package_p.add_argument("--out-dir", type=Path)
    package_p.add_argument("--output", type=Path, default=Path("dist/lineage"))
    package_p.add_argument("--bundle-id", default="wedroid-lineage-x86_64")
    package_p.add_argument("--userdata-gib", type=int, default=16)
    package_p.add_argument("--extra-artifact", action="append", default=[])
    package_p.set_defaults(func=command_package)

    all_p = sub.add_parser("all", help="init, sync, build and package")
    add_source_options(all_p)
    all_p.add_argument("--jobs", type=int, default=os.cpu_count() or 8)
    all_p.add_argument("--min-free-gib", type=int, default=MIN_BUILD_FREE_GIB)
    all_p.add_argument("--skip-disk-check", action="store_true")
    all_p.add_argument("--lunch", default=DEFAULT_LUNCH)
    all_p.add_argument("--product", default=DEFAULT_PRODUCT)
    all_p.add_argument("--make-targets", default=DEFAULT_MAKE_TARGETS)
    all_p.add_argument("--output", type=Path, default=Path("dist/lineage"))
    all_p.add_argument("--bundle-id", default="wedroid-lineage-x86_64")
    all_p.add_argument("--userdata-gib", type=int, default=16)
    all_p.add_argument("--extra-artifact", action="append", default=[])
    all_p.set_defaults(func=lambda args: (command_init(args), command_sync(args), command_build(args), command_package(args)))
    return root


def main() -> None:
    args = parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
