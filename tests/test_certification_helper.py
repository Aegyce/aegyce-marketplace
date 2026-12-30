#!/usr/bin/env python3.12
"""Unit tests for certification_helper.py (PR extraction, archive match, comment rendering, apply-signed-entry)."""

import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import certification_helper as ch
import validate_catalog as vc

SAMPLE_SHA = "a" * 64
SAMPLE_SIGNED_SHA = "b" * 64
SAMPLE_SOURCE_ID = "c" * 64
SAMPLE_HEAD_SHA = "1" * 40
SAMPLE_RUN_URL = "https://github.com/Aegyce/aegyce-marketplace/actions/runs/123456789"


def proposed_aesy_update(catalog: dict) -> dict:
    proposed = copy.deepcopy(catalog)
    entry = next(a for a in proposed["agents"] if a["package_slug"] == "aesy")
    entry.update(version="1.1", release_tag="v1.1", asset_name="aesy-1.1.agt", sha256=SAMPLE_SHA)
    return proposed


def make_new_entry(**overrides) -> dict:
    entry = {
        **ch.repository_identity("https://github.com/acme/agent-lint"),
        "package_slug": "acme-lint",
        "display_name": "Acme Lint",
        "kind": "domain",
        "version": "1.0",
        "format_version": "agt/1",
        "publisher_namespace": "acme",
        "python_version": "3.12",
        "distribution": "github-release",
        "repository": "https://github.com/acme/agent-lint",
        "release_tag": "v1.0",
        "asset_name": "acme-lint-1.0.agt",
        "sha256": SAMPLE_SHA,
        "license": "CC-BY-NC-4.0",
        "summary": {
            "en": "Static lint and style verification agent for workspace code.",
            "zh-CN": "面向工作区代码的静态规范与格式检查智能体。",
        },
    }
    if reponame := overrides.get("source_repository", overrides.get("repository")):
        if ch._is_valid_github_repo_url(reponame):
            entry.update(ch.repository_identity(reponame))
    entry.update(overrides)
    return entry


def make_inspect_payload(**overrides) -> dict:
    payload = {
        "agent_id": "acme-lint",
        "name": "Acme Lint",
        "kind": "domain",
        "agent_version": "1.0",
        "summary": "Static lint agent",
        "source_namespace": "acme",
        "source_name": "acme-lint",
        "python_minor": "3.12",
        "python_dependencies": [],
        "skills": ["lint-check"],
        "tools": ["ast-scan"],
        "mcp_servers": [],
        "hooks": ["pre-check (before_task)"],
        "knowledge": [],
        "permissions": ["workspace.read"],
        "memory_schema": None,
        "descriptor_sha256": "d" * 64,
        "tree_sha256": "e" * 64,
        "entry_count": 12,
        "signature_status": "unsigned",
    }
    payload.update(overrides)
    return payload


def write_synthetic_agt(path: Path, source_id: str = SAMPLE_SOURCE_ID, *, include_manifest: bool = True) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        if include_manifest:
            zf.writestr("META-INF/manifest.json", json.dumps({"source": {"namespace": "acme"}, "agent_source_id": source_id}))
        zf.writestr("agent.toml", 'agent_id = "acme-lint"\n')
    return path


def copy_repo(dest: Path) -> Path:
    for item in ("catalog.json", "LICENSE", "COMMERCIAL-LICENSE.md", "README.md", "README.zh-CN.md", "trust", "docs"):
        src = ROOT / item
        if src.is_dir():
            shutil.copytree(src, dest / item)
        elif src.is_file():
            shutil.copy2(src, dest / item)
    return dest


