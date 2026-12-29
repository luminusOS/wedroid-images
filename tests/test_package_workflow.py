import re
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import yaml
except ModuleNotFoundError:
    yaml = None

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/package-qcow2.yml"
SHA_PIN = re.compile(r"^[^@]+@[0-9a-f]{40}(\s+#.*)?$")


@unittest.skipIf(yaml is None, "PyYAML required to inspect workflow")
class PackageWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = yaml.safe_load(WORKFLOW.read_text())

    def test_manual_trigger_defaults(self):
        # PyYAML implements YAML 1.1, where unquoted `on` is a boolean key.
        triggers = self.doc.get("on", self.doc.get(True))
        self.assertEqual(set(triggers), {"workflow_dispatch"})
        inputs = triggers["workflow_dispatch"]["inputs"]
        self.assertEqual(
            set(inputs["recipe"]["options"]),
            {"googlebook-x86_64-q35", "aluminiumos-x86_64-q35"},
        )
        self.assertEqual(inputs["storage"]["default"], "nvme")
        self.assertEqual(inputs["runner"]["default"], "ubuntu-24.04")
        self.assertIs(inputs["publish_release"]["default"], False)
        self.assertIs(inputs["redistribute_confirmed"]["default"], False)
        for name in ("disk_url", "boot_url", "disk_sha256", "boot_sha256"):
            self.assertTrue(inputs[name]["required"])

    def test_publication_requires_confirmation_and_write_is_limited_to_release(self):
        self.assertEqual(self.doc["permissions"], {"contents": "read"})
        jobs = self.doc["jobs"]
        build = jobs["build"]
        release = jobs["release"]
        self.assertNotIn("permissions", build)
        self.assertEqual(set(jobs), {"build", "release"})
        self.assertEqual(release["permissions"], {"contents": "write"})
        self.assertEqual(release["needs"], "build")
        self.assertIn("inputs.publish_release", release["if"])
        self.assertIn("inputs.redistribute_confirmed", release["if"])

    def test_actions_are_pinned_and_inputs_are_not_expanded_in_shell(self):
        for name, job in self.doc["jobs"].items():
            for step in job["steps"]:
                if "uses" in step:
                    self.assertRegex(step["uses"], SHA_PIN, f"{name}: {step['uses']}")
                if "run" in step:
                    self.assertNotIn("${{", step["run"])
                    self.assertNotIn("inputs.", step["run"])

    def test_each_shell_script_is_valid_bash(self):
        for name, job in self.doc["jobs"].items():
            for index, step in enumerate(job["steps"]):
                if "run" not in step:
                    continue
                with tempfile.NamedTemporaryFile(suffix=".sh") as script:
                    script.write(step["run"].encode())
                    script.flush()
                    result = subprocess.run(
                        ["bash", "-n", script.name], capture_output=True, text=True
                    )
                    self.assertEqual(result.returncode, 0, f"{name}: {index}: {result.stderr}")

    def test_workflow_verifies_hashes_before_building_and_releases_all_parts(self):
        build = self.doc["jobs"]["build"]["steps"]
        build_text = "\n".join(step.get("run", "") for step in build)
        self.assertIn("sha256sum --check", build_text)
        self.assertIn("scripts/build_googlebook_qcow.py", build_text)
        self.assertIn("scripts/build_aluminium_qcow.py", build_text)
        self.assertIn("scripts/archive_qcow_release.py", build_text)
        self.assertLess(
            build_text.index("sha256sum --check"), build_text.index("build_googlebook_qcow")
        )
        release = self.doc["jobs"]["release"]["steps"]
        release_text = "\n".join(step.get("run", "") for step in release)
        self.assertIn("sha256sum --check", release_text)
        self.assertIn("gh release upload", release_text)
        self.assertIn("gh release create", release_text)
        self.assertIn("gh release delete-asset", release_text)
        self.assertIn('"$RECIPE.tar.gz.SHA256SUMS"', release_text)
        publish = release[-1]
        self.assertIn("GH_TOKEN", publish["env"])
        self.assertIn("RELEASE_TAG", publish["env"])
        upload = next(step for step in build if step.get("with", {}).get("path") == "dist/release")
        self.assertEqual(upload["with"]["compression-level"], 0)
        download = next(step for step in release if "with" in step)
        self.assertEqual(upload["with"]["name"], download["with"]["name"])
