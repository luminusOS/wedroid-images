import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/build_googlebook_qcow.py"


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


class GooglebookPackageTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.disk = self.root / "test disk.img"
        self.boot = self.root / "boot"
        self.out = self.root / "output"
        self.boot.mkdir()
        with self.disk.open("xb") as stream:
            stream.truncate(16 << 20)
        kernel = bytearray(1024)
        kernel[0x202:0x208] = b"HdrS\x0c\x02"
        kernel[0x236] = 1
        (self.boot / "kernel").write_bytes(kernel)
        (self.boot / "initrd").write_bytes(b"test")
        (self.boot / "cmdline").write_bytes(b"console=ttyS0\n")

    def build(self):
        return subprocess.run(
            [
                sys.executable,
                "-B",
                SCRIPT,
                "--disk",
                self.disk,
                "--boot-dir",
                self.boot,
                "--out",
                self.out,
            ],
            text=True,
            capture_output=True,
        )

    def test_recipe_is_local_and_x86_64_only(self):
        images = json.loads((ROOT / "images.json").read_text())["images"]
        item = next(x for x in images if x["id"] == "googlebook-x86_64-q35")
        self.assertEqual(
            (item["architecture"], item["machine"], item["storage"]), ("x86_64", "q35", "nvme")
        )
        self.assertFalse(item["release_enabled"])
        self.assertFalse(item["redistributable"])
        self.assertNotIn("url", item)

    def test_invalid_boot_files_are_rejected_before_conversion(self):
        for name, value in [("kernel", b"not x86"), ("cmdline", b"one\ntwo"), ("initrd", b"")]:
            with self.subTest(name=name):
                path = self.boot / name
                original = path.read_bytes()
                path.write_bytes(value)
                result = self.build()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(name, result.stderr)
                self.assertFalse(self.out.exists())
                path.write_bytes(original)

    def test_existing_output_is_untouched(self):
        self.out.mkdir()
        marker = self.out / "keep"
        marker.write_bytes(b"keep")
        result = self.build()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(marker.read_bytes(), b"keep")

    @unittest.skipUnless(shutil.which("qemu-img") and shutil.which("sfdisk"), "QEMU tools required")
    def test_real_qcow2_is_standalone_and_matches_input(self):
        subprocess.run(
            ["sfdisk", self.disk],
            input="label: gpt\nsize=4MiB, name=super\nname=userdata\n",
            text=True,
            capture_output=True,
            check=True,
        )
        before = digest(self.disk)
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((self.out / "manifest.json").read_text())
        self.assertEqual(
            manifest, {"version": 1, "arch": "x86_64", "machine": "q35", "storage": "nvme"}
        )
        image = self.out / "super_disk.qcow2"
        info = json.loads(subprocess.check_output(["qemu-img", "info", "--output=json", image]))
        self.assertEqual(info["format"], "qcow2")
        self.assertNotIn("backing-filename", info)
        self.assertEqual(digest(self.disk), before)
        for name in ["kernel", "cmdline", "initrd"]:
            self.assertEqual((self.boot / name).read_bytes(), (self.out / name).read_bytes())
        sums = (self.out / "SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(sums), 5)
        for line in sums:
            expected, name = line.split("  ")
            self.assertEqual(digest(self.out / name), expected)