class ExtractPrCandidateTests(unittest.TestCase):
    def setUp(self):
        self.base_catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))

    def test_extracts_valid_new_agent_candidate(self):
        pr_catalog = copy.deepcopy(self.base_catalog)
        pr_catalog["agents"].append(make_new_entry())
        cand = ch.extract_pr_candidate(self.base_catalog, pr_catalog, ["catalog.json"])
        self.assertEqual(cand["change_type"], "added")
        self.assertEqual(cand["package_slug"], "acme-lint")
        self.assertEqual(cand["publisher_namespace"], "acme")
        self.assertEqual(cand["asset_url"], "https://github.com/acme/agent-lint/releases/download/v1.0/acme-lint-1.0.agt")
        self.assertEqual(cand["expected_sha256"], SAMPLE_SHA)
        self.assertEqual(cand["suggested_release_tag"], "cert-acme-lint-v1.0")

    def test_extracts_valid_updated_agent_candidate(self):
        pr_catalog = proposed_aesy_update(self.base_catalog)
        cand = ch.extract_pr_candidate(self.base_catalog, pr_catalog, ["catalog.json"])
        self.assertEqual(cand["change_type"], "updated")
        self.assertEqual(cand["package_slug"], "aesy")
        self.assertEqual(cand["previous_version"], "1.0")
        self.assertEqual(cand["previous_publisher_namespace"], "aegyce")
        self.assertEqual(cand["suggested_release_tag"], "cert-aesy-v1.1")

    def test_rejects_multi_file_or_wrong_changed_files(self):
        pr_catalog = copy.deepcopy(self.base_catalog)
        pr_catalog["agents"].append(make_new_entry())
        for bad_files in (
            [],
            ["README.md"],
            ["catalog.json", "README.md"],
            [".github/workflows/certify-and-sign.yml", "catalog.json"],
            ["catalog.json", "trust/policy.json"],
        ):
            with self.subTest(files=bad_files):
                with self.assertRaisesRegex(ValueError, "only \\['catalog\\.json'\\]"):
                    ch.extract_pr_candidate(self.base_catalog, pr_catalog, bad_files)

    def test_rejects_modifying_metadata_or_deleting_agents(self):
        for field in ("schema_version", "marketplace", "trust"):
            pr_catalog = copy.deepcopy(self.base_catalog)
            pr_catalog["agents"].append(make_new_entry())
            if field == "schema_version":
                pr_catalog[field] = "aegyce-marketplace/2"
            else:
                pr_catalog[field]["tampered"] = True
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError, field):
                    ch.extract_pr_candidate(self.base_catalog, pr_catalog, ["catalog.json"])

        pr_deleted = copy.deepcopy(self.base_catalog)
        pr_deleted["agents"].pop()
        pr_deleted["agents"].append(make_new_entry())
        with self.assertRaisesRegex(ValueError, "delete existing agents"):
            ch.extract_pr_candidate(self.base_catalog, pr_deleted, ["catalog.json"])

    def test_rejects_zero_or_multiple_changed_entries(self):
        with self.assertRaisesRegex(ValueError, "No agent entry"):
            ch.extract_pr_candidate(self.base_catalog, copy.deepcopy(self.base_catalog), ["catalog.json"])

        pr_two = copy.deepcopy(self.base_catalog)
        pr_two["agents"].append(make_new_entry(package_slug="one-agent", repository="https://github.com/acme/one-agent", asset_name="one-agent-1.0.agt"))
        pr_two["agents"].append(make_new_entry(package_slug="two-agent", repository="https://github.com/acme/two-agent", asset_name="two-agent-1.0.agt"))
        with self.assertRaisesRegex(ValueError, "exactly 1 agent entry"):
            ch.extract_pr_candidate(self.base_catalog, pr_two, ["catalog.json"])

    def test_rejects_already_cosigned_marketplace_entry(self):
        pr_catalog = copy.deepcopy(self.base_catalog)
        pr_catalog["agents"].append(
            make_new_entry(
                repository=ch.MARKETPLACE_REPO_URL,
                release_tag="cert-acme-lint-v1.0",
            )
        )
        with self.assertRaisesRegex(ValueError, "already co-signed"):
            ch.extract_pr_candidate(self.base_catalog, pr_catalog, ["catalog.json"])

        pr_catalog_v = copy.deepcopy(self.base_catalog)
        pr_catalog_v["agents"].append(make_new_entry(repository=ch.MARKETPLACE_REPO_URL, release_tag="v1.0"))
        with self.assertRaisesRegex(ValueError, "agent source repository"):
            ch.extract_pr_candidate(self.base_catalog, pr_catalog_v, ["catalog.json"])

    def test_rejects_invalid_candidate_fields(self):
        bad_cases = [
            ("reserved-system-ns", {"publisher_namespace": "system"}, "publisher_namespace"),
            ("three-part-ver", {"version": "1.0.0"}, "two-part"),
            ("bad-format", {"format_version": "agt/2"}, "format_version"),
            ("bad-python", {"python_version": "3"}, "python_version"),
            ("os-builtin", {"distribution": "os-builtin"}, "github-release"),
            ("bad-repo", {"repository": "https://evil.example/acme/agent"}, "GitHub HTTPS"),
            ("bad-tag", {"release_tag": "v2.0"}, "release_tag"),
            ("bad-asset", {"asset_name": "other-1.0.agt"}, "asset_name"),
            ("bad-sha", {"sha256": "deadbeef"}, "sha256"),
            ("bad-license", {"license": "MIT"}, "CC-BY-NC-4.0"),
            ("missing-zh", {"summary": {"en": "Only English"}}, "summary"),
            ("xss-summary", {"summary": {"en": "<script>alert(1)</script>", "zh-CN": "ok"}}, "script"),
            ("bad-source-repo-host", {"source_repository": "https://evil.example/acme/agent"}, "source_repository"),
            ("bad-source-repo-creds", {"source_repository": "https://user:pass@github.com/acme/agent"}, "source_repository"),
            ("bad-source-repo-dotdot", {"source_repository": "https://github.com/acme/.."}, "source_repository"),
            ("bad-source-repo-type", {"source_repository": 42}, "source_repository"),
            ("bad-source-repo-empty", {"source_repository": ""}, "source_repository"),
            ("extra-key", {"extra_injected": "nope"}, "unexpected fields"),
        ]
        for label, patch, rx in bad_cases:
            with self.subTest(case=label):
                pr_catalog = copy.deepcopy(self.base_catalog)
                pr_catalog["agents"].append(make_new_entry(**patch))
                with self.assertRaisesRegex(ValueError, rx):
                    ch.extract_pr_candidate(self.base_catalog, pr_catalog, ["catalog.json"])

    def test_extracts_optional_valid_source_repository(self):
        pr_catalog = copy.deepcopy(self.base_catalog)
        pr_catalog["agents"].append(
            make_new_entry(
                repository="https://github.com/acme/agent-lint-releases",
                source_repository="https://github.com/acme/agent-lint",
            )
        )
        cand = ch.extract_pr_candidate(self.base_catalog, pr_catalog, ["catalog.json"])
        self.assertEqual(cand["source_repository"], "https://github.com/acme/agent-lint")
        self.assertEqual(
            cand["asset_url"],
            "https://github.com/acme/agent-lint-releases/releases/download/v1.0/acme-lint-1.0.agt",
        )

    def test_cli_extract_supports_inline_json_and_at_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            pr_catalog = copy.deepcopy(self.base_catalog)
            pr_catalog["agents"].append(make_new_entry())
            pr_path = tdir / "pr-catalog.json"
            pr_path.write_text(json.dumps(pr_catalog), encoding="utf-8")
            files_path = tdir / "files.json"
            files_path.write_text(json.dumps(["catalog.json"]), encoding="utf-8")

            for arg in ('["catalog.json"]', f"@{files_path}"):
                res = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "scripts/certification_helper.py"),
                        "extract-pr-candidate",
                        "--base-catalog",
                        str(ROOT / "catalog.json"),
                        "--pr-catalog",
                        str(pr_path),
                        "--changed-files",
                        arg,
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                parsed = json.loads(res.stdout)
                self.assertEqual(parsed["package_slug"], "acme-lint")


