"""
src/pipeline/db_publication.py
---------------------------------
TD-35 Stage 2 scope B: immutable database publication with a git-ref
compare-and-swap (CAS) pointer.

THREE DISTINCT THINGS
  * the RELEASE (tag `db-latest`)            -- only a container for files;
  * a DATABASE ASSET `marketlens-<sha256>.db` -- immutable, content-addressed,
                                                never overwritten or deleted;
  * the LEDGER BRANCH `db-publication-ledger` -- the ONLY authority on which
                                                asset is the current database.
The legacy mutable asset `db-latest/marketlens.db` is never read or written
by this module, except by the explicit, operator-confirmed `bootstrap`.

PUBLICATION SEQUENCE (writer)
  1. resolve the pointer: fetch the ledger branch, validate the WHOLE chain,
     take the latest publication entry;
  2. download exactly that asset and verify its SHA-256;
     record (ledger commit, digest) in a state file;
  3. the job does its database work;
  4. SHA-256 of the complete resulting file;
  5. upload it as `marketlens-<sha256>.db` (an existing asset of that name
     is accepted only if its bytes hash to the same digest; never replaced);
  6. download it back and verify the digest;
  7. CAS: one new commit whose parent is EXACTLY the ledger commit read in
     step 1, pushed WITHOUT force. Git refuses a non-fast-forward update,
     so if anyone published in between, the push is rejected;
  8. success is reported only after the push succeeded AND the remote ref
     is our commit.
An upload alone is NOT a publication. A rejected CAS leaves an unreferenced
immutable asset behind (harmless) and the pointer unchanged. There is no
rebase and no retry with a new parent: a retry means a new job that starts
again at step 1 with the then-current database.

LEDGER FORMAT `db-publication-ledger-v1`
  File `ledger/db-publications.jsonl` on the ledger branch: one entry per
  line, each line the CANONICAL JSON of the entry (sort_keys, separators
  (",", ":"), ensure_ascii=False, UTF-8), "\\n"-terminated, nothing else.
  Common fields: schema, seq (0,1,2,... = line index), type,
  prev_entry_hash (null only for seq 0), recorded_at (UTC ISO-8601,
  non-decreasing), workflow, workflow_run, entry_hash.
  entry_hash = sha256 hex of the canonical JSON of the entry WITHOUT
  entry_hash.
  type "publication": parent_sha256 (null only for the bootstrap entry),
    new_sha256, asset (= marketlens-<new_sha256>.db), release_tag,
    size_bytes, bootstrap (true only for seq 0).
    parent_sha256 must equal the pointer at that point of the chain;
    a digest is never published twice; new != parent.
  type "verified_run": asset_sha256 (= the pointer at that point), stage
    ("populate_events"), run_id, staged_digest (populate-output-digest-v2),
    verified_at (= recorded_at; never backdated). Does NOT move the pointer.
  type "durability_revoked": asset_sha256 (= the pointer), stage, run_id,
    staged_digest, reason, revokes_entry_hash (an earlier verified_run of
    the same run and digest). Does NOT move the pointer.
  THE POINTER is the latest "publication" entry. An empty ledger has none,
  and readers fail closed on it.

ENCRYPTED PUBLICATION `db-publication-v2` (M09, A8; owner decision D3)
  The repository is public, so from M09 on the published asset is the
  database ENCRYPTED with AES-256-GCM (src/pipeline/db_encryption.py), named
  `marketlens-<plaintext sha256>.db.enc`. Its ledger entry is a publication
  with schema `db-publication-ledger-v2` (v2 is defined for publications
  only; verified_run / durability_revoked stay v1) and four more fields:
  format (= "db-publication-v2"), ciphertext_sha256 (download integrity),
  ciphertext_size_bytes (= size_bytes + 45 + 16) and key_id (a short hash
  prefix of the key, never the key). new_sha256 / parent_sha256 keep their
  meaning: the PLAINTEXT content identity, so a v1 parent chains to a v2 child.
  After the first v2 publication a v1 (plaintext) publication is refused
  (no downgrade). Publish and bootstrap REFUSE without a valid key: they
  never upload plaintext. Download of a v2 pointer checks, in order, the
  ciphertext digest, the authenticated decryption, the plaintext digest;
  a v1 pointer (the last plaintext asset, parent of the first encrypted
  publish) is still downloaded and verified as before. A research store
  (M09 D2) is refused by path and by its marker, before anything is read.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

SCHEMA = "db-publication-ledger-v1"
SCHEMA_V2 = "db-publication-ledger-v2"
SCHEMAS = (SCHEMA, SCHEMA_V2)
ENCRYPTED_FORMAT = "db-publication-v2"
ENCRYPTION_OVERHEAD = 45 + 16      # db_encryption.HEADER_BYTES + TAG_BYTES
STATE_SCHEMA = "db-publication-state-v1"
LEDGER_BRANCH = "db-publication-ledger"
LEDGER_PATH = "ledger/db-publications.jsonl"
RELEASE_TAG = "db-latest"
LEGACY_ASSET = "marketlens.db"
STAGE = "populate_events"
ASSET_PATTERN = re.compile(r"^marketlens-([0-9a-f]{64})\.db$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX32 = re.compile(r"^[0-9a-f]{32}$")
ENC_ASSET_PATTERN = re.compile(r"^marketlens-([0-9a-f]{64})\.db\.enc$")
STAGED_DIGEST_V2 = re.compile(r"^populate-output-digest-v2:sha256:[0-9a-f]{64}$")
BOT_NAME = "marketlens-publication"
BOT_EMAIL = "actions@github.com"

COMMON_FIELDS = frozenset({"schema", "seq", "type", "prev_entry_hash", "recorded_at", "workflow",
                           "workflow_run", "entry_hash"})
TYPE_FIELDS = {
    "publication": frozenset({"parent_sha256", "new_sha256", "asset", "release_tag", "size_bytes", "bootstrap"}),
    "verified_run": frozenset({"asset_sha256", "stage", "run_id", "staged_digest", "verified_at"}),
    "durability_revoked": frozenset({"asset_sha256", "stage", "run_id", "staged_digest", "reason",
                                     "revokes_entry_hash"}),
}
#: A v2 (encrypted) publication: the v1 publication fields plus the encryption record.
V2_PUBLICATION_FIELDS = TYPE_FIELDS["publication"] | frozenset({"format", "ciphertext_sha256",
                                                                 "ciphertext_size_bytes", "key_id"})

#: CLI exit codes
EXIT_OK, EXIT_FAILED, EXIT_USAGE, EXIT_FAIL_CLOSED, EXIT_CAS_REJECTED = 0, 1, 2, 3, 4


class PublicationError(Exception):
    """A refusal. `reason` is a short code; str() is the diagnostic."""

    exit_code = EXIT_FAIL_CLOSED

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class CasRejected(PublicationError):
    exit_code = EXIT_CAS_REJECTED


# ====================================================================== primitives

def canonical(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def asset_name(sha256: str, encrypted: bool = False) -> str:
    if not HEX64.match(sha256 or ""):
        raise PublicationError("bad_digest", f"not a SHA-256 hex digest: {sha256!r}")
    return f"marketlens-{sha256}.db.enc" if encrypted else f"marketlens-{sha256}.db"


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def compute_entry_hash(entry: Dict[str, Any]) -> str:
    body = {k: v for k, v in entry.items() if k != "entry_hash"}
    return hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()


def _parse_time(value: Any, what: str) -> datetime:
    if not isinstance(value, str):
        raise PublicationError("ledger_corrupt", f"{what} is not a timestamp")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise PublicationError("ledger_corrupt", f"{what} is not ISO-8601") from None
    if parsed.tzinfo is None or parsed.utcoffset().total_seconds() != 0:
        raise PublicationError("ledger_corrupt", f"{what} is not a UTC time")
    return parsed


HEX40 = re.compile(r"^[0-9a-f]{40}$")


def workflow_identity(env) -> str:
    """
    M04 (QB-203): the `workflow` a ledger entry records. It used to be the
    display name alone (GITHUB_WORKFLOW), which two files share (daily.yml and
    archive_articles.yml; monthly_backfill.yml and migrate_phase1.yml), and no
    code version was recorded. When the runner provides them, the file and ref
    (GITHUB_WORKFLOW_REF, without the owner/repository prefix) and the commit
    (GITHUB_SHA) are appended:

        MarketLens Daily Pipeline (.github/workflows/daily.yml@refs/heads/main, code <40-hex sha>)

    The ledger SCHEMA and field set are unchanged (the value is still one
    non-empty string), so every existing entry and every reader stays valid;
    without the variables the value is exactly the old display name.
    """
    name = (env.get("GITHUB_WORKFLOW") or "").strip()
    if not name:
        return ""
    parts = []
    ref = (env.get("GITHUB_WORKFLOW_REF") or "").strip()
    at = ref.find(".github/workflows/")
    if at >= 0:
        parts.append(ref[at:])
    sha = (env.get("GITHUB_SHA") or "").strip()
    if HEX40.match(sha):
        parts.append(f"code {sha}")
    return f"{name} ({', '.join(parts)})" if parts else name


@dataclass(frozen=True)
class Identity:
    workflow: str
    workflow_run: str

    @staticmethod
    def from_env(workflow: Optional[str] = None, workflow_run: Optional[str] = None) -> "Identity":
        wf = workflow or workflow_identity(os.environ)
        run = workflow_run or (f"{os.environ['GITHUB_RUN_ID']}.{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
                               if os.environ.get("GITHUB_RUN_ID") else "")
        if not wf or not run:
            raise PublicationError("identity_missing", "workflow and workflow run identity are required "
                                                       "(GITHUB_WORKFLOW / GITHUB_RUN_ID, or --workflow / "
                                                       "--workflow-run)")
        return Identity(wf, run)


# ====================================================================== ledger

@dataclass
class Ledger:
    entries: List[Dict[str, Any]] = field(default_factory=list)
    pointer: Optional[Dict[str, Any]] = None          # latest publication entry
    published: Dict[str, Dict[str, Any]] = field(default_factory=dict)       # sha -> entry
    verified: Dict[Tuple[str, str], Dict[str, Any]] = field(default_factory=dict)  # (run, digest) -> entry
    revoked: Dict[str, Dict[str, Any]] = field(default_factory=dict)          # verified entry_hash -> entry
    encrypted: bool = False                       # True once a v2 (encrypted) publication is admitted

    @property
    def head_hash(self) -> Optional[str]:
        return self.entries[-1]["entry_hash"] if self.entries else None

    def text(self) -> str:
        return "".join(canonical(e) + "\n" for e in self.entries)

    def active_verifications(self) -> List[Dict[str, Any]]:
        return [e for e in self.verified.values() if e["entry_hash"] not in self.revoked]


def _require(cond: bool, reason: str, detail: str) -> None:
    if not cond:
        raise PublicationError(reason, detail)


def _validate_entry(ledger: Ledger, entry: Any, seq: int) -> None:
    _require(isinstance(entry, dict), "ledger_corrupt", f"entry {seq} is not an object")
    schema = entry.get("schema")
    _require(schema in SCHEMAS, "unsupported_version",
             f"entry {seq} has schema {schema!r}; supported: {', '.join(SCHEMAS)}")
    kind = entry.get("type")
    _require(kind in TYPE_FIELDS, "ledger_corrupt", f"entry {seq} has unknown type {kind!r}")
    if schema == SCHEMA_V2:
        _require(kind == "publication", "ledger_corrupt", f"entry {seq}: schema {SCHEMA_V2} is for publications only")
        expected_fields = COMMON_FIELDS | V2_PUBLICATION_FIELDS
    else:
        expected_fields = COMMON_FIELDS | TYPE_FIELDS[kind]
    _require(set(entry) == expected_fields, "ledger_corrupt",
             f"entry {seq} ({kind}) has missing or unexpected fields")
    _require(entry["seq"] == seq and type(entry["seq"]) is int, "ledger_corrupt",
             f"entry {seq} has seq {entry['seq']!r} (ordering broken)")
    _require(isinstance(entry["entry_hash"], str) and HEX64.match(entry["entry_hash"]) is not None,
             "ledger_corrupt", f"entry {seq} has a malformed entry_hash")
    _require(entry["entry_hash"] == compute_entry_hash(entry), "ledger_corrupt",
             f"entry {seq} entry_hash does not match its content")
    _require(entry["prev_entry_hash"] == ledger.head_hash, "ledger_corrupt",
             f"entry {seq} breaks the hash chain (prev_entry_hash)")
    _require(all(e["entry_hash"] != entry["entry_hash"] for e in ledger.entries), "ledger_corrupt",
             f"entry {seq} duplicates an earlier entry")
    for name in ("workflow", "workflow_run"):
        _require(isinstance(entry[name], str) and entry[name] != "", "ledger_corrupt",
                 f"entry {seq} has no {name}")
    recorded = _parse_time(entry["recorded_at"], f"recorded_at of entry {seq}")
    if ledger.entries:
        _require(recorded >= _parse_time(ledger.entries[-1]["recorded_at"], "previous recorded_at"),
                 "ledger_corrupt", f"entry {seq} is recorded before its predecessor")

    if kind == "publication":
        new = entry["new_sha256"]
        _require(isinstance(new, str) and HEX64.match(new) is not None, "ledger_corrupt",
                 f"entry {seq} new_sha256 is malformed")
        if schema == SCHEMA_V2:
            _require(entry["asset"] == f"marketlens-{new}.db.enc", "ledger_corrupt",
                     f"entry {seq} asset name {entry['asset']!r} does not match new_sha256")
            _require(entry["format"] == ENCRYPTED_FORMAT, "ledger_corrupt", f"entry {seq} format is unexpected")
            _require(isinstance(entry["ciphertext_sha256"], str) and HEX64.match(entry["ciphertext_sha256"]) is not None,
                     "ledger_corrupt", f"entry {seq} ciphertext_sha256 is malformed")
            _require(isinstance(entry["key_id"], str) and HEX32.match(entry["key_id"]) is not None,
                     "ledger_corrupt", f"entry {seq} key_id is malformed")
            _require(type(entry["size_bytes"]) is int and type(entry["ciphertext_size_bytes"]) is int
                     and entry["ciphertext_size_bytes"] == entry["size_bytes"] + ENCRYPTION_OVERHEAD,
                     "ledger_corrupt", f"entry {seq} ciphertext_size_bytes does not match size_bytes")
        else:
            _require(entry["asset"] == f"marketlens-{new}.db", "ledger_corrupt",
                     f"entry {seq} asset name {entry['asset']!r} does not match new_sha256")
            _require(not ledger.encrypted, "ledger_corrupt",
                     f"entry {seq} is a plaintext publication after an encrypted one (downgrade refused)")
        _require(entry["release_tag"] == RELEASE_TAG, "ledger_corrupt", f"entry {seq} release_tag is unexpected")
        _require(type(entry["size_bytes"]) is int and entry["size_bytes"] > 0, "ledger_corrupt",
                 f"entry {seq} size_bytes is invalid")
        _require(new not in ledger.published, "ledger_corrupt",
                 f"entry {seq} republishes an already published digest (conflict)")
        if seq == 0:
            _require(entry["bootstrap"] is True and entry["parent_sha256"] is None, "ledger_corrupt",
                     "entry 0 must be the bootstrap publication (bootstrap true, parent null)")
        else:
            _require(entry["bootstrap"] is False, "ledger_corrupt", f"entry {seq} claims bootstrap after entry 0")
            _require(ledger.pointer is not None and entry["parent_sha256"] == ledger.pointer["new_sha256"],
                     "ledger_corrupt", f"entry {seq} parent_sha256 is not the pointer at that point")
            _require(new != entry["parent_sha256"], "ledger_corrupt", f"entry {seq} publishes its own parent")
        return

    _require(seq > 0 and ledger.pointer is not None, "ledger_corrupt",
             f"entry {seq} ({kind}) precedes any publication")
    _require(entry["asset_sha256"] == ledger.pointer["new_sha256"], "ledger_corrupt",
             f"entry {seq} ({kind}) is not about the pointer asset at that point")
    _require(entry["stage"] == STAGE, "ledger_corrupt", f"entry {seq} has unexpected stage")
    _require(isinstance(entry["run_id"], str) and entry["run_id"] != "", "ledger_corrupt",
             f"entry {seq} has no run_id")
    _require(isinstance(entry["staged_digest"], str) and STAGED_DIGEST_V2.match(entry["staged_digest"]) is not None,
             "ledger_corrupt", f"entry {seq} staged_digest is not a populate-output-digest-v2 digest")
    key = (entry["run_id"], entry["staged_digest"])
    if kind == "verified_run":
        _require(entry["verified_at"] == entry["recorded_at"], "ledger_corrupt",
                 f"entry {seq} verified_at differs from recorded_at (backdating)")
        _require(all(e["run_id"] != entry["run_id"] for e in ledger.verified.values()), "ledger_corrupt",
                 f"entry {seq} verifies run {entry['run_id']} a second time (duplicate or conflict)")
        ledger.verified[key] = entry
    else:
        target = ledger.verified.get(key)
        _require(target is not None and target["entry_hash"] == entry["revokes_entry_hash"], "ledger_corrupt",
                 f"entry {seq} revokes no earlier verification of this run and digest")
        _require(entry["revokes_entry_hash"] not in ledger.revoked, "ledger_corrupt",
                 f"entry {seq} revokes an already revoked verification")
        _require(isinstance(entry["reason"], str) and entry["reason"] != "", "ledger_corrupt",
                 f"entry {seq} has no reason")
        ledger.revoked[entry["revokes_entry_hash"]] = entry


def _admit(ledger: Ledger, entry: Dict[str, Any]) -> None:
    seq = len(ledger.entries)
    _validate_entry(ledger, entry, seq)
    ledger.entries.append(entry)
    if entry["type"] == "publication":
        ledger.pointer = entry
        ledger.published[entry["new_sha256"]] = entry
        if entry["schema"] == SCHEMA_V2:
            ledger.encrypted = True


def parse_ledger(text: Optional[str]) -> Ledger:
    """Validate the WHOLE chain. Any defect raises PublicationError (fail closed)."""
    if text is None:
        raise PublicationError("ledger_missing", f"{LEDGER_PATH} is absent from the ledger branch")
    ledger = Ledger()
    if text == "":
        return ledger
    _require(text.endswith("\n"), "ledger_corrupt", "the ledger does not end with a newline")
    for seq, line in enumerate(text[:-1].split("\n")):
        try:
            entry = json.loads(line)
        except ValueError:
            raise PublicationError("ledger_corrupt", f"line {seq} is not valid JSON") from None
        _admit(ledger, entry)
        _require(line == canonical(entry), "ledger_corrupt", f"line {seq} is not in canonical form")
    return ledger


def new_entry(ledger: Ledger, kind: str, identity: Identity, recorded_at: Optional[str] = None,
              schema: str = SCHEMA, **fields: Any) -> Dict[str, Any]:
    """Build the next entry (seq, chain link, hash) and admit it into `ledger` (validated)."""
    entry = {"schema": schema, "seq": len(ledger.entries), "type": kind, "prev_entry_hash": ledger.head_hash,
             "recorded_at": recorded_at or now_utc(), "workflow": identity.workflow,
             "workflow_run": identity.workflow_run, **fields}
    entry["entry_hash"] = compute_entry_hash(entry)
    _admit(ledger, entry)
    return entry


# ====================================================================== git ledger branch (CAS)

GitRunner = Callable[..., subprocess.CompletedProcess]


class GitLedger:
    """The ledger branch on `remote`, operated with plumbing only (the work tree is never touched)."""

    def __init__(self, repo_dir: str, remote: str = "origin", branch: str = LEDGER_BRANCH,
                 runner: GitRunner = subprocess.run):
        self.repo_dir, self.remote, self.branch, self._run = repo_dir, remote, branch, runner
        self.ref = f"refs/heads/{branch}"
        self.local_ref = f"refs/db-publication/{branch}"

    def git(self, *args: str, input_text: Optional[str] = None, check: bool = True,
            env: Optional[Dict[str, str]] = None) -> subprocess.CompletedProcess:
        # BINARY pipes: text mode would translate "\n" to "\r\n" on Windows,
        # corrupting tree entry names and the ledger bytes being hashed.
        raw = self._run(["git", "-C", self.repo_dir, *args],
                        input=input_text.encode("utf-8") if input_text is not None else None,
                        capture_output=True, env={**os.environ, **(env or {})})
        result = subprocess.CompletedProcess(raw.args, raw.returncode,
                                             raw.stdout.decode("utf-8") if raw.stdout is not None else "",
                                             raw.stderr.decode("utf-8", "replace") if raw.stderr is not None else "")
        if check and result.returncode != 0:
            raise PublicationError("git_failed", f"git {' '.join(args[:2])}: {result.stderr.strip()[:400]}")
        return result

    def remote_head(self) -> Optional[str]:
        result = self.git("ls-remote", "--exit-code", self.remote, self.ref, check=False)
        if result.returncode == 2:
            return None
        if result.returncode != 0:
            raise PublicationError("git_failed", f"ls-remote: {result.stderr.strip()[:400]}")
        return result.stdout.split()[0]

    def fetch(self) -> Tuple[Optional[str], Optional[str]]:
        """(commit, ledger text) of the remote branch head; (None, None) if the branch does not exist."""
        if self.remote_head() is None:
            return None, None
        self.git("fetch", "--no-tags", "--quiet", self.remote, f"+{self.ref}:{self.local_ref}")
        commit = self.git("rev-parse", "--verify", f"{self.local_ref}^{{commit}}").stdout.strip()
        return commit, self.read(commit)

    def read(self, commit: str) -> Optional[str]:
        result = self.git("cat-file", "blob", f"{commit}:{LEDGER_PATH}", check=False)
        return result.stdout if result.returncode == 0 else None

    def commit(self, parent: Optional[str], text: str, message: str) -> str:
        blob = self.git("hash-object", "-w", "--stdin", input_text=text).stdout.strip()
        sub = self.git("mktree", input_text=f"100644 blob {blob}\t{os.path.basename(LEDGER_PATH)}\n").stdout.strip()
        root = self.git("mktree", input_text=f"040000 tree {sub}\t{os.path.dirname(LEDGER_PATH)}\n").stdout.strip()
        env = {"GIT_AUTHOR_NAME": BOT_NAME, "GIT_AUTHOR_EMAIL": BOT_EMAIL,
               "GIT_COMMITTER_NAME": BOT_NAME, "GIT_COMMITTER_EMAIL": BOT_EMAIL}
        args = ["commit-tree", root, "-m", message] + (["-p", parent] if parent else [])
        return self.git(*args, env=env).stdout.strip()

    def contains(self, commit: str) -> bool:
        """True when the REMOTE branch contains `commit`: it is the head, or an ancestor of the head."""
        head = self.remote_head()
        if head is None:
            return False
        if head == commit:
            return True
        self.git("fetch", "--no-tags", "--quiet", self.remote, f"+{self.ref}:{self.local_ref}")
        return self.git("merge-base", "--is-ancestor", commit, self.local_ref, check=False).returncode == 0

    def push(self, commit: str, parent: Optional[str] = None, attempts: int = 3) -> None:
        """
        Non-force push of `commit`, whose parent is `parent` (None when the
        push creates the branch). Every outcome is decided from what the
        REMOTE shows afterwards, never from the push's exit code alone:

          accepted                        -> returns. The remote branch CONTAINS
              `commit`: it is the head, or an ancestor of a head someone else
              pushed on top of it afterwards (that later push is theirs, and
              does not un-publish ours).
          rejected, remote head moved     -> CasRejected (exit 4): another
              writer advanced the branch. NEVER retried.
          rejected, head still == parent  -> PublicationError `push_refused`
              (exit 3): the remote REFUSED an update that was a plain
              fast-forward -- permissions, a branch rule, a hook. Not a lost
              race; a new job will fail the same way until the refusal is
              removed, so it must not be reported as one.
          transport failure               -> the IDENTICAL push is re-sent (it
              can still only succeed as a fast-forward of the same parent). If
              every attempt fails, the remote is consulted once more: a push
              that landed although its response was lost is ACCEPTED.
        """
        last = ""
        for _ in range(attempts):
            result = self.git("push", "--porcelain", self.remote, f"{commit}:{self.ref}", check=False)
            if result.returncode == 0:
                break
            output = (result.stdout + result.stderr).strip()[:400]
            if re.search(r"^!\s", result.stdout, re.M) or "[rejected]" in output or "[remote rejected]" in output \
                    or "non-fast-forward" in output or "fetch first" in output:
                head = self.remote_head()
                if head == parent:
                    raise PublicationError(
                        "push_refused",
                        f"NOT PUBLISHED. The remote refused the update although branch {self.branch} did not "
                        f"move (head is still {head}). This is not a lost race: check that this job may push "
                        f"to the branch (token permission, branch rules, hooks). Remote said: {output}")
                raise CasRejected("cas_rejected", f"the ledger branch moved to {head}; push rejected: {output}")
            last = output
        else:
            if self.contains(commit):
                return                      # it landed; only the response was lost
            raise PublicationError("push_failed", f"push failed after {attempts} attempts: {last}")
        if not self.contains(commit):
            raise CasRejected("cas_rejected", f"after an accepted push the remote branch {self.remote_head()} "
                                              f"does not contain {commit}")


# ====================================================================== asset stores

class AssetStore:
    """Where immutable database assets live. Implementations never overwrite or delete."""

    retry_delay = 0.0          # seconds between download attempts (transport errors only)

    def exists(self, name: str) -> bool:
        raise NotImplementedError

    def download(self, name: str, dest: str) -> None:
        raise NotImplementedError

    def upload(self, path: str, name: str) -> None:
        raise NotImplementedError


class LocalDirStore(AssetStore):
    """A directory standing in for the release (tests, local demonstration). Refuses to overwrite."""

    def __init__(self, directory: str):
        self.directory = directory
        os.makedirs(directory, exist_ok=True)

    def exists(self, name: str) -> bool:
        return os.path.isfile(os.path.join(self.directory, name))

    def download(self, name: str, dest: str) -> None:
        source = os.path.join(self.directory, name)
        if not os.path.isfile(source):
            raise PublicationError("asset_missing", f"asset {name} does not exist")
        shutil.copyfile(source, dest)

    def upload(self, path: str, name: str) -> None:
        target = os.path.join(self.directory, name)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL)        # fails if it exists
        with os.fdopen(fd, "wb") as out, open(path, "rb") as src:
            shutil.copyfileobj(src, out)


class GhReleaseStore(AssetStore):
    """
    Assets of the GitHub release `tag`, through the `gh` CLI. Upload is
    WITHOUT --clobber (which deletes before uploading). What `gh` does when
    the name already exists without --clobber is not documented, so the
    publisher checks existence itself and verifies bytes instead of relying on it.
    """

    retry_delay = 10.0

    def __init__(self, repo: str, tag: str = RELEASE_TAG, runner: GitRunner = subprocess.run):
        if not repo:
            raise PublicationError("repo_missing", "the GitHub repository (owner/name) is required")
        self.repo, self.tag, self._run = repo, tag, runner

    def gh(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        result = self._run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
        if check and result.returncode != 0:
            raise PublicationError("release_failed", f"gh {' '.join(args[:2])}: {result.stderr.strip()[:400]}")
        return result

    def exists(self, name: str) -> bool:
        names = self.gh("release", "view", self.tag, "--repo", self.repo, "--json", "assets",
                        "--jq", ".assets[].name").stdout.split()
        return name in names

    def download(self, name: str, dest: str) -> None:
        with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(dest))) as tmp:
            result = self.gh("release", "download", self.tag, "--repo", self.repo, "--pattern", name,
                             "--dir", tmp, check=False)
            got = os.path.join(tmp, name)
            if result.returncode != 0 or not os.path.isfile(got):
                raise PublicationError("asset_missing", f"asset {name} could not be downloaded: "
                                                        f"{result.stderr.strip()[:300]}")
            shutil.move(got, dest)

    def upload(self, path: str, name: str) -> None:
        with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(path))) as tmp:
            named = os.path.join(tmp, name)
            try:
                os.link(path, named)
            except OSError:
                shutil.copyfile(path, named)
            self.gh("release", "upload", self.tag, named, "--repo", self.repo)


# ====================================================================== state file

def write_state(path: str, state: Dict[str, Any]) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(canonical(state))
    os.replace(tmp, path)


def read_state(path: str) -> Dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as handle:
            state = json.load(handle)
    except (OSError, ValueError):
        raise PublicationError("state_invalid", f"no readable publication state at {path}: the database was "
                                                f"not obtained through a verified download") from None
    _require(isinstance(state, dict) and state.get("schema") == STATE_SCHEMA
             and HEX64.match(str(state.get("sha256", ""))) is not None and isinstance(state.get("ledger_commit"), str),
             "state_invalid", f"publication state at {path} is malformed")
    state.setdefault("pending", [])
    return state


# ====================================================================== operations

@dataclass
class Resolved:
    commit: str
    ledger: Ledger

    @property
    def sha256(self) -> str:
        return self.ledger.pointer["new_sha256"]

    @property
    def asset(self) -> str:
        return self.ledger.pointer["asset"]

    @property
    def encrypted(self) -> bool:
        return self.ledger.pointer["schema"] == SCHEMA_V2


def resolve(git: GitLedger) -> Resolved:
    """Fetch, validate the whole chain, return the pointer. Fails closed; never falls back."""
    commit, text = git.fetch()
    if commit is None:
        raise PublicationError("ledger_missing", f"branch {git.branch} does not exist on {git.remote}; "
                                                 f"no fallback to the legacy {RELEASE_TAG}/{LEGACY_ASSET}")
    ledger = parse_ledger(text)
    if ledger.pointer is None:
        raise PublicationError("no_publication", "the ledger contains no publication entry")
    return Resolved(commit, ledger)


def _download_verified(store: AssetStore, name: str, sha256: str, dest: str, attempts: int = 3) -> None:
    """Download `name` to `dest` atomically, only if its SHA-256 is exactly `sha256`."""
    directory = os.path.dirname(os.path.abspath(dest)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".download-", dir=directory)
    os.close(fd)
    try:
        for attempt in range(attempts):
            try:
                store.download(name, tmp)
                break
            except PublicationError:
                if attempt == attempts - 1:
                    raise
                time.sleep(store.retry_delay * (attempt + 1))
        actual = sha256_file(tmp)
        if actual != sha256:
            raise PublicationError("digest_mismatch", f"asset {name} has SHA-256 {actual}, expected {sha256}")
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _encryption():
    from src.pipeline import db_encryption       # deferred: the cryptography package is needed only here
    return db_encryption


def _default_key():
    """The key from the environment (`DB_ENCRYPTION_KEY`); tests replace this function."""
    return _encryption().load_key()


def _resolve_key(key):
    enc = _encryption()
    try:
        return key if key is not None else _default_key()
    except enc.EncryptionError as exc:
        raise PublicationError(exc.reason, exc.detail) from None


def refuse_research_store(path: str) -> None:
    """M09 (D2): a research store is never published -- by path, or by its marker (byte scan, never opened)."""
    from src.research_store import location as research_location
    if research_location.is_research_store_path(path):
        raise PublicationError("research_store_refused", "a path under _research_store is never published")
    if os.path.isfile(path) and research_location.carries_research_store_marker(path):
        raise PublicationError("research_store_refused", "the file carries the research-store marker; never published")


def _fetch_with_retries(store: AssetStore, name: str, dest: str, attempts: int = 3) -> None:
    for attempt in range(attempts):
        try:
            store.download(name, dest)
            return
        except PublicationError:
            if attempt == attempts - 1:
                raise
            time.sleep(store.retry_delay * (attempt + 1))


def _download_encrypted(store: AssetStore, entry: Dict[str, Any], key, dest: str) -> None:
    """
    A v2 asset to `dest`, atomically, only if (1) its ciphertext SHA-256 is the
    recorded one, (2) it decrypts and authenticates under `key` with the recorded
    key id, and (3) the plaintext SHA-256 is new_sha256. Any failure: nothing at dest.
    """
    enc = _encryption()
    directory = os.path.dirname(os.path.abspath(dest)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp_cipher = tempfile.mkstemp(prefix=".download-enc-", dir=directory)
    os.close(fd)
    fd, tmp_plain = tempfile.mkstemp(prefix=".download-plain-", dir=directory)
    os.close(fd)
    try:
        _fetch_with_retries(store, entry["asset"], tmp_cipher)
        actual = sha256_file(tmp_cipher)
        if actual != entry["ciphertext_sha256"]:
            raise PublicationError("digest_mismatch", f"asset {entry['asset']} has ciphertext SHA-256 {actual}, "
                                                      f"expected {entry['ciphertext_sha256']}")
        try:
            plain = enc.decrypt_file(tmp_cipher, tmp_plain, key, expected_key_id=entry["key_id"])
        except enc.EncryptionError as exc:
            raise PublicationError(exc.reason, f"asset {entry['asset']}: {exc.detail}") from None
        if plain["plaintext_sha256"] != entry["new_sha256"]:
            raise PublicationError("digest_mismatch", f"asset {entry['asset']} decrypts to SHA-256 "
                                                      f"{plain['plaintext_sha256']}, expected {entry['new_sha256']}")
        os.replace(tmp_plain, dest)
    finally:
        for path in (tmp_cipher, tmp_plain):
            if os.path.exists(path):
                os.remove(path)


def download(git: GitLedger, store: AssetStore, dest: str, state_path: Optional[str], key=None) -> Dict[str, Any]:
    resolved = resolve(git)
    if resolved.encrypted:
        _download_encrypted(store, resolved.ledger.pointer, _resolve_key(key), dest)
    else:
        _download_verified(store, resolved.asset, resolved.sha256, dest)
    state = {"schema": STATE_SCHEMA, "ledger_commit": resolved.commit,
             "pointer_entry_hash": resolved.ledger.pointer["entry_hash"], "sha256": resolved.sha256,
             "asset": resolved.asset, "downloaded_at": now_utc(), "pending": []}
    if state_path:
        write_state(state_path, state)
    return state


def ensure_encrypted_asset(store: AssetStore, path: str, sha256: str, key, work_dir: str) -> Dict[str, Any]:
    """
    Encrypt `path` (plaintext SHA-256 `sha256`) and upload it as
    `marketlens-<sha256>.db.enc`, or accept an existing asset of that name; then
    download it back and prove it: it must decrypt and authenticate under `key`
    to exactly `sha256`. Assets are immutable: an existing name is never replaced;
    one that does not prove out is an `asset_conflict`. Plaintext is never uploaded.
    Returns the encryption record for the ledger entry.
    """
    enc = _encryption()
    name = asset_name(sha256, encrypted=True)
    local = os.path.join(work_dir, f".encrypt-{sha256[:16]}.db.enc")
    back = os.path.join(work_dir, f".verify-{sha256[:16]}.db.enc")
    plain = os.path.join(work_dir, f".verify-{sha256[:16]}.db")
    try:
        if not store.exists(name):
            try:
                info = enc.encrypt_file(path, local, key)
                _require(info["plaintext_sha256"] == sha256, "source_changed",
                         "the database changed between hashing and encryption")
                check = enc.decrypt_file(local, plain, key)            # self-check before anything leaves
                _require(check["plaintext_sha256"] == sha256, "encryption_failed",
                         "the encrypted container does not decrypt to the database")
            except enc.EncryptionError as exc:
                raise PublicationError(exc.reason, exc.detail) from None
            finally:
                if os.path.exists(plain):
                    os.remove(plain)
            try:
                store.upload(local, name)
            except (PublicationError, OSError) as exc:
                if not store.exists(name):
                    raise PublicationError("upload_failed", f"asset {name} could not be uploaded: {exc}") from exc
        try:
            _fetch_with_retries(store, name, back)
        except PublicationError as exc:
            raise PublicationError(exc.reason, f"asset {name} could not be read back: {exc.detail}") from exc
        cipher_sha = sha256_file(back)
        try:
            header = enc.read_header(back)
            proof = enc.decrypt_file(back, plain, key)
        except enc.EncryptionError as exc:
            raise PublicationError("asset_conflict", f"asset {name} does not decrypt under this key: {exc.detail}") from None
        if proof["plaintext_sha256"] != sha256:
            raise PublicationError("asset_conflict", f"asset {name} does not hold the expected bytes")
        return {"asset": name, "ciphertext_sha256": cipher_sha, "ciphertext_size_bytes": os.path.getsize(back),
                "key_id": header["key_id"], "format": ENCRYPTED_FORMAT}
    finally:
        for leftover in (local, back, plain):
            if os.path.exists(leftover):
                os.remove(leftover)


def _base_ledger(git: GitLedger, state: Dict[str, Any]) -> Ledger:
    """The ledger exactly as of the commit the database was downloaded at."""
    ledger = parse_ledger(git.read(state["ledger_commit"]))
    _require(ledger.pointer is not None and ledger.pointer["new_sha256"] == state["sha256"]
             and ledger.pointer["entry_hash"] == state.get("pointer_entry_hash"),
             "state_invalid", "the publication state does not match the ledger it was recorded from")
    return ledger


def publish(git: GitLedger, store: AssetStore, db_path: str, state_path: str, identity: Identity,
            key=None) -> Dict[str, Any]:
    """
    Steps 4-8. Returns {"status": "published"|"unchanged", ...}; raises on any failure (never success).
    M09: refuses a research store, and refuses without a valid encryption key BEFORE anything else
    (`key`, or `DB_ENCRYPTION_KEY`): the database is published only as a db-publication-v2 asset.
    """
    refuse_research_store(db_path)
    key = _resolve_key(key)
    state = read_state(state_path)
    sha = sha256_file(db_path)
    if sha == state["sha256"] and not state["pending"]:
        return {"status": "unchanged", "sha256": sha, "ledger_commit": state["ledger_commit"]}
    ledger = _base_ledger(git, state)
    _check_durability_evidence(db_path, state, ledger)     # B-4: before any upload or push
    events_only = sha == state["sha256"]          # e.g. only a revocation found, database untouched
    record = None if events_only else ensure_encrypted_asset(store, db_path, sha, key,
                                                            os.path.dirname(os.path.abspath(db_path)))
    name = record["asset"] if record else None
    for pending in state["pending"]:
        fields = {k: v for k, v in pending.items() if k not in ("type", "recorded_at")}
        new_entry(ledger, pending["type"], identity, recorded_at=pending["recorded_at"], **fields)
    entry = None if events_only else new_entry(
        ledger, "publication", identity, schema=SCHEMA_V2, parent_sha256=state["sha256"], new_sha256=sha,
        asset=name, release_tag=RELEASE_TAG, size_bytes=os.path.getsize(db_path), bootstrap=False,
        format=record["format"], ciphertext_sha256=record["ciphertext_sha256"],
        ciphertext_size_bytes=record["ciphertext_size_bytes"], key_id=record["key_id"])
    parse_ledger(ledger.text())                                       # self-check of what is pushed
    commit = git.commit(state["ledger_commit"], ledger.text(),
                        (f"record {len(state['pending'])} verification event(s), pointer unchanged"
                         if events_only else f"publish {sha[:12]} (parent {state['sha256'][:12]})")
                        + f" by {identity.workflow} {identity.workflow_run}")
    try:
        git.push(commit, state["ledger_commit"])
    except CasRejected as exc:
        current = _current_pointer(git)
        raise CasRejected("cas_rejected",
                          f"NOT PUBLISHED{' (verification events not recorded)' if events_only else ''}. Parent {state['sha256']} (downloaded at ledger {state['ledger_commit']}) "
                          f"is no longer the head: current pointer {current}. Asset {name or '-'} stays unreferenced. "
                          f"No retry, rebase or force: start a new job from the current database. ({exc.detail})"
                          ) from exc
    if events_only:
        state.update(ledger_commit=commit, pending=[])
        write_state(state_path, state)
        return {"status": "events_recorded", "sha256": sha, "ledger_commit": commit}
    state.update(ledger_commit=commit, pointer_entry_hash=entry["entry_hash"], sha256=sha, asset=name, pending=[])
    write_state(state_path, state)
    return {"status": "published", "sha256": sha, "parent_sha256": entry["parent_sha256"], "asset": name,
            "ledger_commit": commit, "entry_hash": entry["entry_hash"]}


def _current_pointer(git: GitLedger) -> str:
    try:
        return resolve(git).sha256
    except PublicationError as exc:
        return f"unresolvable ({exc.reason})"


def bootstrap(git: GitLedger, store: AssetStore, db_path: str, expected_sha256: str, identity: Identity,
              key=None) -> Dict:
    """
    Operator-controlled, one-time initialization: create the ledger branch with
    the bootstrap publication of `db_path`. Refuses if the branch exists.
    Two concurrent bootstraps cannot both succeed: each pushes a root commit;
    the second is not a fast-forward of the first and is rejected.
    M09: encrypted (db-publication-v2) or refused, like publish.
    """
    refuse_research_store(db_path)
    key = _resolve_key(key)
    _require(HEX64.match(expected_sha256 or "") is not None, "bad_digest", "expected SHA-256 is malformed")
    if git.remote_head() is not None:
        raise PublicationError("bootstrap_unavailable", f"branch {git.branch} already exists; bootstrap refused")
    sha = sha256_file(db_path)
    _require(sha == expected_sha256, "digest_mismatch",
             f"database SHA-256 {sha} is not the operator-confirmed {expected_sha256}")
    record = ensure_encrypted_asset(store, db_path, sha, key, os.path.dirname(os.path.abspath(db_path)))
    name = record["asset"]
    ledger = Ledger()
    entry = new_entry(ledger, "publication", identity, schema=SCHEMA_V2, parent_sha256=None, new_sha256=sha,
                      asset=name, release_tag=RELEASE_TAG, size_bytes=os.path.getsize(db_path), bootstrap=True,
                      format=record["format"], ciphertext_sha256=record["ciphertext_sha256"],
                      ciphertext_size_bytes=record["ciphertext_size_bytes"], key_id=record["key_id"])
    commit = git.commit(None, ledger.text(), f"bootstrap {sha[:12]} by {identity.workflow} {identity.workflow_run}")
    git.push(commit, None)
    return {"status": "bootstrapped", "sha256": sha, "asset": name, "ledger_commit": commit,
            "entry_hash": entry["entry_hash"]}


# ====================================================================== durability (Stage 2 integration)

def verify_durability(git: GitLedger, db_path: str, state_path: str, verifier: Identity) -> Dict[str, Any]:
    """
    Run right after a verified download, BEFORE any other write. Only then is
    the database provably the published asset with no write since -- the
    precondition `run_ledger.verify_prior_durability` requires.

      * the file must still hash to the downloaded pointer digest;
      * every UNREVOKED verified_run in the ledger is checked against this
        database: its run row and staged digest must still be present. If not,
        a `durability_revoked` event is queued (the Git ledger is the surviving
        evidence: the database cannot record the loss of rows it lacks);
      * the latest staged populate run is verified with the Stage 2 rule
        (`run_ledger._verify_durability`, the body of `verify_prior_durability`),
        only if its manifest is populate-manifest-v2. A NEW transition to
        `durable` queues a `verified_run` event whose verified_at IS the run's
        durable_at (now; never backdated). A revocation of a ledger-verified run
        queues `durability_revoked`.

    B-4 ORDERING (evidence before state). The Stage 2 rule runs inside a
    transaction THIS function holds. Its database change (durable /
    durability_revoked / orphaned) is committed only AFTER every queued event
    has been admitted against the ledger and the pending events have been
    written to the state file. Any failure before that commit rolls the
    database back: no new durable state exists without saved evidence. If the
    commit itself fails, the just-saved events are withdrawn from the state
    file; should even that fail, `publish` refuses (its evidence check finds
    a pending verified_run with no matching durable row). A process killed
    after the commit leaves both the durable row and its saved event -- they
    are then published together or not at all.

    Queued events are recorded by `publish`, in the same CAS commit as the
    publication of this (now modified) database. Verification events never
    move the pointer. SQLite and Git are NOT one distributed transaction: the
    guarantee is ordering plus the publish-time check, not atomicity.
    """
    from src.pipeline import run_ledger       # deferred: the transport commands need only the stdlib

    state = read_state(state_path)
    _require(sha256_file(db_path) == state["sha256"], "db_changed_since_download",
             "the database changed after its verified download; durability cannot be asserted")
    ledger = _base_ledger(git, state)
    pending: List[Dict[str, Any]] = []
    outcome: Dict[str, Any] = {"checked_verifications": 0, "revoked": [], "latest": None}
    previous_state = json.loads(canonical(state))
    conn = sqlite3.connect(db_path)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        has_ledger = {"pipeline_runs", "pipeline_run_staging"} <= tables
        for verification in ledger.active_verifications():
            outcome["checked_verifications"] += 1
            row = None
            if has_ledger:
                row = conn.execute("SELECT s.output_digest FROM pipeline_runs r JOIN pipeline_run_staging s "
                                   "ON s.run_id = r.run_id WHERE r.run_id = ?",
                                   (verification["run_id"],)).fetchone()
            if row is None or row[0] != verification["staged_digest"]:
                reason = ("run or its staging row is absent from the published database" if row is None
                          else "the run's staged digest differs in the published database")
                pending.append(_revocation(verification, state["sha256"], reason))
                outcome["revoked"].append(verification["run_id"])
        latest, why_not = None, "no run ledger in this database"
        if has_ledger:
            latest, why_not = _latest_staged_run(conn)
        if latest is None:
            outcome["latest"] = why_not
        elif latest[2] != run_ledger.MANIFEST_RECIPE_V2:
            outcome["latest"] = f"run {latest[0]} not eligible ({latest[2]})"
        else:
            run_ledger._begin_own_transaction(conn, "durability verification")     # held until evidence is saved
            result = run_ledger._verify_durability(conn, STAGE, f"{verifier.workflow}:{verifier.workflow_run}")
            if result.get("verified") != latest[0]:
                raise PublicationError("durability_selection_mismatch",
                                       f"the Stage 2 rule verified run {result.get('verified')} but the latest "
                                       f"committed run is {latest[0]}; nothing is marked durable")
            outcome["latest"] = f"run {latest[0]}: {result['result']}"
            run_id = latest[0]
            digest, durable_at = conn.execute(
                "SELECT s.output_digest, r.durable_at FROM pipeline_runs r JOIN pipeline_run_staging s "
                "ON s.run_id = r.run_id WHERE r.run_id = ?", (run_id,)).fetchone()
            known = ledger.verified.get((run_id, digest))
            if result["result"] == "durable" and known is None:
                pending.append({"type": "verified_run", "recorded_at": durable_at, "asset_sha256": state["sha256"],
                                "stage": STAGE, "run_id": run_id, "staged_digest": digest, "verified_at": durable_at})
            elif result["result"] in ("durability_revoked", "orphaned") and known is not None \
                    and known["entry_hash"] not in ledger.revoked \
                    and all(p.get("revokes_entry_hash") != known["entry_hash"] for p in pending):
                pending.append(_revocation(known, state["sha256"], f"re-verification failed: {result['result']}"))
                outcome["revoked"].append(run_id)
        # Evidence first: every queued event must be admissible, and the
        # events are saved, BEFORE the database change is committed.
        trial = parse_ledger(ledger.text())
        for p in pending:
            new_entry(trial, p["type"], verifier, recorded_at=p["recorded_at"],
                      **{k: v for k, v in p.items() if k not in ("type", "recorded_at")})
        state["pending"] = state["pending"] + pending
        write_state(state_path, state)
        try:
            if conn.in_transaction:
                conn.commit()
        except BaseException:
            write_state(state_path, previous_state)      # withdraw the evidence of a change that did not commit
            raise
    except BaseException:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()
    outcome["queued"] = [p["type"] for p in pending]
    return outcome


def _check_durability_evidence(db_path: str, state: Dict[str, Any], ledger: Ledger) -> None:
    """
    B-4 publish-time invariant, independent of how the database got here:
      * every `durable` run whose durable_at is at or after this job's
        download (a NEW durable transition) must carry its evidence -- a pending
        verified_run, or one already in the ledger -- with the same run, the
        same staged digest and verified_at == durable_at;
      * every pending verified_run must match a `durable` row exactly.
    Otherwise nothing is uploaded or pushed (`durability_evidence_missing` /
    `durability_evidence_mismatch`).
    """
    pending = [p for p in state["pending"] if p["type"] == "verified_run"]
    downloaded_at = _parse_time(state.get("downloaded_at"), "downloaded_at of the publication state")
    conn = sqlite3.connect(f"file:{os.path.abspath(db_path)}?mode=ro", uri=True)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        rows = {}
        if {"pipeline_runs", "pipeline_run_staging"} <= tables:
            rows = {r[0]: (r[1], r[2]) for r in conn.execute(
                "SELECT r.run_id, r.durable_at, s.output_digest FROM pipeline_runs r "
                "JOIN pipeline_run_staging s ON s.run_id = r.run_id WHERE r.state = 'durable'")}
    finally:
        conn.close()
    evidence = {(p["run_id"], p["staged_digest"], p["verified_at"]) for p in pending}
    evidence |= {(e["run_id"], e["staged_digest"], e["verified_at"]) for e in ledger.verified.values()}
    for run_id, (durable_at, digest) in rows.items():
        try:
            new = durable_at is None or _parse_time(durable_at, "durable_at") >= downloaded_at
        except PublicationError:
            new = True
        if new and (run_id, digest, durable_at) not in evidence:
            raise PublicationError("durability_evidence_missing",
                                   f"run {run_id} became durable in this job (durable_at {durable_at}) without a "
                                   f"matching verified_run; refusing to publish a durable state the publication "
                                   f"ledger would not record")
    for p in pending:
        if rows.get(p["run_id"]) != (p["verified_at"], p["staged_digest"]):
            raise PublicationError("durability_evidence_mismatch",
                                   f"pending verified_run for run {p['run_id']} has no matching durable row in the "
                                   f"database; refusing to record evidence of a state that was not committed")


def _latest_staged_run(conn: sqlite3.Connection) -> Tuple[Optional[tuple], str]:
    """
    The latest populate run that committed output, as (run_id, state,
    manifest_recipe), chosen with the SAME ordering rule the fusion input
    gate applies, so durability is asserted about the run fusion would
    consume and about no other: the staged run with the greatest staging
    rowid (commit order) must also be the UNIQUE latest by started_at.
    A tie, a disagreement or an unreadable started_at returns (None, reason):
    order is then ambiguous and durability is asserted for nothing.
    """
    rows = conn.execute("SELECT s.rowid, r.run_id, r.state, s.manifest_recipe, r.started_at FROM pipeline_runs r "
                        "JOIN pipeline_run_staging s ON s.run_id = r.run_id WHERE r.stage = ?", (STAGE,)).fetchall()
    if not rows:
        return None, "no staged populate run"
    try:
        started = {row[1]: _parse_time(row[4], f"started_at of run {row[1]}") for row in rows}
    except PublicationError:
        return None, "a staged populate run has an unreadable started_at; durability not asserted"
    by_commit = max(rows, key=lambda row: row[0])
    newest = max(started.values())
    if sum(1 for moment in started.values() if moment == newest) != 1 or started[by_commit[1]] != newest:
        return None, "ambiguous populate run order (commit order and started_at disagree); durability not asserted"
    return (by_commit[1], by_commit[2], by_commit[3]), ""


def _revocation(verification: Dict[str, Any], asset_sha: str, reason: str) -> Dict[str, Any]:
    return {"type": "durability_revoked", "recorded_at": now_utc(), "asset_sha256": asset_sha, "stage": STAGE,
            "run_id": verification["run_id"], "staged_digest": verification["staged_digest"], "reason": reason,
            "revokes_entry_hash": verification["entry_hash"]}
