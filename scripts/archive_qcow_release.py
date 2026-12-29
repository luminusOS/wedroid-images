#!/usr/bin/env python3
import argparse
import hashlib
import io
import re
import tarfile
import tempfile
from pathlib import Path

DEFAULT_CHUNK_BYTES = 1800 * 1024 * 1024


class PartWriter(io.RawIOBase):
    def __init__(self, directory: Path, prefix: str, chunk_bytes: int):
        self.directory = directory
        self.prefix = prefix
        self.chunk_bytes = chunk_bytes
        self.parts: list[tuple[str, str]] = []
        self.index = 0
        self.stream = None

    def writable(self) -> bool:
        return True

    def flush(self) -> None:
        pass

    def write(self, data: bytes) -> int:
        view = memoryview(data)
        while view:
            if self.stream is None:
                name = f"{self.prefix}.part-{self.index:02d}"
                self.path = self.directory / name
                self.stream = self.path.open("xb")
                self.digest = hashlib.sha256()
                self.written = 0
            room = self.chunk_bytes - self.written
            piece = view[:room]
            self.stream.write(piece)
            self.digest.update(piece)
            self.written += len(piece)
            view = view[len(piece) :]
            if self.written == self.chunk_bytes:
                self._finish_part()
        return len(data)

    def _finish_part(self) -> None:
        if self.stream is None:
            return
        self.stream.close()
        self.parts.append((self.path.name, self.digest.hexdigest()))
        self.stream = None
        self.index += 1

    def close(self) -> None:
        if self.closed:
            return
        self._finish_part()
        super().close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create verified release archive parts for a WeDroid QCOW2 package."
    )
    parser.add_argument("--package", required=True, type=Path, help="Built package directory")
    parser.add_argument("--recipe", required=True, help="Package recipe identifier")
    parser.add_argument(
        "--out", required=True, type=Path, help="Directory for parts and their checksum file"
    )
    parser.add_argument("--chunk-bytes", type=int, default=DEFAULT_CHUNK_BYTES)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", args.recipe):
        parser.error("Recipe must contain lowercase letters, digits, hyphens and underscores")
    if args.chunk_bytes <= 0:
        parser.error("--chunk-bytes must be positive")
    package = args.package.resolve()
    if not package.is_dir() or not (package / "super_disk.qcow2").is_file():
        parser.error(f"Not a packaged QCOW2 image: {package}")
    args.out.mkdir(parents=True, exist_ok=True)
    prefix = f"{args.recipe}.tar.gz"
    checksum = args.out / f"{prefix}.SHA256SUMS"
    if checksum.exists() or any(args.out.glob(f"{prefix}.part-*")):
        raise SystemExit(f"Release files already exist in {args.out}")
    with tempfile.TemporaryDirectory(dir=args.out, prefix=".parts-") as tmp:
        writer = PartWriter(Path(tmp), prefix, args.chunk_bytes)
        with tarfile.open(fileobj=writer, mode="w|gz", compresslevel=1) as archive:
            archive.add(package, arcname=args.recipe)
        writer.close()
        if not writer.parts:
            raise SystemExit("No archive data written")
        for name, _ in writer.parts:
            (Path(tmp) / name).replace(args.out / name)
        checksums = "".join(f"{digest}  {name}\n" for name, digest in writer.parts)
        checksum.write_text(checksums, encoding="ascii")
    print(f"Wrote {len(writer.parts)} parts and {checksum.name} to {args.out}")


if __name__ == "__main__":
    main()
