# Agent Certification & Official Co-Signing Workflow

[![English (current)](https://img.shields.io/badge/English-8C2F39?style=flat-square)](certification-workflow.md) [![简体中文 (available)](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-555555?style=flat-square)](certification-workflow.zh-CN.md)

**`Aegyce/aegyce-marketplace`** is the single intake, security review, checksum lock, and public trust-root repository for Aegyce `.agt` agent packages. Developers do **not** need to generate or manage X.509 certificates to submit an agent for official certification.

## Three Trust Tiers

Aegyce OS and the standalone [`agt`](https://github.com/Aegyce/agt) CLI (`1.0`) distinguish three trust tiers offline:

| Tier | Package Source & Signing | Behavior in Aegyce OS |
| --- | --- | --- |
| **L1 · Official Certified (`Certified`)** | Developer submits an unsigned, reproducible `.agt` archive and `SHA-256` via a single-entry `catalog.json` Pull Request to `Aegyce/aegyce-marketplace`. Automated checks run on trusted `main` code as pre-screening only (posting a sticky review checklist pinned to the PR `head` commit); **explicit human maintainer approval in the GitHub protected `official-signing` environment is always the mandatory final step** (passing CI never auto-triggers signing or publishing). Once a maintainer clicks **Review deployments -> Approve and deploy**, `.github/workflows/certify-and-sign.yml` verifies the PR is still open and pinned to that exact commit (anti-TOCTOU guard), uses the **Intermediate Co-Signing CA (`CA:TRUE,pathlen:0`)** to issue an **ephemeral per-signing Ed25519 leaf certificate** (`SAN URI: urn:aegyce:publisher:<namespace>`), runs `agt sign --chain`, verifies the full chain offline against `trust/`, publishes an immutable Release (`cert-<agent_id>-v<version>`), commits the signed `catalog.json` (and new namespace in `trust/policy.json` if needed) to `main`, closes the PR, and automatically syncs [the catalog](https://marketplace.aegyce.com/catalog.json) and public trust files (the top-level Root CA signing key always stays strictly offline). Verified long-term partners may alternatively submit a `publisher.csr` bound to `SAN URI: urn:aegyce:publisher:<namespace>` for human-approved namespace certificate issuance while their signing key never leaves their host. | Verified offline against built-in official root certificates (`trust/publishers.pem`), CRLs (`trust/revocations.pem`), and policy (`trust/policy.json`); marked **Certified** and admitted automatically. |
| **L2 · Community / Self-Signed (`Uncertified`)** | Unsigned or developer self-signed `.agt` archives for local testing or direct community sharing. **Self-signed certificates never grant Official Certified status.** | Explicitly labeled **Uncertified**; requires explicit local administrator confirmation (PAM re-authentication) in Aegyce OS before import. |
| **L3 · Enterprise Private CA (Optional)** | Internal agents signed with an organization's own internal CA. | Trusted only on hosts where the organization explicitly imports its internal root CA; does not affect public Marketplace certification. |

## Zero-Certificate Submission Flow (Recommended)

Follow these five steps to build and submit an `.agt` agent for Official Certified listing—no local certificate setup required:

### 1. Scaffold, Pack & Check Integrity Locally

Use the standalone [`agt`](https://github.com/Aegyce/agt) `1.0` CLI on Linux or macOS:

```bash
agt init ./my-agent --name my-agent --namespace acme --python 3.12
agt pack ./my-agent --output my-agent-1.0.agt
agt inspect my-agent-1.0.agt
agt verify my-agent-1.0.agt
```

- `agt pack` validates `agent.toml` (two-part `X.Y` version, explicit Python minor version), compiles `META-INF/descriptor.pb`, enforces security guards, and creates a reproducible `.agt` archive.
- `agt verify` (without `--trust-dir`) validates archive integrity, per-file SHA-256 digests, `descriptor.pb` equivalence, and all security guards offline.

### 2. Compute `SHA-256` & Publish an Immutable GitHub Release

```bash
sha256sum my-agent-1.0.agt > my-agent-1.0.agt.sha256
```

Publish a GitHub Release tagged `v1.0` (matching the two-part `version` in `agent.toml`) on your agent repository and attach both `my-agent-1.0.agt` and `my-agent-1.0.agt.sha256`. Ensure the repository root and package include `LICENSE` (CC BY-NC 4.0 for Aegyce-compatible non-commercial releases) and `COMMERCIAL-LICENSE.md` where applicable.

### 3. Open a Pull Request to `Aegyce/aegyce-marketplace`

Fork `Aegyce/aegyce-marketplace` and open a Pull Request modifying **only** [`catalog.json`](../catalog.json) with **one** added or updated agent entry containing:

- `agent_id`, `display_name`, `kind` (`general`, `collaboration`, or `domain`), two-part `version` (`"1.0"`), `format_version` (`"agt/1"`), `publisher_namespace` (new namespaces are supported; `system` is reserved), `python_version` (e.g., `"3.12"`), bilingual `summary` (`en` and `zh-CN`), `license` (`"CC-BY-NC-4.0"`), and `distribution: "github-release"`;
- Source `repository` URL, immutable `release_tag` (`v1.0`), `asset_name` (`my-agent-1.0.agt`), and the submitted `.agt` `sha256` digest;
- Optional `size_bytes` (non-negative integer) and `large_package_reason` (clean non-empty explanation string, **required** whenever `size_bytes > 536,870,912`, i.e., `> 0.5 GiB`, so reviewers and users see why the release is oversized).

You can pre-check catalog schema and repository hygiene locally before pushing (use `--allow-pending-namespace` if your `publisher_namespace` is not yet in `trust/policy.json`):

```bash
python3.12 scripts/validate_catalog.py --allow-pending-namespace
```

### 4. Automated Pre-Screening & Mandatory 1-Click Human Approval

> **Non-Negotiable Final Gate**: Automated CI checks (`validate-catalog.yml` and the unprivileged `prepare` job of `certify-and-sign.yml`) are **pre-screening only**. Passing CI **never** automatically triggers official CA co-signing or catalog publication. Every certification Pull Request pauses at the GitHub Protected Environment **`official-signing`** until a maintainer explicitly clicks **Review deployments -> Approve and deploy**.

1. **Automated Catalog & Hygiene Pre-Screening (`validate-catalog.yml`)**: Runs unit tests and `scripts/validate_catalog.py --allow-pending-namespace` to verify `catalog.json` schema, unique `agent_id`, matching `vX.Y` tag, 64-character lowercase hex `sha256`, trust root integrity, zero symlinks, and zero credential leaks.
2. **Trusted PR Candidate & Archive Pre-Screening (`certify-and-sign.yml` -> `prepare`)**: Runs strictly from trusted `main` code (never checking out fork PR code and holding zero signing secrets). It enforces that only `catalog.json` changed with a single valid entry, downloads the submitted `.agt`, enforces exact `SHA-256` equality, runs the SHA-256-pinned `agt 1.0` binary (`agt verify` and `agt inspect`), asserts archive metadata matches the PR entry, and posts a sticky PR review checklist pinned to the exact PR `head` commit SHA with a direct link to the Actions run.
3. **Final Human Maintainer Approval**: Maintainers review the PR diff, sticky checklist, declared `[permissions]`, scripts, hooks, MCP config, and license compliance against the pinned commit, then click **Review deployments -> `official-signing` -> Approve and deploy** (or request changes). Any new push to the PR invalidates the previous pre-screen run.

### 5. Official CA Co-Signing (`official-signing`), Catalog Push, PR Closure & Live Sync

Only after explicit human maintainer review and clicking **Approve and deploy** in the GitHub Protected Environment **`official-signing`** does the `certify-and-sign` job execute:

1. **Anti-TOCTOU Guard & Re-Verification**: Before accessing any signing key, the workflow queries the live PR via GitHub API and immediately aborts if the PR was closed, converted to draft, or pushed to a new `head` commit after pre-screening. It then re-fetches the `.agt`, re-verifies byte-for-byte `expected_sha256` equality, and re-runs pinned `agt 1.0` (`agt verify`, `agt inspect`, and PR metadata match).
2. **Intermediate Co-Signing CA & Ephemeral Leaf Certificate**: Using the scoped **Intermediate Co-Signing CA (`CA:TRUE,pathlen:0`)** stored only in `official-signing` Environment Secrets (the top-level **Root CA signing key always stays offline**), the workflow generates a fresh, single-use Ed25519 leaf signing key and certificate carrying `SAN URI: urn:aegyce:publisher:<source_namespace>`, `digitalSignature`, and `codeSigning`.
3. **Co-Sign, Immediate Scrub & Full-Chain Offline Verification**: The workflow runs `agt sign --cert leaf.pem --key leaf.key --chain intermediate.pem`, immediately destroys the temporary key directory, applies the signed entry to `catalog.json` (and appends a new `publisher_namespace` to `trust/policy.json` if needed), and verifies the signed `.agt` offline via `agt verify --trust-dir ./trust` (asserting full chain `leaf -> intermediate -> trust/publishers.pem`, CRL check against `trust/revocations.pem`, and `certified_namespace = true`), followed by strict `scripts/validate_catalog.py` and the full unit test suite.
4. **Immutable Release, `main` Push, PR Closure & Immediate Website Sync**: The signed `.agt` and `.sha256` are published to an immutable GitHub Release (`cert-<agent_id>-v<version>`), the updated `catalog.json` (and `trust/policy.json` if changed) is committed and pushed to `main`, a completion summary with the Release link and signed `SHA-256` is posted on the PR before closing it automatically, and `sync-catalog.yml` is invoked directly via `workflow_call` to publish [the live catalog](https://marketplace.aegyce.com/catalog.json) together with `trust/publishers.pem`, `trust/revocations.pem` and `trust/policy.json` from the same commit. The workflow compares all four downloads byte for byte. (`workflow_dispatch` also remains available as a manual maintainer fallback.)

For a rebuild of the same version, follow the exact `release_tag` in [the catalog](../catalog.json). The tag may end in a hyphen and the first 12 lowercase hexadecimal digits of the signed archive’s SHA-256. Verify the full digest and signature before installing.

Users can then verify the certified package offline against this repository's `trust/` directory:

```bash
sha256sum -c my-agent-1.0.agt.sha256
agt verify --trust-dir trust/ my-agent-1.0.agt
```

## Public Trust Roots & Immediate Revocation

The [`trust/`](../trust/) directory publishes all verification material required for offline enforcement:

| File | Purpose |
| --- | --- |
| `trust/publishers.pem` | Public PEM X.509 root certificates of the Aegyce official publisher CA (whose signing key remains strictly offline). |
| `trust/revocations.pem` | PEM X.509 v2 Certificate Revocation Lists (CRLs) covering both the offline Root CA and active Intermediate Co-Signing CA. |
| `trust/policy.json` | Certified publisher namespaces (`certified`) and revoked public key SPKI SHA-256 digests (`revoked_keys`). |

If a certified package, partner key, or the Intermediate Co-Signing CA is ever compromised, maintainers immediately revoke it via `trust/revocations.pem` (CRL signed by the offline Root CA or Intermediate CA) and `trust/policy.json` (`revoked_keys`) without rotating the Root CA. Both Aegyce OS and `agt verify --trust-dir` enforce revocations offline and immediately refuse affected archives.

## Optional Advanced: Local Self-Signing & Enterprise Private CA

> **Important**: Self-signed certificates generated below are strictly for **local `agt sign`/`agt verify` testing** or **internal Enterprise Private CA deployments**. Self-signed certificates **never** grant Official Certified status in Aegyce Marketplace or on public Aegyce OS hosts.

To test signing locally or operate an internal Enterprise Private CA with OpenSSL 3.x Ed25519:

```bash
# 1. Create a local/internal Ed25519 root CA (keep ca.key strictly offline)
openssl genpkey -algorithm ED25519 -out ca.key
openssl req -x509 -new -key ca.key -out ca.pem -days 3650 \
  -subj "/CN=acme-publisher-ca" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"

# 2. Create a publisher Ed25519 signing key and CSR
openssl genpkey -algorithm ED25519 -out publisher.key
openssl req -new -key publisher.key -out publisher.csr -subj "/CN=acme-publisher"

# 3. Issue a code-signing certificate bound to your namespace SAN URI
cat > publisher.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=critical,codeSigning
subjectAltName=URI:urn:aegyce:publisher:acme
EOF
openssl x509 -req -in publisher.csr -CA ca.pem -CAkey ca.key -CAcreateserial \
  -out publisher.pem -days 365 -extfile publisher.ext

# 4. Prepare a local trust directory and sign/verify your package
mkdir -p trust && cp ca.pem trust/publishers.pem
agt sign my-agent-1.0.agt --cert publisher.pem --key publisher.key
agt verify --trust-dir ./trust my-agent-1.0.agt
```

- **Local testing**: Keep `ca.key` and `publisher.key` outside any Git repository or `.agt` source tree (`agt pack` rejects any embedded key files).
- **Enterprise Private CA**: Distribute only the public `ca.pem` root certificate to your organization's managed Aegyce OS hosts.
- **Verified Long-Term Partners (CSR Issuance)**: Approved long-term partners generate `publisher.key` and `publisher.csr` locally, keep `publisher.key` strictly on their own host, and submit only `publisher.csr` to receive a namespace-scoped (`urn:aegyce:publisher:<namespace>`) certificate issued by the Aegyce official CA.

## Related Guides

- [Back to Aegyce Marketplace](../README.md)
- [`.agt` Package Format & Verification](agt-format.md)
- [Using `.agt` Packages with Other AI Tools](using-agt-with-other-ai-tools.md)
