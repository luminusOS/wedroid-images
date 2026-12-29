#!/usr/bin/env python3
"""Shared helpers for WeDroid image build scripts."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = "wedroid-images/0.1"


def load_catalog(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def find_image(catalog: dict[str, Any], image_id: str, *, kind: str | None = None) -> dict[str, Any]:
    for image in catalog.get("images", []):
        if image.get("id") == image_id and (kind is None or image.get("kind") == kind):
            return image
    suffix = f" with kind {kind}" if kind else ""
    raise SystemExit(f"Image '{image_id}'{suffix} was not found in the catalog")


def ensure_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise SystemExit(f"Required tool not found in PATH: {name}")
    return path


def run(args: list[str], *, cwd: Path | None = None) -> None:
    print("+ " + " ".join(args), file=sys.stderr)
    subprocess.run(args, cwd=cwd, check=True)


def hash_file(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_file(path: Path) -> str:
    return hash_file(path, "sha256")


def sha1_file(path: Path) -> str:
    return hash_file(path, "sha1")


def download(url: str, dest: Path, *, force: bool = False) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        print(f"Using cached file: {dest}", file=sys.stderr)
        return dest

    part = dest.with_suffix(dest.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    print(f"Downloading {url}", file=sys.stderr)
    with urllib.request.urlopen(request) as response, part.open("wb") as handle:
        total = int(response.headers.get("Content-Length", "0") or "0")
        copied = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            handle.write(chunk)
            copied += len(chunk)
            if total:
                pct = copied * 100 / total
                print(
                    f"\r{copied / (1024 * 1024):.1f} MiB / "
                    f"{total / (1024 * 1024):.1f} MiB ({pct:.1f}%)",
                    end="",
                    file=sys.stderr,
                )
        if total:
            print(file=sys.stderr)
    part.replace(dest)
    return dest


def verify_hash(path: Path, expected: str | None, algorithm: str) -> str:
    actual = hash_file(path, algorithm)
    if expected and actual.lower() != expected.lower():
        raise SystemExit(
            f"{algorithm.upper()} mismatch for {path}: expected {expected}, got {actual}"
        )
    return actual


def verify_sha256(path: Path, expected: str | None) -> str:
    return verify_hash(path, expected, "sha256")


def verify_sha1(path: Path, expected: str | None) -> str:
    return verify_hash(path, expected, "sha1")


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")


def artifact_record(path: Path) -> dict[str, Any]:
    return {
        "path": path.name,
        "size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def repo_root_from_script(script: Path) -> Path:
    return script.resolve().parents[1]


def env_flag(name: str) -> bool:
    return os.environ.get(name, "").lower() in {"1", "true", "yes", "on"}


def convert_img_to_qcow2(src: Path, dest: Path, work: Path) -> None:
    ensure_tool("qemu-img")
    dest.parent.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    tmp_raw = work / f"{src.stem}.raw"

    try:
        run(["qemu-img", "convert", "-O", "qcow2", str(src), str(dest)])
        return
    except subprocess.CalledProcessError:
        simg2img = shutil.which("simg2img")
        if not simg2img:
            raise SystemExit(
                f"qemu-img could not convert {src}. Install simg2img "
                "if this is an Android sparse image."
            )

    run([simg2img, str(src), str(tmp_raw)])
    run(["qemu-img", "convert", "-f", "raw", "-O", "qcow2", str(tmp_raw), str(dest)])
