#!/usr/bin/env python3
"""Clear the cross-device blob flag in the Googlebook 17068098 minigbm library."""
import argparse
import hashlib
from pathlib import Path

SOURCE_SHA256 = "d48536951fd0e9643e71a5c8843e90833ce3e212e182782185470e2fbbfad673"
OUTPUT_SHA256 = "0f83e42edb6b8e85bd843b1e360fc7e8dc6d41da192379bfb33ed37b0395ad02"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = bytearray(args.input.read_bytes())
    digest = hashlib.sha256(data).hexdigest()
    if digest != SOURCE_SHA256:
        raise SystemExit(f"unexpected libminigbm_gralloc.so sha256: {digest}")
    offset = 0x1473C
    if data[offset:offset + 5] != bytes.fromhex("b907000000"):
        raise SystemExit("unexpected virgl_blob_do_create instructions")
    data[offset + 1] = 0x03
    if hashlib.sha256(data).hexdigest() != OUTPUT_SHA256:
        raise SystemExit("patched libminigbm_gralloc.so hash mismatch")
    args.output.write_bytes(data)


if __name__ == "__main__":
    main()
