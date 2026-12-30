#!/usr/bin/env python3.12
"""Unit tests for the Aegyce Marketplace .agt catalog validator."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_catalog as vc
from certification_helper import repository_identity


def copy_repo(dest: Path) -> Path:
    for item in ("catalog.json", "LICENSE", "COMMERCIAL-LICENSE.md", "README.md", "README.zh-CN.md", "trust", "docs"):
        src = ROOT / item
        if src.is_dir():
            shutil.copytree(src, dest / item)
        elif src.is_file():
            shutil.copy2(src, dest / item)
    return dest


def by_slug(catalog: dict, package_slug: str) -> dict:
    return next(entry for entry in catalog["agents"] if entry["package_slug"] == package_slug)


class CatalogValidationTests(unittest.TestCase):
    def test_repository_catalog_is_valid(self):
        catalog = vc.validate_catalog(ROOT)
        for slug in ("aesy", "aeco", "app-compat", "codecraft", "doccraft", "sysops"):
            uid = repository_identity(f"https://github.com/Aegyce/agent-{slug}")["agent_uid"]
            agent = next(a for a in catalog["agents"] if a["agent_uid"] == uid)
            self.assertEqual(agent["package_slug"], slug)
            self.assertEqual(agent["publisher_namespace"], "aegyce", slug)
            self.assertEqual(agent["version"], "1.0")
            self.assertEqual(agent["distribution"], "github-release")
            self.assertEqual(agent["asset_name"], f"{slug}-1.0.agt")
            canonical = json.dumps(
                {
                    "namespace": agent["publisher_namespace"],
                    "name": agent["package_slug"],
                    "architecture": "aegyce-agent-v1",
                },
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
            self.assertEqual(
                agent["agent_source_id"],
                hashlib.sha256(canonical).hexdigest(),
                agent["package_slug"],
            )
        policy = json.loads((ROOT / "trust/policy.json").read_text(encoding="utf-8"))
        self.assertIn("aegyce", policy["certified"])

    def test_release_binds_digest_and_both_identity_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app-compat-1.0.agt"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("META-INF/manifest.json", json.dumps({
                    "source": {"namespace": "aegyce"}, "agent_source_id": "a" * 64,
                }))
                archive.writestr("agent.toml", 'agent_id = "app-compat"')
            entry = dict(package_slug="app-compat", publisher_namespace="aegyce", agent_source_id="a" * 64,
                         sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            vc.validate_release(entry, path)
            for field, value, error in (("package_slug", "aesy", "package_slug"),
                                        ("publisher_namespace", "aesy", "publisher_namespace"),
                                        ("agent_source_id", "b" * 64, "agent_source_id"),
                                        ("agent_source_id", None, "agent_source_id"),
                                        ("sha256", "c" * 64, "SHA-256")):
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, error):
                    vc.validate_release({**entry, field: value}, path)

    def test_validator_script_pins_python_minor(self):
        for rel in ("scripts/validate_catalog.py", "scripts/certification_helper.py"):
            first_line = (ROOT / rel).read_bytes().split(b"\n", 1)[0]
            self.assertTrue(first_line.startswith(b"#!"), rel)
            self.assertEqual(vc.shebang_interpreter(first_line), "python3.12", rel)

    def test_rejects_download_override_of_verified_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            catalog = repo / "catalog.json"
            data = json.loads(catalog.read_text())
            by_slug(data, "aesy")["download_url"] = "different.agt"
            catalog.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "download_url"):
                vc.validate_catalog(repo)

    def test_rejects_three_part_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            by_slug(data, "aesy")["version"] = "1.0.0"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "two-part"):
                vc.validate_catalog(repo)

    def test_rejects_duplicate_repository_uid(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            data["agents"].append(by_slug(data, "aesy"))
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate agent_uid"):
                vc.validate_catalog(repo)

    def test_source_identity_is_bound_to_the_repository_and_not_the_mirror(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_repo(Path(tmp))
            catalog = vc.validate_catalog(root)
            entry = by_slug(catalog, "app-compat")
            self.assertEqual(entry["agent_uid"], "8dc971602a8a81da")
            for key in ("agent_uid", "normalized_repo_url", "repo_sha256", "repo_owner_login"):
                original = entry[key]
                entry[key] = "invalid"
                (root / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                    vc.validate_catalog(root)
                entry[key] = original

    def test_rejects_invalid_sha256_on_release_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            by_slug(data, "aesy")["sha256"] = "not-a-valid-sha256"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "sha256"):
                vc.validate_catalog(repo)

    def test_rejects_uncertified_publisher_namespace(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            by_slug(data, "aesy")["publisher_namespace"] = "unknown-org"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "publisher_namespace"):
                vc.validate_catalog(repo)

    def test_rejects_non_cc_by_nc_license(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            by_slug(data, "aesy")["license"] = "MIT"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "CC-BY-NC-4.0"):
                vc.validate_catalog(repo)

    def test_trust_paths_must_match_public_downloads(self):
        catalog = vc.read_json(ROOT / "catalog.json")
        trust = catalog["trust"]
        with self.assertRaisesRegex(ValueError, "trust paths"):
            vc.validate_trust(ROOT, {**trust, "policy": "other/policy.json"})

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

    def test_accepts_cert_tag_for_marketplace_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            entry = by_slug(data, "aesy")
            entry["source_repository"] = entry["repository"]
            entry["repository"] = vc.MARKETPLACE_REPO_URL
            by_slug(data, "aesy")["release_tag"] = "cert-aesy-v1.0"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            catalog = vc.validate_catalog(repo)
            self.assertEqual(by_slug(catalog, "aesy")["release_tag"], "cert-aesy-v1.0")

            by_slug(data, "aesy")["release_tag"] = "v1.0"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            catalog = vc.validate_catalog(repo)
            self.assertEqual(by_slug(catalog, "aesy")["release_tag"], "v1.0")

    def test_rejects_mismatched_cert_tag_on_marketplace_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            entry = by_slug(data, "aesy")
            entry["source_repository"] = entry["repository"]
            entry["repository"] = vc.MARKETPLACE_REPO_URL
            for bad_tag in ("cert-other-v1.0", "cert-aesy-v2.0", "v2.0"):
                by_slug(data, "aesy")["release_tag"] = bad_tag
                (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
                with self.subTest(tag=bad_tag):
                    with self.assertRaisesRegex(ValueError, "release_tag"):
                        vc.validate_catalog(repo)

    def test_accepts_optional_valid_source_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            # Co-signed github-release agent with third-party source_repository
            by_slug(data, "aesy").update(
                repository=vc.MARKETPLACE_REPO_URL,
                source_repository="https://github.com/acme/agent-aesy",
                **repository_identity("https://github.com/acme/agent-aesy"),
                release_tag="cert-aesy-v1.0",
            )
            # A direct release can also identify its source repository.
            by_slug(data, "aeco")["source_repository"] = "https://github.com/Aegyce/agent-aeco"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")

            catalog = vc.validate_catalog(repo)
            self.assertEqual(by_slug(catalog, "aesy")["source_repository"], "https://github.com/acme/agent-aesy")
            self.assertEqual(by_slug(catalog, "aeco")["source_repository"], "https://github.com/Aegyce/agent-aeco")

    def test_rejects_invalid_source_repository(self):
        invalid_values = [
            "",
            123,
            True,
            ["https://github.com/acme/repo"],
            {"url": "https://github.com/acme/repo"},
            "http://github.com/acme/repo",
            "https://gitlab.com/acme/repo",
            "https://user:pass@github.com/acme/repo",
            "https://token@github.com/acme/repo",
            "https://github.com/acme/..",
            "https://github.com/../repo",
            "https://github.com/acme/.",
            "https://github.com/acme/repo/",
            "https://github.com/acme/repo/releases",
            "https://github.com/acme/repo?tab=readme",
            "https://github.com/acme/repo#top",
            "https://github.com/acme/repo\n",
            "https://github.com/acme",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            base = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            for bad_val in invalid_values:
                data = json.loads(json.dumps(base))
                by_slug(data, "aesy")["source_repository"] = bad_val
                (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
                with self.subTest(source_repository=bad_val):
                    with self.assertRaisesRegex(ValueError, "source_repository"):
                        vc.validate_catalog(repo)

    def test_rejects_cert_tag_for_non_marketplace_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            by_slug(data, "aesy")["repository"] = "https://github.com/Aegyce/agent-aesy"
            by_slug(data, "aesy")["release_tag"] = "cert-aesy-v1.0"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "release_tag must match v1.0"):
                vc.validate_catalog(repo)

    def test_pending_namespace_mode_allows_new_valid_namespace_and_logs_notice(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            by_slug(data, "aesy")["publisher_namespace"] = "acme-labs"
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "not in trust/policy.json"):
                vc.validate_catalog(repo)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                catalog = vc.validate_catalog(repo, allow_pending_namespace=True)
            self.assertEqual(by_slug(catalog, "aesy")["publisher_namespace"], "acme-labs")
            self.assertIn("Pending certification notice", buf.getvalue())
            self.assertIn("acme-labs", buf.getvalue())

    def test_pending_namespace_mode_rejects_system_and_invalid_namespace(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            data = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            for bad_ns in ("system", "Bad_Org", "", "has space"):
                by_slug(data, "aesy")["publisher_namespace"] = bad_ns
                (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
                with self.subTest(namespace=bad_ns):
                    with self.assertRaisesRegex(ValueError, "invalid publisher_namespace"):
                        vc.validate_catalog(repo, allow_pending_namespace=True)

    def test_cli_flags_strict_and_pending(self):
        res_strict = subprocess.run(
            [sys.executable, str(ROOT / "scripts/validate_catalog.py")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_strict.returncode, 0, res_strict.stderr)
        self.assertIn("strict mode", res_strict.stdout)

        res_pending = subprocess.run(
            [sys.executable, str(ROOT / "scripts/validate_catalog.py"), "--allow-pending-namespace"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_pending.returncode, 0, res_pending.stderr)
        self.assertIn("PR pending-namespace mode", res_pending.stdout)

    def test_accepts_optional_size_bytes_and_large_package_reason_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            base = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))

            # Small archive with size_bytes and no reason is valid.
            data = json.loads(json.dumps(base))
            by_slug(data, "aesy")["size_bytes"] = 48 * 1024 * 1024
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            validated = vc.validate_catalog(repo)
            self.assertEqual(by_slug(validated, "aesy")["size_bytes"], 48 * 1024 * 1024)

            # Exactly 0.5 GiB (512 MiB) does not yet require large_package_reason.
            data = json.loads(json.dumps(base))
            by_slug(data, "aesy")["size_bytes"] = vc.LARGE_ARCHIVE_WARN_BYTES
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            vc.validate_catalog(repo)

            # Strictly above 0.5 GiB with a clean large_package_reason is valid.
            data = json.loads(json.dumps(base))
            by_slug(data, "aesy")["size_bytes"] = vc.LARGE_ARCHIVE_WARN_BYTES + 1
            by_slug(data, "aesy")["large_package_reason"] = (
                "Bundles an offline SQLite reference corpus exceeding 0.5 GiB."
            )
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            validated = vc.validate_catalog(repo)
            self.assertEqual(
                by_slug(validated, "aesy")["large_package_reason"],
                "Bundles an offline SQLite reference corpus exceeding 0.5 GiB.",
            )

    def test_rejects_invalid_size_bytes_and_missing_or_dirty_large_package_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            base = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))

            for bad_size in (-1, True, False, 1.5, "1024", None, []):
                data = json.loads(json.dumps(base))
                by_slug(data, "aesy")["size_bytes"] = bad_size
                (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
                with self.subTest(size_bytes=bad_size):
                    with self.assertRaisesRegex(ValueError, "size_bytes"):
                        vc.validate_catalog(repo)

            # > 0.5 GiB without large_package_reason must fail.
            data = json.loads(json.dumps(base))
            by_slug(data, "aesy")["size_bytes"] = vc.LARGE_ARCHIVE_WARN_BYTES + 1
            (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "large_package_reason"):
                vc.validate_catalog(repo)

            # Dirty large_package_reason values must fail.
            for bad_reason in (
                "",
                "   ",
                " leading space",
                "trailing space ",
                "has\x00nul",
                "<script>alert(1)</script>",
                "x" * 1025,
                123,
                None,
            ):
                data = json.loads(json.dumps(base))
                by_slug(data, "aesy")["size_bytes"] = vc.LARGE_ARCHIVE_WARN_BYTES + 10
                by_slug(data, "aesy")["large_package_reason"] = bad_reason
                (repo / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
                with self.subTest(large_package_reason=bad_reason):
                    with self.assertRaisesRegex(ValueError, "large_package_reason"):
                        vc.validate_catalog(repo)

    def test_release_validation_checks_size_bytes_and_unbounded_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "demo-1.0.agt"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("META-INF/manifest.json", json.dumps({
                    "source": {"namespace": "aegyce"}, "agent_source_id": "a" * 64,
                }))
                archive.writestr("agent.toml", 'agent_id = "demo"')
            archive_bytes = path.read_bytes()
            actual_size = path.stat().st_size
            entry = dict(
                package_slug="demo",
                publisher_namespace="aegyce",
                agent_source_id="a" * 64,
                distribution="github-release",
                repository="https://github.com/Aegyce/agent-demo",
                release_tag="v1.0",
                asset_name="demo-1.0.agt",
                sha256=hashlib.sha256(archive_bytes).hexdigest(),
                size_bytes=actual_size,
            )
            vc.validate_release(entry, path)
            with self.assertRaisesRegex(ValueError, "size_bytes mismatch"):
                vc.validate_release({**entry, "size_bytes": actual_size + 1}, path)

            # Archive exceeding the large-package threshold requires large_package_reason.
            with mock.patch.object(vc, "LARGE_ARCHIVE_WARN_BYTES", actual_size - 1):
                with self.assertRaisesRegex(ValueError, "large_package_reason"):
                    vc.validate_release(entry, path)
                vc.validate_release(
                    {**entry, "large_package_reason": "Bundles an offline reference corpus."},
                    path,
                )

            # Observable check_releases curl invocation: enforces HTTPS without --max-filesize cap.
            captured_cmds = []

            def fake_run(cmd, check=False):
                captured_cmds.append(list(cmd))
                out_path = Path(cmd[cmd.index("-o") + 1])
                out_path.write_bytes(archive_bytes)
                return subprocess.CompletedProcess(cmd, 0)

            with mock.patch.object(vc.subprocess, "run", side_effect=fake_run):
                vc.check_releases({"agents": [entry]})
            self.assertEqual(len(captured_cmds), 1)
            curl_cmd = captured_cmds[0]
            self.assertEqual(curl_cmd[0], "curl")
            self.assertNotIn("--max-filesize", curl_cmd)
            self.assertIn("--proto", curl_cmd)
            self.assertIn("=https", curl_cmd)

        wf_src = (ROOT / ".github/workflows/certify-and-sign.yml").read_text(encoding="utf-8")
        self.assertNotIn("--max-filesize", wf_src)
        self.assertIn("--signed-size-bytes", wf_src)

    def test_workflows_pin_full_40_hex_action_shas(self):
        wf_dir = ROOT / ".github/workflows"
        uses_re = re.compile(r"^\s*-?\s*uses:\s*([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)@([^\s#]+)", re.MULTILINE)
        hex40_re = re.compile(r"^[0-9a-f]{40}$")
        found = 0
        for wf_path in sorted(wf_dir.glob("*.yml")):
            text = wf_path.read_text(encoding="utf-8")
            for action, ref in uses_re.findall(text):
                found += 1
                self.assertRegex(
                    ref,
                    hex40_re,
                    f"{wf_path.name}: {action}@{ref} must pin a full 40-char lowercase hex commit SHA",
                )
        self.assertGreaterEqual(found, 4)


if __name__ == "__main__":
    unittest.main()
