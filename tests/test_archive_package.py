import hashlib
import io
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/archive_qcow_release.py"
RECIPE = "googlebook-x86_64-q35"
CHECKSUM = f"{RECIPE}.tar.gz.SHA256SUMS"


class ArchivePackageTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.package = self.root / RECIPE
        self.package.mkdir()
        (self.package / "super_disk.qcow2").write_bytes(b"not really a qcow2" * 100)
        (self.package / "kernel").write_bytes(b"kernel payload")
        (self.package / "manifest.json").write_text('{"version":1}\n')
        (self.package / "SHA256SUMS").write_text("placeholder\n")
        self.out = self.root / "release"

    def command(self, overrides=None):
        values = {
            "--package": str(self.package),
            "--recipe": RECIPE,
            "--out": str(self.out),
            "--chunk-bytes": "256",
        }
        values.update(overrides or {})
        command = [sys.executable, "-B", SCRIPT]
        for key, value in values.items():
            command.extend([key, value])
        return command

    def test_parts_reassemble_to_the_original_package(self):
        result = subprocess.run(self.command(), text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        parts = sorted(self.out.glob(f"{RECIPE}.tar.gz.part-*"))
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(0 < part.stat().st_size <= 256 for part in parts))
        sums = {}
        for line in (self.out / CHECKSUM).read_text().splitlines():
            digest, name = line.split("  ")
            sums[name] = digest
        self.assertEqual(set(sums), {part.name for part in parts})
        for part in parts:
            self.assertEqual(hashlib.sha256(part.read_bytes()).hexdigest(), sums[part.name])

        archive = b"".join(part.read_bytes() for part in parts)
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
            extracted = Path(tempfile.mkdtemp(dir=self.root))
            tar.extractall(extracted, filter="data")
        for source in self.package.iterdir():
            self.assertEqual((extracted / RECIPE / source.name).read_bytes(), source.read_bytes())

    def test_existing_parts_are_not_overwritten(self):
        self.out.mkdir()
        existing = self.out / f"{RECIPE}.tar.gz.part-00"
        existing.write_bytes(b"keep")
        result = subprocess.run(self.command(), text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already exist", result.stderr)
        self.assertEqual(existing.read_bytes(), b"keep")
        self.assertFalse((self.out / CHECKSUM).exists())

    def test_invalid_chunk_size_or_recipe_is_rejected(self):
        for overrides in (
            {"--chunk-bytes": "0"},
            {"--recipe": "../other"},
            {"--chunk-bytes": "abc"},
        ):
            with self.subTest(overrides=overrides):
                result = subprocess.run(self.command(overrides), text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.out.exists())
