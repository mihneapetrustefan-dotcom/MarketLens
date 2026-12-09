"""
scripts/db_publication.py
---------------------------
The ONE way workflows obtain and publish the shared MarketLens database
(TD-35 Stage 2 scope B). See src/pipeline/db_publication.py for the
protocol, the ledger format and the hash recipe.

    download            resolve the pointer on branch `db-publication-ledger`,
                        validate the whole chain, download exactly that
                        content-addressed asset, verify its SHA-256, write
                        the publication state.  (every reader and writer)
    verify-durability   right after `download`, before any other write:
                        Stage 2 durability verification of the latest
                        populate run; queues ledger events.
    publish             encrypt the database (db-publication-v2, AES-256-GCM),
                        upload it as marketlens-<sha256>.db.enc, verify it,
                        then compare-and-swap the pointer with a NON-FORCE
                        push based on the ledger commit recorded at download.
                        (writers)  REFUSES without a valid key.
    status              resolve and print the pointer (read-only).
    bootstrap           OPERATOR ONLY, once: create the ledger branch.

Encryption key (M09, D3): `--key-file <file>` (local tools; the owner's
`_secrets/db_encryption.key`) or the environment variable DB_ENCRYPTION_KEY
(workflows, from the GitHub secret). publish and bootstrap refuse without a
valid key; download needs it only when the pointer is an encrypted (v2)
asset. The key is never printed.

Exit codes: 0 success / nothing to publish; 2 usage; 3 refused (fail
closed: missing or corrupt ledger, missing asset, digest mismatch, missing
or malformed key, a research store, ...);
4 compare-and-swap rejected (stale: NOT published); 1 unexpected error.
There is no flag that skips verification, falls back to the legacy
`db-latest/marketlens.db`, forces a push or retries with a new parent.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.pipeline import db_publication as pub  # noqa: E402
from src.safety.protected_paths import allow_from_args, resolve_db_path  # noqa: E402


def _store(args) -> pub.AssetStore:
    if args.store.startswith("dir:"):
        return pub.LocalDirStore(args.store[4:])
    if args.store != "gh":
        raise pub.PublicationError("usage", f"unknown --store {args.store!r} (gh | dir:<path>)")
    return pub.GhReleaseStore(args.repo or os.environ.get("GITHUB_REPOSITORY", ""), args.release_tag)


def _key(args, required: bool):
    """The encryption key, or None when it is optional and absent. Malformed: refused (fail closed)."""
    from src.pipeline import db_encryption as enc
    if not required and not args.key_file and not os.environ.get(enc.KEY_ENV, "").strip():
        return None                              # download: needed only if the pointer is encrypted
    try:
        return enc.load_key(key_file=args.key_file) if args.key_file else pub._default_key()
    except enc.EncryptionError as exc:
        raise pub.PublicationError(exc.reason, exc.detail) from None


def _state_path(args) -> str:
    return args.state or (os.path.abspath(args.db) + ".publication-state.json")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["download", "verify-durability", "publish", "status", "bootstrap"])
    # M02 (QB-194): no default database. Every command except `status` needs --db,
    # and the protected snapshot path additionally needs --allow-protected-db (CI).
    parser.add_argument("--db", default=None, help="database file (required except for status)")
    parser.add_argument("--allow-protected-db", action="store_true",
                        help="explicitly accept a protected database path (CI working copy only)")
    parser.add_argument("--state", default=None, help="publication state file (default: <db>.publication-state.json)")
    parser.add_argument("--repo", default=None, help="owner/name (default: $GITHUB_REPOSITORY)")
    parser.add_argument("--release-tag", default=pub.RELEASE_TAG)
    parser.add_argument("--store", default="gh", help="gh (GitHub release) | dir:<path> (local, tests only)")
    parser.add_argument("--git-dir", default=REPO_ROOT, help="repository whose remote holds the ledger branch")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--workflow", default=None)
    parser.add_argument("--workflow-run", default=None)
    parser.add_argument("--expected-sha256", default=None, help="bootstrap: operator-confirmed digest")
    parser.add_argument("--confirm", default="", help="bootstrap: must be exactly BOOTSTRAP")
    parser.add_argument("--key-file", default=None,
                        help="encryption key file (base64, 32 bytes); default: $DB_ENCRYPTION_KEY")
    args = parser.parse_args(argv)
    if args.command != "status":
        # Checked, not rewritten: the path the caller gave stays the path used.
        resolve_db_path(args.db, apply=True, allow_protected=allow_from_args(args),
                        create=(args.command == "download"))

    git = pub.GitLedger(args.git_dir, args.remote)
    try:
        if args.command in ("publish", "bootstrap"):
            pub.refuse_research_store(args.db)       # M09 D2: before the database is opened at all
        if args.command == "status":
            resolved = pub.resolve(git)
            print(json.dumps({"ledger_commit": resolved.commit, "sha256": resolved.sha256, "asset": resolved.asset,
                              "encrypted": resolved.encrypted, "entries": len(resolved.ledger.entries)}))
        elif args.command == "download":
            state = pub.download(git, _store(args), args.db, _state_path(args), key=_key(args, required=False))
            print(f"DOWNLOADED verified {state['asset']} (sha256 {state['sha256']}) at ledger {state['ledger_commit']}")
        elif args.command == "verify-durability":
            outcome = pub.verify_durability(git, args.db, _state_path(args),
                                            pub.Identity.from_env(args.workflow, args.workflow_run))
            print(f"DURABILITY: {json.dumps(outcome, sort_keys=True)}")
        elif args.command == "publish":
            key = _key(args, required=True)          # M09 A8.5: no key, no publish (before anything else)
            # M02 (QB-168): a database carrying orders placed through the MOCK
            # transport is never published: a later real run would restore them
            # as IBKR orders and query, reconcile and resolve them at the venue.
            from src.execution.order_guards import mock_execution_history
            from src.safety.protected_paths import connect_read_only
            probe = connect_read_only(args.db)
            try:
                history = mock_execution_history(probe)
            finally:
                probe.close()
            if history:
                print(f"REFUSED: the database carries mock execution history ({history}); "
                      f"it is not published", file=sys.stderr)
                return pub.EXIT_FAIL_CLOSED
            result = pub.publish(git, _store(args), args.db, _state_path(args),
                                 pub.Identity.from_env(args.workflow, args.workflow_run), key=key)
            if result["status"] == "unchanged":
                print(f"NOTHING TO PUBLISH: database unchanged since download (sha256 {result['sha256']})")
            elif result["status"] == "events_recorded":
                print(f"RECORDED verification events at ledger {result['ledger_commit']}; pointer unchanged")
            else:
                print(f"PUBLISHED {result['asset']} parent {result['parent_sha256']} at ledger {result['ledger_commit']}")
        else:
            if args.confirm != "BOOTSTRAP":
                raise pub.PublicationError("usage", "bootstrap requires --confirm BOOTSTRAP")
            result = pub.bootstrap(git, _store(args), args.db, args.expected_sha256 or "",
                                   pub.Identity.from_env(args.workflow, args.workflow_run),
                                   key=_key(args, required=True))
            print(f"BOOTSTRAPPED {result['asset']} at ledger {result['ledger_commit']}")
        return pub.EXIT_OK
    except pub.PublicationError as exc:
        label = "NOT PUBLISHED - COMPARE-AND-SWAP REJECTED" if isinstance(exc, pub.CasRejected) else "REFUSED"
        print(f"{label} ({exc.reason}): {exc.detail}", file=sys.stderr)
        return pub.EXIT_USAGE if exc.reason == "usage" else exc.exit_code


if __name__ == "__main__":
    from src.safety.stage_output import public_stage_output  # M09 A9.5 (F11): printed output only
    with public_stage_output():
        raise SystemExit(main())