class VerifyArchiveMatchTests(unittest.TestCase):
    def test_matches_valid_archive_and_writes_github_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            agt_path = write_synthetic_agt(tdir / "acme-lint-1.0.agt")
            inspect_path = tdir / "inspect.json"
            inspect_path.write_text(json.dumps(make_inspect_payload()), encoding="utf-8")
            cand_path = tdir / "candidate.json"
            cand_path.write_text(json.dumps(make_new_entry()), encoding="utf-8")
            gh_out = tdir / "github_output.txt"

            res = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/certification_helper.py"),
                    "verify-archive-match",
                    "--archive",
                    str(agt_path),
                    "--inspect",
                    str(inspect_path),
                    "--candidate",
                    str(cand_path),
                    "--github-output",
                    str(gh_out),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            meta = json.loads(res.stdout)
            self.assertEqual(meta["agent_source_id"], SAMPLE_SOURCE_ID)
            self.assertEqual(meta["asset_name"], "acme-lint-1.0.agt")

            out_text = gh_out.read_text(encoding="utf-8")
            self.assertIn("agent_id=acme-lint\n", out_text)
            self.assertIn("source_namespace=acme\n", out_text)
            self.assertIn(f"agent_source_id={SAMPLE_SOURCE_ID}\n", out_text)

    def test_rejects_mismatches_against_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            agt_path = write_synthetic_agt(Path(tmp) / "acme-lint-1.0.agt")
            candidate = make_new_entry(agent_source_id=SAMPLE_SOURCE_ID)
            for field, patch in (
                ("agent_id", {"agent_id": "other-agent"}),
                ("kind", {"kind": "general"}),
                ("agent_version", {"agent_version": "2.0"}),
                ("source_namespace", {"source_namespace": "other-ns"}),
                ("python_minor", {"python_minor": "3.13"}),
            ):
                with self.subTest(mismatch=field):
                    with self.assertRaisesRegex(ValueError, field):
                        ch.verify_archive_match(agt_path, make_inspect_payload(**patch), candidate=candidate)

            agt_diff_src = write_synthetic_agt(Path(tmp) / "diff-src.agt", source_id="f" * 64)
            with self.assertRaisesRegex(ValueError, "agent_source_id"):
                ch.verify_archive_match(agt_diff_src, make_inspect_payload(), candidate=candidate)

    def test_rejects_missing_manifest_or_reserved_namespace(self):
        with tempfile.TemporaryDirectory() as tmp:
            no_manifest = write_synthetic_agt(Path(tmp) / "broken.agt", include_manifest=False)
            with self.assertRaisesRegex(ValueError, "META-INF/manifest.json"):
                ch.verify_archive_match(no_manifest, make_inspect_payload())

            ok_agt = write_synthetic_agt(Path(tmp) / "sys.agt")
            with self.assertRaisesRegex(ValueError, "system"):
                ch.verify_archive_match(ok_agt, make_inspect_payload(source_namespace="system"))


