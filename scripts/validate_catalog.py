#!/usr/bin/env python3.12
"""Validate the Aegyce Marketplace .agt catalog, trust roots, and repository hygiene."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys
import tempfile
from urllib.parse import quote

from certification_helper import (
    CTRL_CHAR_RE,
    LARGE_ARCHIVE_WARN_BYTES,
    MARKETPLACE_REPO_URL,
    UNSAFE_HTML_RE,
    _is_valid_github_repo_url,
    archive_identity,
    check_identity,
    release_tags,
)

SCHEMA_VERSION = "aegyce-marketplace/1"
AGENT_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TWO_PART_VERSION_RE = re.compile(r"^\d+\.\d+$")
PYTHON_MINOR_RE = re.compile(r"^3\.\d+$")
HEX_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

VALID_KINDS = {"general", "collaboration", "domain"}
VALID_DISTRIBUTIONS = {"github-release", "os-builtin"}

SECRET_RE = re.compile(
    r"PRIVATE KEY|BEGIN RSA|BEGIN EC|BEGIN OPENSSH|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}",
    re.IGNORECASE,
)
SKIP_DIRS = {".git", "__pycache__"}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".ico", ".agt", ".pyc"}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def shebang_interpreter(line: bytes) -> str | None:
    fields = line[2:].decode("utf-8", "surrogateescape").split(None, 1)
    if not fields:
        return None
    interpreter = PurePosixPath(fields[0]).name
    if interpreter != "env" or len(fields) == 1:
        return interpreter
    arguments = re.sub(r"^(?:-[iv]*S|--split-string=)", "", fields[1])
    try:
        tokens = iter(shlex.split(arguments))
    except ValueError:
        tokens = iter(arguments.split())
    options = True
    for token in tokens:
        if options and token.startswith("-"):
            if token in ("-", "--"):
                options = False
            elif token in ("--unset", "--chdir", "--argv0") or re.fullmatch(r"-[iv]*[uCa]", token):
                next(tokens, None)
            continue
        options = False
        if "=" not in token:
            return PurePosixPath(token).name
    return None


def validate_trust(root: Path, trust_cfg: dict) -> set[str]:
    public = {"publishers": "trust/publishers.pem", "revocations": "trust/revocations.pem", "policy": "trust/policy.json"}
    if trust_cfg != public or (root / "trust").is_symlink():
        raise ValueError("catalog.json must reference the three public Marketplace trust paths")
    for rel in public.values():
        target = root / rel
        if not target.is_file() or target.is_symlink():
            raise ValueError(f"Missing trust file: {rel}")

    publishers_text = (root / public["publishers"]).read_text(encoding="utf-8")
    if "-----BEGIN CERTIFICATE-----" not in publishers_text or "-----END CERTIFICATE-----" not in publishers_text:
        raise ValueError("trust/publishers.pem must contain a PEM X.509 certificate")
    if SECRET_RE.search(publishers_text):
        raise ValueError("Private key material found in trust/publishers.pem")

    revocations_text = (root / public["revocations"]).read_text(encoding="utf-8")
    if "-----BEGIN X509 CRL-----" not in revocations_text or "-----END X509 CRL-----" not in revocations_text:
        raise ValueError("trust/revocations.pem must contain a PEM X.509 CRL")
    if SECRET_RE.search(revocations_text):
        raise ValueError("Private key material found in trust/revocations.pem")

    policy = read_json(root / public["policy"])
    certified = policy.get("certified")
    if (
        not isinstance(certified, list)
        or not certified
        or not all(isinstance(n, str) and AGENT_ID_RE.fullmatch(n) and n != "system" for n in certified)
    ):
        raise ValueError("trust/policy.json must contain a non-empty certified publisher namespace list")
    if not isinstance(policy.get("revoked_keys"), list):
        raise ValueError("trust/policy.json must contain a revoked_keys list")
    return set(certified)


def validate_licenses(root: Path) -> None:
    license_path = root / "LICENSE"
    commercial_path = root / "COMMERCIAL-LICENSE.md"
    if not license_path.is_file() or not commercial_path.is_file():
        raise ValueError("Repository must include LICENSE and COMMERCIAL-LICENSE.md")
    license_text = license_path.read_text(encoding="utf-8")
    if "Attribution-NonCommercial 4.0 International" not in license_text:
        raise ValueError("LICENSE must be the unmodified CC BY-NC 4.0 license text")


def validate_hygiene(root: Path) -> None:
    for path in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_symlink():
            raise ValueError(f"Repository must not contain symlinks: {path.relative_to(root)}")
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        raw = path.read_bytes()
        first_line = raw.split(b"\n", 1)[0]
        if first_line.startswith(b"#!") and shebang_interpreter(first_line) in ("python", "python3"):
            raise ValueError(f"Specify an explicit Python minor version in shebang: {rel}")
        if path.suffix.lower() in BINARY_SUFFIXES:
            continue
        # Skip self-definition regexes inside validator & its unit tests
        if rel in ("scripts/validate_catalog.py", "tests/test_catalog.py"):
            continue
        text = raw.decode("utf-8", "ignore")
        if SECRET_RE.search(text):
            raise ValueError(f"Sensitive key or credential pattern found in {rel}")


def validate_catalog(root: Path, *, allow_pending_namespace: bool = False) -> dict:
    catalog_path = root / "catalog.json"
    if not catalog_path.is_file():
        raise ValueError("Missing catalog.json")
    catalog = read_json(catalog_path)
    if catalog.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Unsupported schema_version: {catalog.get('schema_version')!r}")

    marketplace = catalog.get("marketplace")
    if not isinstance(marketplace, dict):
        raise ValueError("Missing marketplace metadata")
    for field in ("name", "display_name", "website", "repository"):
        val = marketplace.get(field)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"Missing marketplace.{field}")

    certified_namespaces = validate_trust(root, catalog.get("trust"))
    validate_licenses(root)

    agents = catalog.get("agents")
    if not isinstance(agents, list) or not agents:
        raise ValueError("catalog.json must list at least one official agent")

    seen_ids: set[str] = set()
    for entry in agents:
        if not isinstance(entry, dict):
            raise ValueError("Each agent entry must be a JSON object")
        agent_id = entry.get("package_slug")
        if "agent_id" in entry or not isinstance(agent_id, str) or not AGENT_ID_RE.fullmatch(agent_id):
            raise ValueError(f"Invalid package_slug: {agent_id!r}")

        if not isinstance(entry.get("display_name"), str) or not entry["display_name"].strip():
            raise ValueError(f"{agent_id}: missing display_name")
        if entry.get("kind") not in VALID_KINDS:
            raise ValueError(f"{agent_id}: invalid kind {entry.get('kind')!r}")
        version = entry.get("version")
        if not isinstance(version, str) or not TWO_PART_VERSION_RE.fullmatch(version):
            raise ValueError(f"{agent_id}: version must use two-part X.Y format, got {version!r}")
        if entry.get("format_version") != "agt/1":
            raise ValueError(f"{agent_id}: format_version must be 'agt/1'")
        namespace = entry.get("publisher_namespace")
        if not isinstance(namespace, str) or not AGENT_ID_RE.fullmatch(namespace) or namespace == "system":
            raise ValueError(f"{agent_id}: invalid publisher_namespace {namespace!r}")
        if namespace not in certified_namespaces:
            if allow_pending_namespace:
                print(
                    f"Pending certification notice: {agent_id}: publisher_namespace {namespace!r} "
                    "is not yet in trust/policy.json certified list."
                )
            else:
                raise ValueError(f"{agent_id}: publisher_namespace {namespace!r} is not in trust/policy.json certified list")
        py_ver = entry.get("python_version")
        if not isinstance(py_ver, str) or not PYTHON_MINOR_RE.fullmatch(py_ver):
            raise ValueError(f"{agent_id}: python_version must specify an explicit 3.x minor, got {py_ver!r}")
        if entry.get("license") != "CC-BY-NC-4.0":
            raise ValueError(f"{agent_id}: license must be 'CC-BY-NC-4.0'")

        summary = entry.get("summary")
        if not isinstance(summary, dict):
            raise ValueError(f"{agent_id}: summary must be a bilingual object")
        for lang in ("en", "zh-CN"):
            if not isinstance(summary.get(lang), str) or not summary[lang].strip():
                raise ValueError(f"{agent_id}: missing summary.{lang}")

        # agt resolves download_url before the declared distribution.
        if "download_url" in entry:
            raise ValueError(f"{agent_id}: download_url would override catalog release coordinates")
        distribution = entry.get("distribution")
        if distribution not in VALID_DISTRIBUTIONS:
            raise ValueError(f"{agent_id}: invalid distribution {distribution!r}")
        source_repo = entry.get("source_repository")
        if source_repo is not None and not _is_valid_github_repo_url(source_repo):
            raise ValueError(f"{agent_id}: invalid GitHub source_repository URL {source_repo!r}")
        identity = check_identity(entry, entry.get("source_repository", entry.get("repository")))
        uid = identity["agent_uid"]
        if uid in seen_ids:
            raise ValueError(f"Duplicate agent_uid: {uid!r}")
        seen_ids.add(uid)
        if distribution == "github-release":
            repo = entry.get("repository")
            if not _is_valid_github_repo_url(repo):
                raise ValueError(f"{agent_id}: invalid GitHub repository URL {repo!r}")
            tag = entry.get("release_tag")
            sha256 = entry.get("sha256")
            if not isinstance(sha256, str) or not HEX_SHA256_RE.fullmatch(sha256):
                raise ValueError(f"{agent_id}: sha256 must be a 64-character lowercase hex digest")
            expected_tags = release_tags(repo, agent_id, version, sha256, uid)
            if not isinstance(tag, str) or tag not in expected_tags:
                expected_desc = " or ".join(expected_tags)
                raise ValueError(f"{agent_id}: release_tag must match {expected_desc}, got {tag!r}")
            asset = entry.get("asset_name")
            if not isinstance(asset, str) or not asset.endswith(".agt") or "/" in asset or "\\" in asset:
                raise ValueError(f"{agent_id}: invalid .agt asset_name {asset!r}")
            source_id = entry.get("agent_source_id")
            if (source_id is not None or not allow_pending_namespace) and (not isinstance(source_id, str) or not HEX_SHA256_RE.fullmatch(source_id)):
                raise ValueError(f"{agent_id}: agent_source_id must be a 64-character lowercase hex digest")

        size_bytes = None
        if "size_bytes" in entry:
            raw_size = entry["size_bytes"]
            if isinstance(raw_size, bool) or not isinstance(raw_size, int) or raw_size < 0:
                raise ValueError(f"{agent_id}: size_bytes must be a non-negative integer, got {raw_size!r}")
            size_bytes = raw_size

        has_large_reason = "large_package_reason" in entry
        if has_large_reason:
            raw_reason = entry["large_package_reason"]
            if (
                not isinstance(raw_reason, str)
                or not raw_reason.strip()
                or raw_reason != raw_reason.strip()
                or len(raw_reason) > 1024
                or CTRL_CHAR_RE.search(raw_reason)
                or UNSAFE_HTML_RE.search(raw_reason)
            ):
                raise ValueError(
                    f"{agent_id}: large_package_reason must be a clean non-empty string (<= 1024 chars)"
                )
        if size_bytes is not None and size_bytes > LARGE_ARCHIVE_WARN_BYTES and not has_large_reason:
            raise ValueError(
                f"{agent_id}: size_bytes ({size_bytes}) exceeds 0.5 GiB ({LARGE_ARCHIVE_WARN_BYTES} bytes) "
                "and requires a non-empty large_package_reason"
            )

    validate_hygiene(root)
    return catalog


def validate_release(entry: dict, path: Path) -> None:
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != entry["sha256"]:
            raise ValueError(f"{entry['package_slug']}: archive SHA-256 mismatch")
    actual_size = path.stat().st_size
    if "size_bytes" in entry and entry["size_bytes"] != actual_size:
        raise ValueError(
            f"{entry['package_slug']}: archive size_bytes mismatch "
            f"(catalog={entry['size_bytes']}, actual={actual_size})"
        )
    if actual_size > LARGE_ARCHIVE_WARN_BYTES and not entry.get("large_package_reason"):
        raise ValueError(
            f"{entry['package_slug']}: archive exceeds 0.5 GiB ({actual_size} bytes) "
            "and requires a non-empty large_package_reason"
        )
    namespace, source_id, slug = archive_identity(path)
    mismatches = [key for key, value in (("publisher_namespace", namespace), ("agent_source_id", source_id), ("package_slug", slug))
                  if entry.get(key) != value]
    if mismatches:
        raise ValueError(f"{entry['package_slug']}: archive does not match catalog {', '.join(mismatches)}")


def check_releases(catalog: dict) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "release.agt"
        for entry in catalog["agents"]:
            if entry["distribution"] != "github-release":
                continue
            url = f"{entry['repository']}/releases/download/{entry['release_tag']}/{quote(entry['asset_name'])}"
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--proto",
                    "=https",
                    "--proto-redir",
                    "=https",
                    "--connect-timeout",
                    "15",
                    "--speed-limit",
                    "1024",
                    "--speed-time",
                    "40",
                    "-o",
                    str(path),
                    url,
                ],
                check=True,
            )
            validate_release(entry, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate the Aegyce Marketplace .agt catalog, trust roots, and repository hygiene."
    )
    parser.add_argument(
        "--allow-pending-namespace",
        action="store_true",
        help="Allow valid non-system publisher namespaces not yet in trust/policy.json (PR pre-screening only).",
    )
    releases = parser.add_mutually_exclusive_group()
    releases.add_argument("--check-releases", action="store_true", help="Verify published GitHub release archives.")
    releases.add_argument("--signed-archive", type=Path, help="Verify a signed asset before publishing it.")
    parser.add_argument("--agent-uid", help="Source repository UID for a signed asset with a shared file name.")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    catalog = validate_catalog(root, allow_pending_namespace=args.allow_pending_namespace)
    if args.check_releases:
        check_releases(catalog)
    if args.signed_archive:
        matches = [a for a in catalog["agents"] if a.get("asset_name") == args.signed_archive.name
                   and (args.agent_uid is None or a["agent_uid"] == args.agent_uid)]
        if len(matches) != 1:
            raise ValueError(f"Expected one catalog entry for {args.signed_archive.name}")
        validate_release(matches[0], args.signed_archive)
    mode = "PR pending-namespace" if args.allow_pending_namespace else "strict"
    print(f"Validated {len(catalog['agents'])} official .agt agents and trust roots in {root.name} ({mode} mode).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
