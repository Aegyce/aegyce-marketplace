#!/usr/bin/env python3.12
"""Helper utilities for Aegyce Marketplace PR pre-screening and official co-signing."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tomllib
from urllib.parse import urlparse
import zipfile

SCHEMA_VERSION = "aegyce-marketplace/1"
MARKETPLACE_REPO_URL = "https://github.com/Aegyce/aegyce-marketplace"
PRESCREEN_MARKER = "<!-- aegyce-certify-prescreen -->"
LARGE_ARCHIVE_WARN_BYTES = 512 * 1024 * 1024

AGENT_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TWO_PART_VERSION_RE = re.compile(r"^\d+\.\d+$")
PYTHON_MINOR_RE = re.compile(r"^3\.\d+$")
HEX_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
GIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
GITHUB_REPO_RE = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SAFE_TAG_RE = re.compile(r"^[A-Za-z0-9._-]+$")
CTRL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
UNSAFE_HTML_RE = re.compile(r"(?:<\s*/?\s*script\b|javascript\s*:)", re.IGNORECASE)

VALID_KINDS = {"general", "collaboration", "domain"}
REQUIRED_CANDIDATE_KEYS = {
    "agent_uid",
    "repo_sha256",
    "normalized_repo_url",
    "package_slug",
    "display_name",
    "kind",
    "version",
    "format_version",
    "publisher_namespace",
    "python_version",
    "distribution",
    "repository",
    "release_tag",
    "asset_name",
    "sha256",
    "license",
    "summary",
}
ALLOWED_CANDIDATE_KEYS = REQUIRED_CANDIDATE_KEYS | {
    "agent_source_id",
    "source_repository",
    "repo_owner_login",
    "size_bytes",
    "large_package_reason",
}


def _is_valid_github_repo_url(value: object) -> bool:
    return (
        isinstance(value, str)
        and bool(GITHUB_REPO_RE.fullmatch(value))
        and all(segment not in (".", "..") for segment in value.split("/"))
    )


def repository_identity(source: str) -> dict[str, str]:
    """The source repository determines the UID even for mirrored releases."""
    if not _is_valid_github_repo_url(source):
        raise ValueError(f"Invalid GitHub source_repository URL: {source!r}")
    normalized = source.lower().removesuffix(".git")
    digest = hashlib.sha256(normalized.encode("ascii")).hexdigest()
    return {
        "agent_uid": digest[:16],
        "repo_sha256": digest,
        "normalized_repo_url": normalized,
        "repo_owner_login": source.split("/")[-2],
    }


def check_identity(entry: dict, source: str) -> dict[str, str]:
    identity = repository_identity(source)
    for key, value in identity.items():
        if key == "repo_owner_login":
            if str(entry.get(key, value)).lower() != value.lower():
                raise ValueError("repo_owner_login does not match source_repository")
        elif entry.get(key) != value:
            raise ValueError(f"{key} does not match source_repository")
    return identity


def _read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


def _check_safe_text(value: object, field: str, *, max_len: int = 1024, single_line: bool = False) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    if len(value) > max_len:
        raise ValueError(f"{field} exceeds maximum length ({max_len})")
    if CTRL_CHAR_RE.search(value) or (single_line and ("\n" in value or "\r" in value)):
        raise ValueError(f"{field} contains forbidden control or newline characters")
    if UNSAFE_HTML_RE.search(value):
        raise ValueError(f"{field} contains forbidden script content")
    return value


def _check_https_url(raw: str, field: str) -> str:
    if not isinstance(raw, str) or not raw:
        raise ValueError(f"{field} must be a non-empty HTTPS URL")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise ValueError(f"{field} must not contain whitespace or control characters")
    parsed = urlparse(raw)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError(f"{field} must be a valid credential-free HTTPS URL")
    return raw


def _escape_md_cell(value: str) -> str:
    cleaned = value.replace("\r", " ").replace("\n", " ").replace("|", "\\|").replace("`", "'")
    return cleaned.strip()


def _escape_code_inline(value: str) -> str:
    cleaned = value.replace("\r", " ").replace("\n", " ").replace("`", "'")
    return f"`{cleaned}`"


def write_github_output(path: Path, values: dict[str, str]) -> None:
    lines: list[str] = []
    for key, raw_val in values.items():
        val = str(raw_val)
        if "\n" in val or "\r" in val:
            raise ValueError(f"GitHub output {key!r} must be single-line")
        lines.append(f"{key}={val}\n")
    with path.open("a", encoding="utf-8") as fh:
        fh.writelines(lines)


def validate_manual_inputs(asset_url: str, expected_sha256: str, release_tag: str = "", source_repository: str = "") -> dict:
    _check_https_url(asset_url, "asset_url")
    if not isinstance(expected_sha256, str) or not HEX_SHA256_RE.fullmatch(expected_sha256):
        raise ValueError("expected_sha256 must be a 64-character lowercase hexadecimal SHA-256 digest")
    if release_tag and (not isinstance(release_tag, str) or not SAFE_TAG_RE.fullmatch(release_tag) or len(release_tag) > 96):
        raise ValueError("release_tag may only contain ASCII letters, digits, '.', '_' and '-' (max 96 chars)")
    source = source_repository or asset_url.partition("/releases/download/")[0]
    return {
        **repository_identity(source),
        "source_repository": source,
        "asset_url": asset_url,
        "expected_sha256": expected_sha256,
        "release_tag": release_tag,
    }


def extract_pr_candidate(base_catalog: dict, pr_catalog: dict, changed_files: list[str]) -> dict:
    if not isinstance(changed_files, list) or not all(isinstance(p, str) for p in changed_files):
        raise ValueError("changed_files must be a JSON list of file paths")
    if changed_files != ["catalog.json"]:
        raise ValueError(f"Certification PR must modify only ['catalog.json'], got {changed_files!r}")

    if not isinstance(base_catalog, dict) or not isinstance(pr_catalog, dict):
        raise ValueError("Catalog documents must be JSON objects")

    if set(pr_catalog.keys()) != set(base_catalog.keys()):
        raise ValueError("PR must not add or remove top-level keys in catalog.json")
    if pr_catalog.get("schema_version") != SCHEMA_VERSION or pr_catalog.get("schema_version") != base_catalog.get("schema_version"):
        raise ValueError("PR must not modify schema_version in catalog.json")
    if pr_catalog.get("marketplace") != base_catalog.get("marketplace"):
        raise ValueError("PR must not modify marketplace metadata in catalog.json")
    if pr_catalog.get("trust") != base_catalog.get("trust"):
        raise ValueError("PR must not modify trust configuration in catalog.json")

    base_agents = base_catalog.get("agents")
    pr_agents = pr_catalog.get("agents")
    if not isinstance(base_agents, list) or not isinstance(pr_agents, list):
        raise ValueError("catalog.json agents must be a JSON array")

    def indexed(entries: list) -> dict[str, dict]:
        result = {}
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("Each agent entry in catalog.json must be a JSON object")
            uid = entry.get("agent_uid")
            if not isinstance(uid, str) or not re.fullmatch(r"[a-f0-9]{16}", uid):
                raise ValueError(f"Invalid agent_uid in catalog.json: {uid!r}")
            if uid in result:
                raise ValueError(f"Duplicate agent_uid in catalog.json: {uid!r}")
            result[uid] = entry
        return result

    base_by_id = indexed(base_agents)
    pr_by_id = indexed(pr_agents)

    deleted = [aid for aid in base_by_id if aid not in pr_by_id]
    if deleted:
        raise ValueError(f"Certification PR must not delete existing agents: {', '.join(deleted)}")

    added = [aid for aid in pr_by_id if aid not in base_by_id]
    updated = [aid for aid in pr_by_id if aid in base_by_id and pr_by_id[aid] != base_by_id[aid]]
    changed = added + updated
    if len(changed) == 0:
        raise ValueError("No agent entry was added or updated in catalog.json")
    if len(changed) > 1:
        raise ValueError(
            f"Certification PR must add or update exactly 1 agent entry, found {len(changed)}: {', '.join(changed)}"
        )

    uid = changed[0]
    change_type = "added" if uid in added else "updated"
    entry = pr_by_id[uid]
    agent_id = entry.get("package_slug")
    if not isinstance(agent_id, str) or not AGENT_ID_RE.fullmatch(agent_id) or len(agent_id) > 64:
        raise ValueError(f"Invalid package_slug in catalog.json: {agent_id!r}")

    unknown_keys = sorted(set(entry.keys()) - ALLOWED_CANDIDATE_KEYS)
    if unknown_keys:
        raise ValueError(f"{agent_id}: unexpected fields in PR catalog entry: {', '.join(unknown_keys)}")
    missing_keys = sorted(REQUIRED_CANDIDATE_KEYS - set(entry.keys()))
    if missing_keys:
        raise ValueError(f"{agent_id}: missing required fields in PR catalog entry: {', '.join(missing_keys)}")

    display_name = _check_safe_text(entry.get("display_name"), f"{agent_id}.display_name", max_len=120, single_line=True)

    kind = entry.get("kind")
    if kind not in VALID_KINDS:
        raise ValueError(f"{agent_id}: invalid kind {kind!r}")

    version = entry.get("version")
    if not isinstance(version, str) or not TWO_PART_VERSION_RE.fullmatch(version):
        raise ValueError(f"{agent_id}: version must use two-part X.Y format, got {version!r}")

    if entry.get("format_version") != "agt/1":
        raise ValueError(f"{agent_id}: format_version must be 'agt/1'")

    namespace = entry.get("publisher_namespace")
    if not isinstance(namespace, str) or not AGENT_ID_RE.fullmatch(namespace) or len(namespace) > 64 or namespace == "system":
        raise ValueError(f"{agent_id}: invalid or reserved publisher_namespace {namespace!r}")

    python_version = entry.get("python_version")
    if not isinstance(python_version, str) or not PYTHON_MINOR_RE.fullmatch(python_version):
        raise ValueError(f"{agent_id}: python_version must specify an explicit 3.X minor, got {python_version!r}")

    distribution = entry.get("distribution")
    if distribution != "github-release":
        raise ValueError(f"{agent_id}: certification PR distribution must be 'github-release', got {distribution!r}")

    repository = entry.get("repository")
    if not _is_valid_github_repo_url(repository):
        raise ValueError(f"{agent_id}: invalid GitHub HTTPS repository URL {repository!r}")

    entry_source_repo = entry.get("source_repository")
    if entry_source_repo is not None and not _is_valid_github_repo_url(entry_source_repo):
        raise ValueError(f"{agent_id}: invalid GitHub HTTPS source_repository URL {entry_source_repo!r}")

    release_tag = entry.get("release_tag")
    if repository == MARKETPLACE_REPO_URL:
        if isinstance(release_tag, str) and release_tag.startswith("cert-"):
            raise ValueError(
                f"{agent_id}: entry is already co-signed in {MARKETPLACE_REPO_URL} ({release_tag})"
            )
        raise ValueError(
            f"{agent_id}: submitted unsigned .agt must be hosted in the agent source repository, not {MARKETPLACE_REPO_URL}"
        )

    identity = check_identity(entry, entry_source_repo or repository)
    if repository_identity(repository)["repo_owner_login"].lower() != identity["repo_owner_login"].lower():
        raise ValueError("The release repository and source_repository must belong to the same owner")

    expected_tag = f"v{version}"
    if release_tag != expected_tag:
        raise ValueError(f"{agent_id}: PR release_tag must match {expected_tag!r}, got {release_tag!r}")

    expected_asset = f"{agent_id}-{version}.agt"
    asset_name = entry.get("asset_name")
    if asset_name != expected_asset:
        raise ValueError(f"{agent_id}: asset_name must match {expected_asset!r}, got {asset_name!r}")

    sha256 = entry.get("sha256")
    if not isinstance(sha256, str) or not HEX_SHA256_RE.fullmatch(sha256):
        raise ValueError(f"{agent_id}: sha256 must be a 64-character lowercase hex digest")

    source_id = entry.get("agent_source_id")
    if source_id is not None and (not isinstance(source_id, str) or not HEX_SHA256_RE.fullmatch(source_id)):
        raise ValueError(f"{agent_id}: agent_source_id must be a 64-character lowercase hex digest")

    size_bytes = None
    if "size_bytes" in entry:
        raw_size = entry["size_bytes"]
        if isinstance(raw_size, bool) or not isinstance(raw_size, int) or raw_size < 0:
            raise ValueError(f"{agent_id}: size_bytes must be a non-negative integer, got {raw_size!r}")
        size_bytes = raw_size

    large_package_reason = None
    if "large_package_reason" in entry:
        raw_reason = entry["large_package_reason"]
        checked = _check_safe_text(raw_reason, f"{agent_id}.large_package_reason", max_len=1024)
        if checked != checked.strip():
            raise ValueError(f"{agent_id}: large_package_reason must not have leading or trailing whitespace")
        large_package_reason = checked
    if size_bytes is not None and size_bytes > LARGE_ARCHIVE_WARN_BYTES and large_package_reason is None:
        raise ValueError(
            f"{agent_id}: size_bytes ({size_bytes}) exceeds 0.5 GiB ({LARGE_ARCHIVE_WARN_BYTES} bytes) "
            "and requires a non-empty large_package_reason"
        )

    if entry.get("license") != "CC-BY-NC-4.0":
        raise ValueError(f"{agent_id}: license must be 'CC-BY-NC-4.0'")

    summary = entry.get("summary")
    if not isinstance(summary, dict) or set(summary.keys()) != {"en", "zh-CN"}:
        raise ValueError(f"{agent_id}: summary must be a bilingual object with keys 'en' and 'zh-CN'")
    summary_en = _check_safe_text(summary.get("en"), f"{agent_id}.summary.en", max_len=1000)
    summary_zh = _check_safe_text(summary.get("zh-CN"), f"{agent_id}.summary.zh-CN", max_len=1000)

    asset_url = f"{repository}/releases/download/{release_tag}/{asset_name}"
    _check_https_url(asset_url, f"{agent_id}.asset_url")

    same_name = any(key != uid and row.get("package_slug") == agent_id for key, row in base_by_id.items())
    result = {
        **identity,
        "change_type": change_type,
        "package_slug": agent_id,
        "display_name": display_name,
        "kind": kind,
        "version": version,
        "format_version": "agt/1",
        "publisher_namespace": namespace,
        "python_version": python_version,
        "license": "CC-BY-NC-4.0",
        "summary": {
            "en": summary_en,
            "zh-CN": summary_zh,
        },
        "source_repository": entry_source_repo if entry_source_repo is not None else repository,
        "source_release_tag": release_tag,
        "asset_name": asset_name,
        "asset_url": asset_url,
        "expected_sha256": sha256,
        "suggested_release_tag": f"cert-{agent_id}-v{version}" + (f"-{uid}" if same_name else ""),
    }
    if change_type == "updated":
        prev = base_by_id[uid]
        result["previous_version"] = prev.get("version")
        result["previous_publisher_namespace"] = prev.get("publisher_namespace")
        result["previous_repository"] = prev.get("repository")
    if source_id is not None:
        result["agent_source_id"] = source_id
    if size_bytes is not None:
        result["size_bytes"] = size_bytes
    if large_package_reason is not None:
        result["large_package_reason"] = large_package_reason
    return result


def archive_identity(archive_path: Path) -> tuple[str, str, str]:
    with zipfile.ZipFile(archive_path, "r") as zf:
        try:
            manifest_raw = zf.read("META-INF/manifest.json")
        except KeyError as exc:
            raise ValueError("Archive is missing META-INF/manifest.json") from exc
        try:
            agent = tomllib.loads(zf.read("agent.toml").decode("utf-8"))
        except KeyError as exc:
            raise ValueError("Archive is missing agent.toml") from exc
    manifest = json.loads(manifest_raw.decode("utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("META-INF/manifest.json must be a JSON object")

    source = manifest.get("source")
    namespace = source.get("namespace") if isinstance(source, dict) else None
    source_id = manifest.get("agent_source_id")
    if not isinstance(namespace, str) or not AGENT_ID_RE.fullmatch(namespace):
        raise ValueError("Invalid manifest source.namespace")
    if not isinstance(source_id, str) or not HEX_SHA256_RE.fullmatch(source_id):
        raise ValueError("Invalid manifest agent_source_id")
    slug = agent.get("agent_id", source.get("name"))
    if not isinstance(slug, str) or not AGENT_ID_RE.fullmatch(slug):
        raise ValueError("Invalid agent.toml agent_id")
    return namespace, source_id, slug


def verify_archive_match(archive_path: Path, inspect_data: dict, candidate: dict | None = None) -> dict:
    if not isinstance(inspect_data, dict):
        raise ValueError("Inspect output must be a JSON object")
    if not archive_path.is_file():
        raise ValueError(f"Archive not found: {archive_path}")

    namespace, agent_source_id, agent_id = archive_identity(archive_path)
    if agent_id != inspect_data.get("agent_id"):
        raise ValueError("agent.toml agent_id differs from inspect agent_id")
    display_name = inspect_data.get("name") or agent_id
    kind = inspect_data.get("kind")
    agent_version = inspect_data.get("agent_version")
    source_namespace = inspect_data.get("source_namespace")
    if namespace != source_namespace:
        raise ValueError(f"Manifest source.namespace {namespace!r} differs from inspect source_namespace {source_namespace!r}")
    source_name = inspect_data.get("source_name")
    python_minor = inspect_data.get("python_minor")

    for label, val, rx in (
        ("agent_id", agent_id, AGENT_ID_RE),
        ("source_name", source_name, AGENT_ID_RE),
        ("agent_version", agent_version, TWO_PART_VERSION_RE),
        ("python_minor", python_minor, PYTHON_MINOR_RE),
    ):
        if not isinstance(val, str) or not rx.fullmatch(val):
            raise ValueError(f"Invalid archive {label}: {val!r}")

    display_name = _check_safe_text(display_name, "archive.name", max_len=120, single_line=True)
    if kind not in VALID_KINDS:
        raise ValueError(f"Invalid archive kind: {kind!r}")
    if source_namespace == "system":
        raise ValueError("Reserved namespace 'system' is not allowed")

    archive_size = archive_path.stat().st_size
    large_package_risk = archive_size > LARGE_ARCHIVE_WARN_BYTES
    inspect_reason = inspect_data.get("large_package_reason")
    if inspect_reason is not None:
        inspect_reason = _check_safe_text(inspect_reason, "inspect.large_package_reason", max_len=1024)
    resolved_reason = inspect_reason

    if candidate is not None:
        if not isinstance(candidate, dict):
            raise ValueError("Candidate metadata must be a JSON object")
        checks = [
            ("agent_id", agent_id, candidate.get("package_slug")),
            ("kind", kind, candidate.get("kind")),
            ("agent_version", agent_version, candidate.get("version")),
            ("source_namespace", source_namespace, candidate.get("publisher_namespace")),
            ("python_minor", python_minor, candidate.get("python_version")),
        ]
        mismatches = [
            f"{field}: archive={actual!r} != PR={expected!r}"
            for field, actual, expected in checks
            if actual != expected
        ]
        cand_source_id = candidate.get("agent_source_id")
        if cand_source_id is not None and agent_source_id != cand_source_id:
            mismatches.append(f"agent_source_id: archive={agent_source_id!r} != PR={cand_source_id!r}")
        cand_size = candidate.get("size_bytes")
        if cand_size is not None and archive_size != cand_size:
            mismatches.append(f"size_bytes: archive={archive_size!r} != PR={cand_size!r}")
        if mismatches:
            raise ValueError("Archive metadata does not match PR catalog.json: " + "; ".join(mismatches))
        cand_reason = candidate.get("large_package_reason")
        if cand_reason is not None:
            resolved_reason = _check_safe_text(cand_reason, "candidate.large_package_reason", max_len=1024)

    if large_package_risk and not resolved_reason:
        raise ValueError(
            f"Archive size ({archive_size} bytes) exceeds 0.5 GiB ({LARGE_ARCHIVE_WARN_BYTES} bytes) "
            "and requires a non-empty large_package_reason"
        )

    meta = {
        "agent_id": agent_id,
        "display_name": display_name,
        "kind": kind,
        "agent_version": agent_version,
        "source_namespace": source_namespace,
        "source_name": source_name,
        "python_minor": python_minor,
        "agent_source_id": agent_source_id,
        "asset_name": f"{agent_id}-{agent_version}.agt",
        "archive_size": archive_size,
        "large_package_risk": large_package_risk,
        "permissions": list(inspect_data.get("permissions") or []),
        "skills": list(inspect_data.get("skills") or []),
        "tools": list(inspect_data.get("tools") or []),
        "mcp_servers": list(inspect_data.get("mcp_servers") or []),
        "hooks": list(inspect_data.get("hooks") or []),
        "signature_status": str(inspect_data.get("signature_status") or "unknown"),
        "entry_count": int(inspect_data.get("entry_count") or 0),
    }
    if resolved_reason is not None:
        meta["large_package_reason"] = resolved_reason
    return meta


def render_prescreen_comment(
    *,
    pr_head_sha: str,
    run_url: str,
    candidate: dict | None = None,
    inspect_data: dict | None = None,
    archive_meta: dict | None = None,
    trust_policy: dict | None = None,
    error: str | None = None,
) -> str:
    if not isinstance(pr_head_sha, str) or not GIT_SHA_RE.fullmatch(pr_head_sha):
        raise ValueError(f"Invalid pr_head_sha: {pr_head_sha!r}")
    _check_https_url(run_url, "run_url")

    if error is not None:
        safe_err = error.strip().replace("```", "'''") or "Unknown pre-screen failure."
        return "\n".join(
            [
                PRESCREEN_MARKER,
                "## Aegyce Official Certification Pre-Screen Failed",
                "",
                f"- **Pinned PR Head SHA**: `{pr_head_sha}`",
                f"- **Actions Run**: [Inspect pre-screen logs]({run_url})",
                "",
                "The `official-signing` approval gate was **not** queued because automated pre-screening failed:",
                "",
                "```text",
                safe_err,
                "```",
                "",
                "Fix the issue above and push a new commit to this Pull Request to re-run pre-screening.",
                "",
            ]
        )

    if candidate is None or inspect_data is None or trust_policy is None:
        raise ValueError("candidate, inspect_data, and trust_policy are required when error is not set")

    certified_list = trust_policy.get("certified")
    certified_set = set(certified_list) if isinstance(certified_list, list) else set()
    namespace = candidate["publisher_namespace"]
    is_new_namespace = namespace not in certified_set
    ns_status = (
        f"`{namespace}` (**NEW** — will be added to `trust/policy.json` on approval)"
        if is_new_namespace
        else f"`{namespace}` (already in `trust/policy.json`)"
    )

    permissions = inspect_data.get("permissions") or []
    skills = inspect_data.get("skills") or []
    tools = inspect_data.get("tools") or []
    mcp_servers = inspect_data.get("mcp_servers") or []
    hooks = inspect_data.get("hooks") or []
    entry_count = inspect_data.get("entry_count")
    sig_status = _escape_md_cell(str(inspect_data.get("signature_status") or "unsigned"))
    agent_source_id = (archive_meta or {}).get("agent_source_id") or candidate.get("agent_source_id") or "—"

    def fmt_list(items: list) -> str:
        if not items:
            return "_(none)_"
        return ", ".join(_escape_code_inline(str(item)) for item in items)

    change_type = str(candidate.get("change_type", "added"))
    if change_type == "updated":
        prev_ver = _escape_md_cell(str(candidate.get("previous_version") or "?"))
        prev_ns = _escape_md_cell(str(candidate.get("previous_publisher_namespace") or "?"))
        change_desc = f"`updated` (previous: `v{prev_ver}`, namespace `{prev_ns}`)"
    else:
        change_desc = f"`{_escape_md_cell(change_type)}`"

    archive_size = (
        (archive_meta or {}).get("archive_size")
        if (archive_meta or {}).get("archive_size") is not None
        else inspect_data.get("archive_size")
    )
    if archive_size is None:
        archive_size = candidate.get("size_bytes")
    large_package_risk = (
        isinstance(archive_size, int)
        and not isinstance(archive_size, bool)
        and archive_size > LARGE_ARCHIVE_WARN_BYTES
    )
    large_package_reason = (
        candidate.get("large_package_reason")
        or (archive_meta or {}).get("large_package_reason")
        or inspect_data.get("large_package_reason")
    )

    lines = [
        PRESCREEN_MARKER,
        "## Aegyce Official Certification Pre-Screen Passed",
        "",
        "> **Human Approval Required**: Automated pre-screening passed, but CI **never** signs or publishes automatically. "
        "Signing is pinned strictly to commit "
        f"`{pr_head_sha}` — any new push invalidates this run and requires re-approval.",
        "",
    ]
    if large_package_risk:
        mib = archive_size / (1024 * 1024)
        reason_disp = _escape_md_cell(str(large_package_reason or "(not provided)"))
        lines.extend(
            [
                f"> **Large Package Risk (>0.5 GiB)**: This `.agt` archive is **{mib:.2f} MiB** (`{archive_size}` bytes). "
                f"Publisher explanation: {reason_disp}",
                "",
            ]
        )
    lines.extend(
        [
            "### Agent Submission Summary",
            "",
            "| Field | Value |",
            "| --- | --- |",
            f"| **Change Type** | {change_desc} |",
            f"| **Repository UID** | `{_escape_md_cell(candidate['agent_uid'])}` |",
            f"| **Package slug** | `{_escape_md_cell(candidate['package_slug'])}` |",
            f"| **Display Name** | {_escape_md_cell(candidate['display_name'])} |",
            f"| **Kind / Version** | `{_escape_md_cell(candidate['kind'])}` / `{_escape_md_cell(candidate['version'])}` (`agt/1`) |",
            f"| **Publisher Namespace** | {ns_status} |",
            f"| **Python Runtime** | `{_escape_md_cell(candidate['python_version'])}` |",
            f"| **License** | `{_escape_md_cell(candidate['license'])}` |",
            f"| **Submitted Asset URL** | `{_escape_md_cell(candidate['asset_url'])}` |",
            f"| **Expected SHA-256** | `{_escape_md_cell(candidate['expected_sha256'])}` |",
            f"| **Agent Source ID** | `{_escape_md_cell(str(agent_source_id))}` |",
            f"| **Target Certified Tag** | `{_escape_md_cell(candidate['suggested_release_tag'])}` |",
            f"| **Archive Status** | `{sig_status}` ({entry_count if entry_count is not None else '?'} payload entries) |",
        ]
    )
    if isinstance(archive_size, int) and not isinstance(archive_size, bool):
        size_label = f"`{archive_size}` bytes ({archive_size / (1024 * 1024):.2f} MiB)"
        if large_package_risk:
            size_label += " — **Large package risk (>0.5 GiB)**"
        lines.append(f"| **Archive Size** | {size_label} |")
    if large_package_reason:
        lines.append(f"| **Large Package Reason** | {_escape_md_cell(str(large_package_reason))} |")
    lines.extend(
        [
            "",
            "### `agt inspect` Capability & Permissions Summary",
            "",
            f"- **Permissions**: {fmt_list(permissions)}",
            f"- **Skills**: {fmt_list(skills)}",
            f"- **Tools**: {fmt_list(tools)}",
            f"- **MCP Servers**: {fmt_list(mcp_servers)}",
            f"- **Hooks**: {fmt_list(hooks)}",
            "",
            "### Next Step for Maintainers (1-Click Approval)",
            "",
            f"1. Review the PR diff, declared `[permissions]`, and archive contents pinned to `{pr_head_sha}`.",
            f"2. Open the [**Certify and Official Co-Sign Actions Run**]({run_url}) and click **Review deployments → `official-signing` → Approve and deploy**.",
            "3. Upon approval, the workflow verifies the PR is still open and pinned to this exact commit, co-signs with an ephemeral Ed25519 leaf cert via the Intermediate Co-Signing CA, verifies the full chain offline against `trust/`, publishes the immutable Release, updates `catalog.json`"
            + (" and `trust/policy.json`" if is_new_namespace else "")
            + " on `main`, closes this PR, and automatically syncs `https://marketplace.aegyce.com/catalog.json`.",
            "",
        ]
    )
    return "\n".join(lines)


def release_tags(repository: str, agent_id: str, version: str, sha256: str, uid: str) -> tuple[str, ...]:
    version_tag = f"v{version}"
    if repository != MARKETPLACE_REPO_URL:
        return (version_tag,)
    certified = f"cert-{agent_id}-{version_tag}"
    return version_tag, certified, f"{certified}-{sha256[:12]}", f"{certified}-{uid}"


def apply_signed_entry(
    catalog_path: Path,
    trust_policy_path: Path,
    candidate: dict,
    *,
    repository: str,
    release_tag: str,
    asset_name: str,
    signed_sha256: str,
    agent_source_id: str,
    signed_size_bytes: int | None = None,
) -> dict:
    if not _is_valid_github_repo_url(repository):
        raise ValueError(f"Invalid target repository URL: {repository!r}")
    if not isinstance(signed_sha256, str) or not HEX_SHA256_RE.fullmatch(signed_sha256):
        raise ValueError(f"Invalid signed_sha256: {signed_sha256!r}")
    if not isinstance(agent_source_id, str) or not HEX_SHA256_RE.fullmatch(agent_source_id):
        raise ValueError(f"Invalid agent_source_id: {agent_source_id!r}")

    source_repo = candidate.get("source_repository", candidate.get("repository", candidate.get("normalized_repo_url")))
    if source_repo is not None and not _is_valid_github_repo_url(source_repo):
        raise ValueError(f"Invalid source_repository URL: {source_repo!r}")

    agent_id = candidate.get("package_slug")
    version = candidate.get("version")
    namespace = candidate.get("publisher_namespace")
    kind = candidate.get("kind")
    python_version = candidate.get("python_version")
    format_version = candidate.get("format_version", "agt/1")
    license_id = candidate.get("license", "CC-BY-NC-4.0")
    display_name = _check_safe_text(candidate.get("display_name"), "candidate.display_name", max_len=120, single_line=True)

    if not isinstance(agent_id, str) or not AGENT_ID_RE.fullmatch(agent_id) or len(agent_id) > 64:
        raise ValueError(f"Invalid agent_id: {agent_id!r}")
    if not isinstance(version, str) or not TWO_PART_VERSION_RE.fullmatch(version):
        raise ValueError(f"Invalid version: {version!r}")
    if kind not in VALID_KINDS:
        raise ValueError(f"Invalid kind: {kind!r}")
    if not isinstance(python_version, str) or not PYTHON_MINOR_RE.fullmatch(python_version):
        raise ValueError(f"Invalid python_version: {python_version!r}")
    if format_version != "agt/1":
        raise ValueError(f"Invalid format_version: {format_version!r}")
    if license_id != "CC-BY-NC-4.0":
        raise ValueError(f"Invalid license: {license_id!r}")
    summary = candidate.get("summary")
    if not isinstance(summary, dict) or set(summary.keys()) != {"en", "zh-CN"}:
        raise ValueError("Candidate summary must contain bilingual keys 'en' and 'zh-CN'")
    summary_en = _check_safe_text(summary.get("en"), "candidate.summary.en", max_len=1000)
    summary_zh = _check_safe_text(summary.get("zh-CN"), "candidate.summary.zh-CN", max_len=1000)

    expected_asset = f"{agent_id}-{version}.agt"
    if asset_name != expected_asset:
        raise ValueError(f"asset_name mismatch: expected {expected_asset!r}, got {asset_name!r}")

    identity = check_identity(candidate, source_repo)
    expected_tags = release_tags(repository, agent_id, version, signed_sha256, identity["agent_uid"])
    if not isinstance(release_tag, str) or release_tag not in expected_tags:
        raise ValueError(f"Invalid release_tag {release_tag!r} for {repository} (expected {' or '.join(expected_tags)})")

    if not isinstance(namespace, str) or not AGENT_ID_RE.fullmatch(namespace) or len(namespace) > 64 or namespace == "system":
        raise ValueError(f"Invalid publisher_namespace: {namespace!r}")

    policy = _read_json(trust_policy_path)
    certified = policy.get("certified")
    if not isinstance(certified, list) or not all(isinstance(n, str) for n in certified):
        raise ValueError("trust/policy.json must contain a certified namespace list")

    catalog = _read_json(catalog_path)
    agents = catalog.get("agents")
    if not isinstance(agents, list):
        raise ValueError("catalog.json must contain an agents list")

    signed_entry: dict[str, object] = {
        **identity,
        "package_slug": agent_id,
        "display_name": display_name,
        "kind": kind,
        "version": version,
        "format_version": format_version,
        "publisher_namespace": namespace,
        "agent_source_id": agent_source_id,
        "python_version": python_version,
        "distribution": "github-release",
        "repository": repository,
    }
    if source_repo is not None and source_repo != repository:
        signed_entry["source_repository"] = source_repo
    resolved_size_bytes = signed_size_bytes if signed_size_bytes is not None else candidate.get("size_bytes")
    if resolved_size_bytes is not None:
        if isinstance(resolved_size_bytes, bool) or not isinstance(resolved_size_bytes, int) or resolved_size_bytes < 0:
            raise ValueError(f"Invalid size_bytes: {resolved_size_bytes!r}")
    resolved_large_reason = candidate.get("large_package_reason")
    if resolved_large_reason is not None:
        resolved_large_reason = _check_safe_text(
            resolved_large_reason, "candidate.large_package_reason", max_len=1024
        )
        if resolved_large_reason != resolved_large_reason.strip():
            raise ValueError("candidate.large_package_reason must not have leading or trailing whitespace")
    if (
        resolved_size_bytes is not None
        and resolved_size_bytes > LARGE_ARCHIVE_WARN_BYTES
        and resolved_large_reason is None
    ):
        raise ValueError(
            f"size_bytes ({resolved_size_bytes}) exceeds 0.5 GiB ({LARGE_ARCHIVE_WARN_BYTES} bytes) "
            "and requires a non-empty large_package_reason"
        )

    signed_entry.update(
        {
            "release_tag": release_tag,
            "asset_name": asset_name,
            "sha256": signed_sha256,
        }
    )
    if resolved_size_bytes is not None:
        signed_entry["size_bytes"] = resolved_size_bytes
    if resolved_large_reason is not None:
        signed_entry["large_package_reason"] = resolved_large_reason
    signed_entry.update(
        {
            "license": license_id,
            "summary": {
                "en": summary_en,
                "zh-CN": summary_zh,
            },
        }
    )

    action = "added"
    for idx, existing in enumerate(agents):
        if isinstance(existing, dict) and existing.get("agent_uid") == identity["agent_uid"]:
            agents[idx] = signed_entry
            action = "updated"
            break
    else:
        agents.append(signed_entry)

    policy_updated = namespace not in certified
    if policy_updated:
        certified.append(namespace)
        trust_policy_path.write_text(json.dumps(policy, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    catalog["agents"] = agents
    catalog_path.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    summary_result = {
        "agent_uid": identity["agent_uid"],
        "package_slug": agent_id,
        "version": version,
        "publisher_namespace": namespace,
        "action": action,
        "policy_updated": policy_updated,
        "repository": repository,
        "release_tag": release_tag,
        "asset_name": asset_name,
        "sha256": signed_sha256,
        "agent_source_id": agent_source_id,
    }
    if "source_repository" in signed_entry:
        summary_result["source_repository"] = signed_entry["source_repository"]
    if "size_bytes" in signed_entry:
        summary_result["size_bytes"] = signed_entry["size_bytes"]
    if "large_package_reason" in signed_entry:
        summary_result["large_package_reason"] = signed_entry["large_package_reason"]
    return summary_result


def _load_changed_files(raw: str) -> list[str]:
    if raw.startswith("@"):
        text = Path(raw[1:]).read_text(encoding="utf-8")
    else:
        text = raw
    parsed = json.loads(text)
    if not isinstance(parsed, list):
        raise ValueError("changed_files must be a JSON array")
    return parsed


def _cmd_extract_pr_candidate(args: argparse.Namespace) -> int:
    base_catalog = _read_json(Path(args.base_catalog))
    pr_catalog = _read_json(Path(args.pr_catalog))
    changed_files = _load_changed_files(args.changed_files)
    candidate = extract_pr_candidate(base_catalog, pr_catalog, changed_files)
    print(json.dumps(candidate, indent=2, ensure_ascii=False))
    return 0


def _cmd_verify_archive_match(args: argparse.Namespace) -> int:
    inspect_data = _read_json(Path(args.inspect))
    candidate = _read_json(Path(args.candidate)) if args.candidate else None
    meta = verify_archive_match(Path(args.archive), inspect_data, candidate=candidate)
    if args.github_output:
        write_github_output(
            Path(args.github_output),
            {
                "agent_id": meta["agent_id"],
                "display_name": meta["display_name"],
                "kind": meta["kind"],
                "agent_version": meta["agent_version"],
                "source_namespace": meta["source_namespace"],
                "source_name": meta["source_name"],
                "python_minor": meta["python_minor"],
                "agent_source_id": meta["agent_source_id"],
                "asset_name": meta["asset_name"],
            },
        )
    print(json.dumps(meta, indent=2, ensure_ascii=False))
    return 0


def _cmd_render_prescreen_comment(args: argparse.Namespace) -> int:
    error_text = args.error
    if args.error_file:
        error_text = Path(args.error_file).read_text(encoding="utf-8").strip()

    if error_text is not None:
        markdown = render_prescreen_comment(
            pr_head_sha=args.pr_head_sha,
            run_url=args.run_url,
            error=error_text,
        )
    else:
        if not (args.candidate and args.inspect and args.trust_policy):
            raise ValueError("--candidate, --inspect, and --trust-policy are required unless --error/--error-file is set")
        markdown = render_prescreen_comment(
            pr_head_sha=args.pr_head_sha,
            run_url=args.run_url,
            candidate=_read_json(Path(args.candidate)),
            inspect_data=_read_json(Path(args.inspect)),
            archive_meta=_read_json(Path(args.archive_meta)) if args.archive_meta else None,
            trust_policy=_read_json(Path(args.trust_policy)),
        )

    if args.output:
        Path(args.output).write_text(markdown, encoding="utf-8")
    else:
        sys.stdout.write(markdown)
    return 0


def _cmd_apply_signed_entry(args: argparse.Namespace) -> int:
    candidate = _read_json(Path(args.candidate))
    result = apply_signed_entry(
        Path(args.catalog),
        Path(args.trust_policy),
        candidate,
        repository=args.repository,
        release_tag=args.release_tag,
        asset_name=args.asset_name,
        signed_sha256=args.signed_sha256,
        agent_source_id=args.agent_source_id,
        signed_size_bytes=args.signed_size_bytes,
    )
    if args.github_output:
        write_github_output(
            Path(args.github_output),
            {
                "policy_updated": "true" if result["policy_updated"] else "false",
                "catalog_action": result["action"],
            },
        )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _cmd_validate_manual_inputs(args: argparse.Namespace) -> int:
    validated = validate_manual_inputs(args.asset_url, args.expected_sha256, args.release_tag, args.source_repository)
    print(json.dumps(validated, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Aegyce Marketplace certification workflow helper.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_extract = sub.add_parser("extract-pr-candidate", help="Validate and extract the single agent PR diff.")
    p_extract.add_argument("--base-catalog", required=True)
    p_extract.add_argument("--pr-catalog", required=True)
    p_extract.add_argument("--changed-files", required=True, help="JSON list of changed paths or @file path.")
    p_extract.set_defaults(func=_cmd_extract_pr_candidate)

    p_verify = sub.add_parser("verify-archive-match", help="Validate archive manifest + agt inspect output.")
    p_verify.add_argument("--archive", required=True)
    p_verify.add_argument("--inspect", required=True)
    p_verify.add_argument("--candidate")
    p_verify.add_argument("--github-output")
    p_verify.set_defaults(func=_cmd_verify_archive_match)

    p_render = sub.add_parser("render-prescreen-comment", help="Render sticky PR pre-screen Markdown comment.")
    p_render.add_argument("--pr-head-sha", required=True)
    p_render.add_argument("--run-url", required=True)
    p_render.add_argument("--candidate")
    p_render.add_argument("--inspect")
    p_render.add_argument("--archive-meta")
    p_render.add_argument("--trust-policy")
    p_render.add_argument("--error")
    p_render.add_argument("--error-file")
    p_render.add_argument("--output")
    p_render.set_defaults(func=_cmd_render_prescreen_comment)

    p_apply = sub.add_parser("apply-signed-entry", help="Apply co-signed entry to catalog.json and trust/policy.json.")
    p_apply.add_argument("--catalog", required=True)
    p_apply.add_argument("--trust-policy", required=True)
    p_apply.add_argument("--candidate", required=True)
    p_apply.add_argument("--repository", required=True)
    p_apply.add_argument("--release-tag", required=True)
    p_apply.add_argument("--asset-name", required=True)
    p_apply.add_argument("--signed-sha256", required=True)
    p_apply.add_argument("--agent-source-id", required=True)
    p_apply.add_argument("--signed-size-bytes", type=int)
    p_apply.add_argument("--github-output")
    p_apply.set_defaults(func=_cmd_apply_signed_entry)

    p_manual = sub.add_parser("validate-manual-inputs", help="Validate manual workflow_dispatch inputs.")
    p_manual.add_argument("--asset-url", required=True)
    p_manual.add_argument("--expected-sha256", required=True)
    p_manual.add_argument("--release-tag", default="")
    p_manual.add_argument("--source-repository", default="")
    p_manual.set_defaults(func=_cmd_validate_manual_inputs)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