class RenderPrescreenCommentTests(unittest.TestCase):
    def test_renders_success_comment_for_new_and_existing_namespace(self):
        base_catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        pr_catalog = copy.deepcopy(base_catalog)
        pr_catalog["agents"].append(make_new_entry(display_name="Acme | `Lint`"))
        candidate = ch.extract_pr_candidate(base_catalog, pr_catalog, ["catalog.json"])
        policy = {"certified": ["aegyce"], "revoked_keys": []}

        md_new = ch.render_prescreen_comment(
            pr_head_sha=SAMPLE_HEAD_SHA,
            run_url=SAMPLE_RUN_URL,
            candidate=candidate,
            inspect_data=make_inspect_payload(),
            archive_meta={"agent_source_id": SAMPLE_SOURCE_ID},
            trust_policy=policy,
        )
        self.assertTrue(md_new.startswith(ch.PRESCREEN_MARKER))
        self.assertIn(SAMPLE_HEAD_SHA, md_new)
        self.assertIn("**NEW**", md_new)
        self.assertIn("trust/policy.json", md_new)
        self.assertIn(candidate["asset_url"], md_new)
        self.assertIn(SAMPLE_SHA, md_new)
        self.assertIn("`workspace.read`", md_new)
        self.assertIn(SAMPLE_RUN_URL, md_new)
        self.assertIn("Approve and deploy", md_new)
        self.assertIn("Acme \\| 'Lint'", md_new)

        policy_existing = {"certified": ["aegyce", "acme"], "revoked_keys": []}
        md_existing = ch.render_prescreen_comment(
            pr_head_sha=SAMPLE_HEAD_SHA,
            run_url=SAMPLE_RUN_URL,
            candidate=candidate,
            inspect_data=make_inspect_payload(permissions=[]),
            archive_meta={"agent_source_id": SAMPLE_SOURCE_ID},
            trust_policy=policy_existing,
        )
        self.assertIn("already in `trust/policy.json`", md_existing)
        self.assertIn("_(none)_", md_existing)

    def test_renders_failure_comment_cleanly(self):
        md_err = ch.render_prescreen_comment(
            pr_head_sha=SAMPLE_HEAD_SHA,
            run_url=SAMPLE_RUN_URL,
            error="Certification PR must modify only ['catalog.json']",
        )
        self.assertTrue(md_err.startswith(ch.PRESCREEN_MARKER))
        self.assertIn("Pre-Screen Failed", md_err)
        self.assertIn(SAMPLE_HEAD_SHA, md_err)
        self.assertIn(SAMPLE_RUN_URL, md_err)
        self.assertIn("only ['catalog.json']", md_err)


