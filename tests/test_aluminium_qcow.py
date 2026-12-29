import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/build_aluminium_qcow.py"


class AluminiumQcowTest(unittest.TestCase):
    def test_catalog_requires_a_native_package(self):
        images = json.loads((ROOT / "images.json").read_text())["images"]
        self.assertNotIn("android_desktop_avd", {entry["kind"] for entry in images})
        entry = next(image for image in images if image["id"] == "aluminiumos-x86_64-q35")
        self.assertEqual(entry["architecture"], "x86_64")
        self.assertEqual(entry["machine"], "q35")
        self.assertFalse(entry["release_enabled"])
        self.assertFalse(entry["redistributable"])
        self.assertTrue(any(image["kind"] == "bliss_iso" for image in images))

    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.exporter = self.root / "export_qcow2.py"
        self.exporter.write_text("open('unexpected', 'w').close()\n")
        self.disk = self.root / "disk.img"
        self.disk.write_bytes(b"disk")
        self.boot = self.root / "boot.zip"
        self.boot.write_bytes(b"boot")
        self.out = self.root / "package"

    def run_builder(self, *args):
        return subprocess.run(
            [
                sys.executable,
                "-B",
                SCRIPT,
                "--disk",
                self.disk,
                "--out",
                self.out,
                "--exporter",
                self.exporter,
                *args,
            ],
            cwd=self.root,
            text=True,
            capture_output=True,
        )

    def test_rejects_disk_only_export(self):
        result = self.run_builder("--storage", "virtio")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--boot", result.stderr)
        self.assertFalse(self.out.exists())

    def test_rejects_an_unrecognized_exporter_before_execution(self):
        result = self.run_builder("--boot", self.boot, "--storage", "nvme")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SHA-256", result.stderr)
        self.assertFalse((self.root / "unexpected").exists())
        self.assertFalse(self.out.exists())

    def test_existing_destination_is_preserved(self):
        self.out.mkdir()
        (self.out / "kernel").write_bytes(b"existing")
        result = self.run_builder("--boot", self.boot, "--storage", "nvme")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already exists", result.stderr)
        self.assertEqual((self.out / "kernel").read_bytes(), b"existing")
