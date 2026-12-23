#!/usr/bin/env python3.12
"""Unit tests for the Aegyce Marketplace .agt catalog validator."""

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_catalog as vc


def copy_repo(dest: Path) -> Path:
    for item in ("catalog.json", "LICENSE", "COMMERCIAL-LICENSE.md", "README.md", "README.zh-CN.md", "trust", "docs"):
        src = ROOT / item
        if src.is_dir():
            shutil.copytree(src, dest / item)
        elif src.is_file():
            shutil.copy2(src, dest / item)
    return dest


class CatalogValidationTests(unittest.TestCase):
    def test_repository_catalog_is_valid(self):
        catalog = vc.validate_catalog(ROOT)
        ids = [agent["agent_id"] for agent in catalog["agents"]]
        self.assertEqual(ids, ["aesy", "aeco", "app-compat", "codecraft", "doccraft", "sysops"])
        aesy = catalog["agents"][0]
        self.assertEqual(aesy["distribution"], "github-release")
        self.assertEqual(aesy["version"], "1.0")
        self.assertEqual(aesy["release_tag"], "v1.0")
        self.assertEqual(aesy["asset_name"], "aesy-1.0.agt")

    def test_validator_script_pins_python_minor(self):
        first_line = (ROOT / "scripts/validate_catalog.py").read_bytes().split(b"\n", 1)[0]
        self.assertTrue(first_line.startswith(b"#!"))
        self.assertEqual(vc.shebang_interpreter(first_line), "python3.12")

    def test_rejects_three_part_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            data["agents"][0]["version"] = "1.0.0"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "two-part"):
                vc.validate_catalog(repo)

    def test_rejects_duplicate_agent_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            data["agents"][1]["agent_id"] = data["agents"][0]["agent_id"]
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate agent_id"):
                vc.validate_catalog(repo)

    def test_rejects_invalid_sha256_on_release_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            data["agents"][0]["sha256"] = "not-a-valid-sha256"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "sha256"):
                vc.validate_catalog(repo)

    def test_rejects_uncertified_publisher_namespace(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            data["agents"][0]["publisher_namespace"] = "unknown-org"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "publisher_namespace"):
                vc.validate_catalog(repo)

    def test_rejects_non_cc_by_nc_license(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            data["agents"][0]["license"] = "MIT"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "CC-BY-NC-4.0"):
                vc.validate_catalog(repo)

    def test_rejects_private_key_in_trust_or_docs(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            (repo / "trust/publishers.pem").write_text(
                "-----BEGIN PRIVATE KEY-----\nfake\n-----END PRIVATE KEY-----\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "PEM X.509 certificate|Private key"):
                vc.validate_catalog(repo)

    def test_rejects_bare_python3_shebang(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            bad = repo / "helper.py"
            bad.write_text("#!/usr/bin/env python3\nprint('hi')\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Python minor"):
                vc.validate_catalog(repo)


if __name__ == "__main__":
    unittest.main()