class ApplySignedEntryEndToEndTests(unittest.TestCase):
    def test_rejected_signed_entry_leaves_catalog_and_trust_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            catalog, policy = repo / "catalog.json", repo / "trust/policy.json"
            before = catalog.read_bytes(), policy.read_bytes()
            base = json.loads(before[0])
            submitted = copy.deepcopy(base)
            submitted["agents"].append(make_new_entry())
            candidate = ch.extract_pr_candidate(base, submitted, ["catalog.json"])
            with self.assertRaisesRegex(ValueError, "large_package_reason"):
                ch.apply_signed_entry(
                    catalog, policy, candidate, repository=ch.MARKETPLACE_REPO_URL,
                    release_tag=candidate["suggested_release_tag"], asset_name="acme-lint-1.0.agt",
                    signed_sha256=SAMPLE_SIGNED_SHA, agent_source_id=SAMPLE_SOURCE_ID,
                    signed_size_bytes=ch.LARGE_ARCHIVE_WARN_BYTES + 1,
                )
            self.assertEqual((catalog.read_bytes(), policy.read_bytes()), before)

    def test_independent_repositories_can_release_the_same_slug(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_repo(Path(tmp))
            path = root / "catalog.json"
            catalog = vc.validate_catalog(root)
            original = next(a for a in catalog["agents"] if a["package_slug"] == "aesy")
            entry = make_new_entry(package_slug="aesy", asset_name="aesy-1.0.agt", display_name="Aesy")
            proposed = {**catalog, "agents": [*catalog["agents"], entry]}
            candidate = ch.extract_pr_candidate(catalog, proposed, ["catalog.json"])
            uid = candidate["agent_uid"]
            self.assertNotEqual(uid, original["agent_uid"])
            self.assertIn(uid, candidate["suggested_release_tag"])
            result = ch.apply_signed_entry(
                path, root / "trust/policy.json", candidate,
                repository=ch.MARKETPLACE_REPO_URL,
                release_tag=candidate["suggested_release_tag"], asset_name=entry["asset_name"],
                signed_sha256=SAMPLE_SIGNED_SHA, agent_source_id=SAMPLE_SOURCE_ID,
            )
            self.assertEqual(result["action"], "added")
            rows = {a["agent_uid"]: a for a in vc.validate_catalog(root)["agents"]}
            self.assertEqual(rows[original["agent_uid"]], original)
            self.assertEqual(rows[uid]["source_repository"], entry["repository"])

    def test_apply_new_agent_and_new_namespace_passes_strict_validator(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            base_catalog = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            pr_catalog = copy.deepcopy(base_catalog)
            pr_catalog["agents"].append(make_new_entry())
            candidate = ch.extract_pr_candidate(base_catalog, pr_catalog, ["catalog.json"])

            result = ch.apply_signed_entry(
                repo / "catalog.json",
                repo / "trust/policy.json",
                candidate,
                repository=ch.MARKETPLACE_REPO_URL,
                release_tag="cert-acme-lint-v1.0",
                asset_name="acme-lint-1.0.agt",
                signed_sha256=SAMPLE_SIGNED_SHA,
                agent_source_id=SAMPLE_SOURCE_ID,
            )
            self.assertEqual(result["action"], "added")
            self.assertTrue(result["policy_updated"])

            # Strict catalog validation MUST pass after apply-signed-entry!
            validated = vc.validate_catalog(repo)
            ids = [a["package_slug"] for a in validated["agents"]]
            self.assertIn("acme-lint", ids)
            added = [a for a in validated["agents"] if a["package_slug"] == "acme-lint"][0]
            self.assertEqual(added["repository"], ch.MARKETPLACE_REPO_URL)
            self.assertEqual(added["source_repository"], "https://github.com/acme/agent-lint")
            self.assertEqual(result["source_repository"], "https://github.com/acme/agent-lint")
            self.assertEqual(added["release_tag"], "cert-acme-lint-v1.0")
            self.assertEqual(added["sha256"], SAMPLE_SIGNED_SHA)
            self.assertEqual(added["agent_source_id"], SAMPLE_SOURCE_ID)
            self.assertEqual(added["summary"]["zh-CN"], "面向工作区代码的静态规范与格式检查智能体。")

            policy = json.loads((repo / "trust/policy.json").read_text(encoding="utf-8"))
            self.assertIn("acme", policy["certified"])

            # A subsequent v1.1 PR updating the co-signed agent while keeping source_repository also succeeds.
            pr_v11 = copy.deepcopy(validated)
            for agent in pr_v11["agents"]:
                if agent["package_slug"] == "acme-lint":
                    agent["version"] = "1.1"
                    agent["repository"] = "https://github.com/acme/agent-lint"
                    agent["release_tag"] = "v1.1"
                    agent["asset_name"] = "acme-lint-1.1.agt"
                    agent["sha256"] = SAMPLE_SHA
            cand_v11 = ch.extract_pr_candidate(validated, pr_v11, ["catalog.json"])
            self.assertEqual(cand_v11["change_type"], "updated")
            self.assertEqual(cand_v11["source_repository"], "https://github.com/acme/agent-lint")

            res_v11 = ch.apply_signed_entry(
                repo / "catalog.json",
                repo / "trust/policy.json",
                cand_v11,
                repository=ch.MARKETPLACE_REPO_URL,
                release_tag="cert-acme-lint-v1.1",
                asset_name="acme-lint-1.1.agt",
                signed_sha256=SAMPLE_SIGNED_SHA,
                agent_source_id=SAMPLE_SOURCE_ID,
            )
            self.assertEqual(res_v11["action"], "updated")
            self.assertFalse(res_v11["policy_updated"])
            validated_v11 = vc.validate_catalog(repo)
            updated = [a for a in validated_v11["agents"] if a["package_slug"] == "acme-lint"][0]
            self.assertEqual(updated["repository"], ch.MARKETPLACE_REPO_URL)
            self.assertEqual(updated["source_repository"], "https://github.com/acme/agent-lint")
            self.assertEqual(updated["release_tag"], "cert-acme-lint-v1.1")

    def test_apply_updated_agent_existing_namespace_preserves_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            policy_before = (repo / "trust/policy.json").read_text(encoding="utf-8")
            base_catalog = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            pr_catalog = proposed_aesy_update(base_catalog)
            candidate = ch.extract_pr_candidate(base_catalog, pr_catalog, ["catalog.json"])

            result = ch.apply_signed_entry(
                repo / "catalog.json",
                repo / "trust/policy.json",
                candidate,
                repository=ch.MARKETPLACE_REPO_URL,
                release_tag="cert-aesy-v1.1",
                asset_name="aesy-1.1.agt",
                signed_sha256=SAMPLE_SIGNED_SHA,
                agent_source_id=SAMPLE_SOURCE_ID,
            )
            self.assertEqual(result["action"], "updated")
            self.assertFalse(result["policy_updated"])
            self.assertEqual((repo / "trust/policy.json").read_text(encoding="utf-8"), policy_before)

            validated = vc.validate_catalog(repo)
            updated = next(a for a in validated["agents"] if a["package_slug"] == "aesy")
            self.assertEqual(updated["version"], "1.1")
            self.assertEqual(updated["repository"], ch.MARKETPLACE_REPO_URL)
            self.assertEqual(updated["source_repository"], "https://github.com/Aegyce/agent-aesy")
            self.assertEqual(updated["release_tag"], "cert-aesy-v1.1")
            self.assertEqual(updated["sha256"], SAMPLE_SIGNED_SHA)

    def test_marketplace_rebuild_tag_matches_the_signed_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            catalog, policy = repo / "catalog.json", repo / "trust/policy.json"
            entry = make_new_entry()
            tag = f"cert-{entry['package_slug']}-v{entry['version']}-{SAMPLE_SIGNED_SHA[:12]}"
            kwargs = dict(repository=ch.MARKETPLACE_REPO_URL, release_tag=tag,
                          asset_name=entry["asset_name"], agent_source_id=SAMPLE_SOURCE_ID)
            with self.assertRaisesRegex(ValueError, "release_tag"):
                ch.apply_signed_entry(catalog, policy, entry, signed_sha256=SAMPLE_SHA, **kwargs)
            ch.apply_signed_entry(catalog, policy, entry, signed_sha256=SAMPLE_SIGNED_SHA, **kwargs)
            data = vc.validate_catalog(repo)
            row = next(a for a in data["agents"] if a["package_slug"] == entry["package_slug"])
            self.assertEqual(row["release_tag"], tag)
            row["sha256"] = SAMPLE_SHA
            catalog.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "release_tag"):
                vc.validate_catalog(repo)

    def test_apply_omits_same_or_missing_source_repository_and_rejects_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = copy_repo(Path(tmp))
            base_catalog = json.loads((repo / "catalog.json").read_text(encoding="utf-8"))
            pr_catalog = copy.deepcopy(base_catalog)
            pr_catalog["agents"].append(make_new_entry())
            candidate = ch.extract_pr_candidate(base_catalog, pr_catalog, ["catalog.json"])

            # When target repository equals source_repository, do not duplicate source_repository.
            result_same = ch.apply_signed_entry(
                repo / "catalog.json",
                repo / "trust/policy.json",
                candidate,
                repository="https://github.com/acme/agent-lint",
                release_tag="v1.0",
                asset_name="acme-lint-1.0.agt",
                signed_sha256=SAMPLE_SIGNED_SHA,
                agent_source_id=SAMPLE_SOURCE_ID,
            )
            self.assertNotIn("source_repository", result_same)
            validated = vc.validate_catalog(repo)
            entry = [a for a in validated["agents"] if a["package_slug"] == "acme-lint"][0]
            self.assertNotIn("source_repository", entry)

            # Mirroring a release retains the original UID even if only the normalized URL is supplied.
            no_src_cand = copy.deepcopy(candidate)
            no_src_cand.pop("source_repository", None)
            result_missing = ch.apply_signed_entry(
                repo / "catalog.json",
                repo / "trust/policy.json",
                no_src_cand,
                repository=ch.MARKETPLACE_REPO_URL,
                release_tag="cert-acme-lint-v1.0",
                asset_name="acme-lint-1.0.agt",
                signed_sha256=SAMPLE_SIGNED_SHA,
                agent_source_id=SAMPLE_SOURCE_ID,
            )
            self.assertEqual(result_missing["agent_uid"], candidate["agent_uid"])
            validated_missing = vc.validate_catalog(repo)
            entry_missing = [a for a in validated_missing["agents"] if a["package_slug"] == "acme-lint"][0]
            self.assertEqual(entry_missing["source_repository"], candidate["normalized_repo_url"])

            # Invalid source_repository in candidate is rejected.
            bad_cand = copy.deepcopy(candidate)
            bad_cand["source_repository"] = "https://evil.example/acme/agent-lint"
            with self.assertRaisesRegex(ValueError, "source_repository"):
                ch.apply_signed_entry(
                    repo / "catalog.json",
                    repo / "trust/policy.json",
                    bad_cand,
                    repository=ch.MARKETPLACE_REPO_URL,
                    release_tag="cert-acme-lint-v1.0",
                    asset_name="acme-lint-1.0.agt",
                    signed_sha256=SAMPLE_SIGNED_SHA,
                    agent_source_id=SAMPLE_SOURCE_ID,
                )

    def test_large_package_candidate_prescreen_comment_and_apply_signed_entry(self):
        base_catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        large_size = ch.LARGE_ARCHIVE_WARN_BYTES + 128 * 1024 * 1024
        reason = "Bundles an offline reference database exceeding 0.5 GiB."

        # Missing large_package_reason when size_bytes > 0.5 GiB is rejected.
        pr_missing = copy.deepcopy(base_catalog)
        pr_missing["agents"].append(make_new_entry(size_bytes=large_size))
        with self.assertRaisesRegex(ValueError, "large_package_reason"):
            ch.extract_pr_candidate(base_catalog, pr_missing, ["catalog.json"])

        # With size_bytes and large_package_reason, extraction, comment, and apply all succeed.
        pr_valid = copy.deepcopy(base_catalog)
        pr_valid["agents"].append(make_new_entry(size_bytes=large_size, large_package_reason=reason))
        cand = ch.extract_pr_candidate(base_catalog, pr_valid, ["catalog.json"])
        self.assertEqual(cand["size_bytes"], large_size)
        self.assertEqual(cand["large_package_reason"], reason)

        comment = ch.render_prescreen_comment(
            pr_head_sha=SAMPLE_HEAD_SHA,
            run_url=SAMPLE_RUN_URL,
            candidate=cand,
            inspect_data=make_inspect_payload(archive_size=large_size, large_package_reason=reason),
            archive_meta={"agent_source_id": SAMPLE_SOURCE_ID, "archive_size": large_size, "large_package_reason": reason},
            trust_policy={"certified": ["aegyce"], "revoked_keys": []},
        )
        self.assertIn("Large Package Risk (>0.5 GiB)", comment)
        self.assertIn(reason, comment)
        self.assertIn(str(large_size), comment)

        with tempfile.TemporaryDirectory() as tmp:
            agt_path = write_synthetic_agt(Path(tmp) / "acme-lint-1.0.agt")
            actual_size = agt_path.stat().st_size
            with self.assertRaisesRegex(ValueError, "size_bytes"):
                ch.verify_archive_match(
                    agt_path,
                    make_inspect_payload(),
                    candidate=make_new_entry(size_bytes=actual_size + 1),
                )
            with mock.patch.object(ch, "LARGE_ARCHIVE_WARN_BYTES", actual_size - 1):
                with self.assertRaisesRegex(ValueError, "large_package_reason"):
                    ch.verify_archive_match(agt_path, make_inspect_payload())
                large_meta = ch.verify_archive_match(
                    agt_path,
                    make_inspect_payload(large_package_reason=reason),
                )
                self.assertTrue(large_meta["large_package_risk"])
                self.assertEqual(large_meta["large_package_reason"], reason)

            repo_dir = Path(tmp) / "repo"
            repo_dir.mkdir()
            repo = copy_repo(repo_dir)
            result = ch.apply_signed_entry(
                repo / "catalog.json",
                repo / "trust/policy.json",
                cand,
                repository=ch.MARKETPLACE_REPO_URL,
                release_tag="cert-acme-lint-v1.0",
                asset_name="acme-lint-1.0.agt",
                signed_sha256=SAMPLE_SIGNED_SHA,
                agent_source_id=SAMPLE_SOURCE_ID,
                signed_size_bytes=large_size + 512,
            )
            self.assertEqual(result["size_bytes"], large_size + 512)
            self.assertEqual(result["large_package_reason"], reason)
            validated = vc.validate_catalog(repo)
            entry = next(a for a in validated["agents"] if a["package_slug"] == "acme-lint")
            self.assertEqual(entry["size_bytes"], large_size + 512)
            self.assertEqual(entry["large_package_reason"], reason)

    def test_validate_manual_inputs(self):
        ok = ch.validate_manual_inputs("https://github.com/acme/repo/releases/download/v1.0/a-1.0.agt", SAMPLE_SHA, "cert-a-v1.0")
        self.assertEqual(ok["release_tag"], "cert-a-v1.0")
        mirror = ch.validate_manual_inputs("https://example.org/a.agt", SAMPLE_SHA,
                                           source_repository="https://github.com/Acme/Repo")
        self.assertEqual(ok["agent_uid"], mirror["agent_uid"])
        self.assertEqual(mirror["source_repository"], "https://github.com/Acme/Repo")
        with self.assertRaisesRegex(ValueError, "source_repository"):
            ch.validate_manual_inputs("https://example.org/a.agt", SAMPLE_SHA)
        for bad_url in (
            "http://github.com/acme/a.agt",
            "https://user:pass@github.com/acme/a.agt",
            "https://github.com/acme/a.agt\n",
        ):
            with self.assertRaises(ValueError):
                ch.validate_manual_inputs(bad_url, SAMPLE_SHA)
        with self.assertRaises(ValueError):
            ch.validate_manual_inputs("https://github.com/acme/a.agt", "not-hex")
        with self.assertRaises(ValueError):
            ch.validate_manual_inputs("https://github.com/acme/a.agt", SAMPLE_SHA, "bad tag/!")


if __name__ == "__main__":
    unittest.main()
