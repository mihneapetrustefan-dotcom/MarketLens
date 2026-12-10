"""
tests/scripts/test_m09_db_encryption.py
----------------------------------------
M09 (A8, owner decision D3): the encrypted publication format `db-publication-v2`.

* the container (src/pipeline/db_encryption.py): round trip, chunking, random nonce,
  and fail-closed rejection of a tampered ciphertext, header or tag, a wrong key, a
  truncated or extended file and a wrong magic or version;
* the key: strict base64 of exactly 32 bytes, a key id that is a domain-separated
  hash prefix and never the key, and a key that never appears in output, logs or
  exceptions (captured output scanned);
* the publication protocol: the ledger records both hashes; download checks the
  ciphertext digest, then authenticated decryption, then the plaintext digest;
  a v1 (plaintext) parent still downloads; the v1 -> v2 chain transition; no
  downgrade; publish and bootstrap refuse without a valid key with NO upload call;
  a research store is refused by path and by marker.

Everything is synthetic and disposable: temporary folders, a local bare git
repository for the ledger, a directory for the release, and FIXED TEST-ONLY keys
built from byte ranges. No real key, remote, release or database is touched, and
the DB_ENCRYPTION_KEY environment variable is never set or read by these tests
(the module's key hook is replaced instead).
"""

import base64
import contextlib
import io
import json
import logging
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from scripts import db_publication as cli  # noqa: E402
from src.pipeline import db_encryption as enc  # noqa: E402
from src.pipeline import db_publication as pub  # noqa: E402
from tests.scripts.test_td35_scope_b_publication import (  # noqa: E402
    LocalRemote, OP, git, load, make_db, sha)

TEST_KEY = enc.EncryptionKey(bytes(range(32)))
OTHER_KEY = enc.EncryptionKey(bytes(range(100, 132)))
_KEY_HOOK = mock.patch.object(pub, "_default_key", lambda: TEST_KEY)


def setUpModule():
    _KEY_HOOK.start()


def tearDownModule():
    _KEY_HOOK.stop()


def no_key():
    """What the key hook does on a runner without the secret: the real loader on an empty environment."""
    return enc.load_key(env={})


def key_forms(key):
    """Every printable form of a key's material that must never appear in output."""
    raw = key.material()
    return [base64.b64encode(raw).decode("ascii"), raw.hex(), repr(raw)[2:-1], raw.hex().upper()]


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def write_bytes(path, data):
    with open(path, "wb") as handle:
        handle.write(data)


class RecordingStore(pub.LocalDirStore):
    """A directory store that records every upload call."""

    def __init__(self, directory):
        super().__init__(directory)
        self.uploads = []

    def upload(self, path, name):
        self.uploads.append(name)
        super().upload(path, name)


# ======================================================================
# The container
# ======================================================================

class TestContainer(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="m09_enc_")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.plain = make_db(os.path.join(self.root, "plain.db"), range(50))
        self.box = os.path.join(self.root, "plain.db.enc")
        self.out = os.path.join(self.root, "out.db")

    def rejected(self, src, reason, key=TEST_KEY, **kwargs):
        if os.path.exists(self.out):
            os.remove(self.out)
        with self.assertRaises(enc.EncryptionError) as ctx:
            enc.decrypt_file(src, self.out, key, **kwargs)
        self.assertEqual(ctx.exception.reason, reason, ctx.exception.detail)
        self.assertFalse(os.path.exists(self.out))                # no (partial) plaintext is left to use
        return ctx.exception

    def test_round_trip_restores_the_exact_bytes(self):
        info = enc.encrypt_file(self.plain, self.box, TEST_KEY)
        size = os.path.getsize(self.plain)
        self.assertEqual(info["plaintext_sha256"], sha(read_bytes(self.plain)))
        self.assertEqual(info["ciphertext_sha256"], sha(read_bytes(self.box)))
        self.assertEqual((info["plaintext_size"], info["ciphertext_size"]), (size, size + 61))
        self.assertEqual((info["key_id"], info["format"]), (TEST_KEY.key_id, "db-publication-v2"))
        self.assertNotIn(b"SQLite format 3", read_bytes(self.box))
        back = enc.decrypt_file(self.box, self.out, TEST_KEY, expected_key_id=TEST_KEY.key_id)
        self.assertEqual(read_bytes(self.out), read_bytes(self.plain))
        self.assertEqual(back["plaintext_sha256"], info["plaintext_sha256"])

    def test_chunked_streaming_covers_the_whole_content_with_one_tag(self):
        with mock.patch.object(enc, "CHUNK", 7):                 # many chunks, an uneven last one
            enc.encrypt_file(self.plain, self.box, TEST_KEY)
            enc.decrypt_file(self.box, self.out, TEST_KEY)
        self.assertEqual(read_bytes(self.out), read_bytes(self.plain))
        enc.decrypt_file(self.box, self.out, TEST_KEY)            # chunk size is not part of the format
        self.assertEqual(read_bytes(self.out), read_bytes(self.plain))
        data = bytearray(read_bytes(self.box))
        data[enc.HEADER_BYTES + 3] ^= 0x01                        # an early chunk: still caught by the one tag
        write_bytes(self.box, bytes(data))
        self.rejected(self.box, "authentication_failed")

    def test_empty_database_file_round_trips(self):
        empty = os.path.join(self.root, "empty.db")
        write_bytes(empty, b"")
        enc.encrypt_file(empty, self.box, TEST_KEY)
        self.assertEqual(os.path.getsize(self.box), 61)
        enc.decrypt_file(self.box, self.out, TEST_KEY)
        self.assertEqual(read_bytes(self.out), b"")

    def test_every_encryption_uses_a_fresh_nonce(self):
        first = enc.encrypt_file(self.plain, self.box, TEST_KEY)
        nonce_1 = enc.read_header(self.box)["nonce"]
        second_box = os.path.join(self.root, "again.enc")
        second = enc.encrypt_file(self.plain, second_box, TEST_KEY)
        self.assertNotEqual(nonce_1, enc.read_header(second_box)["nonce"])
        self.assertNotEqual(first["ciphertext_sha256"], second["ciphertext_sha256"])
        self.assertEqual(first["plaintext_sha256"], second["plaintext_sha256"])

    def test_header_layout_is_versioned(self):
        enc.encrypt_file(self.plain, self.box, TEST_KEY, nonce=b"\x01" * 12)
        head = read_bytes(self.box)[:enc.HEADER_BYTES]
        self.assertEqual(enc.HEADER_BYTES, 45)
        self.assertEqual(head[:8], b"QNDB-ENC")
        self.assertEqual(head[8], 2)
        self.assertEqual(head[9:25].hex(), TEST_KEY.key_id)
        self.assertEqual(head[25:37], b"\x01" * 12)
        self.assertEqual(int.from_bytes(head[37:45], "big"), os.path.getsize(self.plain))
        with self.assertRaises(enc.EncryptionError):
            enc.encrypt_file(self.plain, self.box, TEST_KEY, nonce=b"\x01" * 11)

    def test_tampered_ciphertext_tag_and_header_are_rejected(self):
        enc.encrypt_file(self.plain, self.box, TEST_KEY)
        good = read_bytes(self.box)
        cases = {
            "ciphertext byte": (enc.HEADER_BYTES + 100, "authentication_failed"),
            "last ciphertext byte": (len(good) - 17, "authentication_failed"),
            "tag byte": (len(good) - 1, "authentication_failed"),
            "nonce byte (authenticated header)": (30, "authentication_failed"),
            "key id byte": (10, "wrong_key"),
            "length byte": (44, "format_invalid"),
            "magic byte": (0, "format_invalid"),
            "version byte": (8, "format_unsupported"),
        }
        for label, (offset, reason) in cases.items():
            with self.subTest(label):
                data = bytearray(good)
                data[offset] ^= 0x01
                tampered = os.path.join(self.root, "tampered.enc")
                write_bytes(tampered, bytes(data))
                self.rejected(tampered, reason)

    def test_wrong_key_is_rejected_even_with_a_forged_key_id(self):
        enc.encrypt_file(self.plain, self.box, TEST_KEY)
        self.rejected(self.box, "wrong_key", key=OTHER_KEY)
        self.rejected(self.box, "key_id_mismatch", expected_key_id=OTHER_KEY.key_id)
        data = bytearray(read_bytes(self.box))
        data[9:25] = bytes.fromhex(OTHER_KEY.key_id)               # the attacker relabels the file
        forged = os.path.join(self.root, "forged.enc")
        write_bytes(forged, bytes(data))
        self.rejected(forged, "authentication_failed", key=OTHER_KEY)

    def test_truncated_or_extended_files_are_rejected(self):
        enc.encrypt_file(self.plain, self.box, TEST_KEY)
        good = read_bytes(self.box)
        for label, data in {"one byte short": good[:-1], "tag removed": good[:-16],
                            "header only": good[:enc.HEADER_BYTES], "empty": b"",
                            "one byte appended": good + b"\x00"}.items():
            with self.subTest(label):
                cut = os.path.join(self.root, "cut.enc")
                write_bytes(cut, data)
                self.rejected(cut, "format_invalid")

    def test_a_plaintext_database_is_not_a_container(self):
        self.rejected(self.plain, "format_invalid")

    def test_a_failed_encryption_leaves_no_output(self):
        class Boom(Exception):
            pass

        class FailingEncryptor:                     # fails after the header was already written
            def authenticate_additional_data(self, data):
                pass

            def update(self, block):
                raise Boom()

        fake = mock.Mock()
        fake.encryptor.return_value = FailingEncryptor()
        with mock.patch.object(enc, "_cipher", return_value=fake):
            with self.assertRaises(Boom):
                enc.encrypt_file(self.plain, self.box, TEST_KEY)
        self.assertFalse(os.path.exists(self.box))

    def test_without_the_cryptography_package_v2_is_refused_not_crashed(self):
        enc.encrypt_file(self.plain, self.box, TEST_KEY)
        blocked = {name: None for name in ("cryptography", "cryptography.exceptions",
                                           "cryptography.hazmat.primitives.ciphers")}
        with mock.patch.dict(sys.modules, blocked):
            self.rejected(self.box, "dependency_missing")
            with self.assertRaises(enc.EncryptionError) as ctx:
                enc.encrypt_file(self.plain, os.path.join(self.root, "never.enc"), TEST_KEY)
        self.assertEqual(ctx.exception.reason, "dependency_missing")
        self.assertFalse(os.path.exists(os.path.join(self.root, "never.enc")))


# ======================================================================
# The key
# ======================================================================

class TestKey(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="m09_key_")
        self.addCleanup(shutil.rmtree, self.root, True)

    def key_file(self, text, name="db_encryption.key"):
        path = os.path.join(self.root, name)
        with open(path, "w", encoding="ascii", newline="") as handle:
            handle.write(text)
        return path

    def test_valid_key_text_file_and_environment(self):
        text = base64.b64encode(TEST_KEY.material()).decode("ascii")
        self.assertEqual(enc.parse_key_text(text, "x").key_id, TEST_KEY.key_id)
        self.assertEqual(enc.parse_key_text(text + "\r\n", "x").key_id, TEST_KEY.key_id)   # Notepad line end
        self.assertEqual(enc.load_key(key_file=self.key_file(text + "\n")).key_id, TEST_KEY.key_id)
        self.assertEqual(enc.load_key(env={"DB_ENCRYPTION_KEY": text}).key_id, TEST_KEY.key_id)

    def test_missing_or_malformed_keys_are_refused_without_echoing_them(self):
        short = base64.b64encode(bytes(range(31))).decode("ascii")
        long_ = base64.b64encode(bytes(range(33))).decode("ascii")
        not_b64 = "this is not base64 key material!!"
        cases = {
            "env missing": (lambda: enc.load_key(env={}), "key_missing", "DB_ENCRYPTION_KEY"),
            "env blank": (lambda: enc.load_key(env={"DB_ENCRYPTION_KEY": "  \n"}), "key_missing", "DB_ENCRYPTION_KEY"),
            "env short": (lambda: enc.load_key(env={"DB_ENCRYPTION_KEY": short}), "key_invalid", "DB_ENCRYPTION_KEY"),
            "env long": (lambda: enc.load_key(env={"DB_ENCRYPTION_KEY": long_}), "key_invalid", "DB_ENCRYPTION_KEY"),
            "env not base64": (lambda: enc.load_key(env={"DB_ENCRYPTION_KEY": not_b64}), "key_invalid",
                               "DB_ENCRYPTION_KEY"),
            "file missing": (lambda: enc.load_key(key_file=os.path.join(self.root, "absent.key")), "key_missing",
                             "key file"),
            "file empty": (lambda: enc.load_key(key_file=self.key_file("")), "key_missing", "key file"),
            "file short": (lambda: enc.load_key(key_file=self.key_file(short)), "key_invalid", "key file"),
            "file not ascii": (lambda: enc.load_key(key_file=self.key_file_bytes(b"\xff\xfe")), "key_invalid",
                               "key file"),
            "raw wrong length": (lambda: enc.EncryptionKey(b"\x00" * 16), "key_invalid", "32 bytes"),
        }
        for label, (call, reason, names) in cases.items():
            with self.subTest(label):
                with self.assertRaises(enc.EncryptionError) as ctx:
                    call()
                self.assertEqual(ctx.exception.reason, reason)
                self.assertIn(names, str(ctx.exception))
                for secret in (short, long_, not_b64):
                    self.assertNotIn(secret, str(ctx.exception))

    def key_file_bytes(self, data):
        path = os.path.join(self.root, "binary.key")
        write_bytes(path, data)
        return path

    def test_key_id_is_a_domain_separated_prefix_never_the_key(self):
        self.assertRegex(TEST_KEY.key_id, r"^[0-9a-f]{32}$")
        self.assertNotIn(TEST_KEY.key_id, TEST_KEY.material().hex())
        self.assertNotEqual(TEST_KEY.key_id, sha(TEST_KEY.material())[:32])     # not a bare hash prefix
        self.assertNotEqual(TEST_KEY.key_id, OTHER_KEY.key_id)
        for form in key_forms(TEST_KEY):
            self.assertNotIn(form, repr(TEST_KEY))
            self.assertNotIn(form, str(TEST_KEY))
            self.assertNotIn(form, f"{TEST_KEY!r} {TEST_KEY}")
        self.assertIn(TEST_KEY.key_id, repr(TEST_KEY))

    def test_generated_keys_are_32_random_bytes_in_base64(self):
        first, second = enc.generate_key_text(), enc.generate_key_text()
        self.assertEqual(len(base64.b64decode(first, validate=True)), 32)
        self.assertNotEqual(first, second)
        self.assertEqual(enc.parse_key_text(first, "x").material(), base64.b64decode(first))


# ======================================================================
# The publication protocol
# ======================================================================

class EncryptedRemote(LocalRemote):
    def setUp(self):
        super().setUp()
        self.store = RecordingStore(os.path.join(self.root, "release"))

    def v1_bootstrap(self, rows=(1,)):
        """A PRE-M09 ledger: a v1 bootstrap publication of a plaintext asset (built as the old code did)."""
        path, ledger_git = self.writer("legacy-operator")
        db = make_db(os.path.join(path, "seed.db"), rows)
        digest = pub.sha256_file(db)
        self.store.upload(db, pub.asset_name(digest))
        ledger = pub.Ledger()
        pub.new_entry(ledger, "publication", OP, parent_sha256=None, new_sha256=digest,
                      asset=pub.asset_name(digest), release_tag=pub.RELEASE_TAG,
                      size_bytes=os.path.getsize(db), bootstrap=True)
        commit = ledger_git.commit(None, ledger.text(), "v1 bootstrap")
        ledger_git.push(commit, None)
        return digest

    def remote_head(self):
        return git("-C", self.bare, "rev-parse", f"refs/heads/{pub.LEDGER_BRANCH}").strip()


class TestLedgerRecordsBothHashes(EncryptedRemote):
    def test_bootstrap_and_publish_record_plaintext_and_ciphertext_digests(self):
        boot = self.bootstrap()
        ledger_git, db, state = self.job("writer")
        make_db(db, (2,))
        result = pub.publish(ledger_git, self.store, db, state, pub.Identity("wf", "1"))
        _, ledger = self.remote_ledger()
        for entry, plaintext_sha in ((ledger.entries[0], boot["sha256"]), (ledger.entries[1], result["sha256"])):
            stored = read_bytes(os.path.join(self.store.directory, entry["asset"]))
            self.assertEqual(entry["schema"], "db-publication-ledger-v2")
            self.assertEqual(entry["format"], "db-publication-v2")
            self.assertEqual(entry["new_sha256"], plaintext_sha)                  # content identity
            self.assertEqual(entry["asset"], f"marketlens-{plaintext_sha}.db.enc")
            self.assertEqual(entry["ciphertext_sha256"], sha(stored))             # download integrity
            self.assertEqual(entry["ciphertext_size_bytes"], len(stored))
            self.assertEqual(entry["ciphertext_size_bytes"], entry["size_bytes"] + 61)
            self.assertEqual(entry["key_id"], TEST_KEY.key_id)
            self.assertNotIn(b"SQLite format 3", stored)
        self.assertEqual(ledger.entries[1]["parent_sha256"], boot["sha256"])
        self.assertEqual(sorted(self.store.uploads), sorted(e["asset"] for e in ledger.entries))
        self.assertTrue(all(name.endswith(".db.enc") for name in self.store.uploads))   # never plaintext

    def test_verification_entries_keep_schema_v1_after_an_encrypted_pointer(self):
        from tests.scripts.test_td35_scope_b_publication import STAGED
        self.bootstrap()
        _, ledger = self.remote_ledger()
        at = pub.now_utc()
        entry = pub.new_entry(ledger, "verified_run", OP, recorded_at=at, asset_sha256=ledger.pointer["new_sha256"],
                              stage=pub.STAGE, run_id="run-1", staged_digest=STAGED, verified_at=at)
        self.assertEqual(entry["schema"], "db-publication-ledger-v1")
        pub.parse_ledger(ledger.text())


class TestV2LedgerValidation(EncryptedRemote):
    def v2_line(self):
        self.bootstrap()
        return json.loads(self.remote_ledger()[1].text().split("\n")[0])

    def rejected(self, entry, reason="ledger_corrupt"):
        entry["entry_hash"] = pub.compute_entry_hash(entry)
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.parse_ledger(pub.canonical(entry) + "\n")
        self.assertEqual(ctx.exception.reason, reason, ctx.exception.detail)
        return ctx.exception.detail

    def test_malformed_v2_publications_are_rejected(self):
        good = self.v2_line()
        cases = {
            "encryption fields missing": lambda e: [e.pop(k) for k in ("format", "ciphertext_sha256",
                                                                         "ciphertext_size_bytes", "key_id")],
            "plaintext asset name": lambda e: e.update(asset=e["asset"][:-4]),
            "unknown format": lambda e: e.update(format="db-publication-v3"),
            "malformed ciphertext digest": lambda e: e.update(ciphertext_sha256="xyz"),
            "malformed key id": lambda e: e.update(key_id="k" * 32),
            "key id too long (could carry key material)": lambda e: e.update(key_id="a" * 64),
            "size mismatch": lambda e: e.update(ciphertext_size_bytes=e["size_bytes"]),
            "v2 schema on a verification": lambda e: e.update(type="verified_run"),
        }
        for label, change in cases.items():
            with self.subTest(label):
                entry = json.loads(json.dumps(good))
                change(entry)
                self.rejected(entry)

    def test_v2_fields_under_the_v1_schema_are_rejected(self):
        good = self.v2_line()
        entry = json.loads(json.dumps(good))
        entry["schema"] = "db-publication-ledger-v1"
        self.rejected(entry)                                       # v1 schema cannot carry v2 fields

    def test_no_downgrade_to_plaintext_after_an_encrypted_publication(self):
        boot = self.bootstrap()
        _, ledger = self.remote_ledger()
        new = "e" * 64
        with self.assertRaises(pub.PublicationError) as ctx:
            pub.new_entry(ledger, "publication", OP, parent_sha256=boot["sha256"], new_sha256=new,
                          asset=pub.asset_name(new), release_tag=pub.RELEASE_TAG, size_bytes=10, bootstrap=False)
        self.assertEqual(ctx.exception.reason, "ledger_corrupt")
        self.assertIn("downgrade", ctx.exception.detail)


class TestDownload(EncryptedRemote):
    def test_v2_download_round_trip(self):
        boot = self.bootstrap(rows=(4, 5, 6))
        ledger_git, db, state = self.job("reader")
        self.assertEqual(pub.sha256_file(db), boot["sha256"])
        self.assertEqual(json.loads(load(state))["asset"], boot["asset"])
        conn = sqlite3.connect(db)
        try:
            self.assertEqual([r[0] for r in conn.execute("SELECT x FROM t ORDER BY x")], [4, 5, 6])
        finally:
            conn.close()

    def checked_in_order(self, entry_changes, plant, reason):
        """Run the v2 download on a crafted pointer; it must fail with `reason` and leave nothing."""
        self.bootstrap()
        _, ledger = self.remote_ledger()
        entry = dict(ledger.pointer, **entry_changes)
        if plant:
            plant(os.path.join(self.store.directory, entry["asset"]))
            entry["ciphertext_sha256"] = pub.sha256_file(os.path.join(self.store.directory, entry["asset"]))
        dest_dir = os.path.join(self.root, "dl")
        os.makedirs(dest_dir)
        dest = os.path.join(dest_dir, "marketlens.db")
        write_bytes(dest, b"previous file")
        with self.assertRaises(pub.PublicationError) as ctx:
            pub._download_encrypted(self.store, entry, TEST_KEY, dest)
        self.assertEqual(ctx.exception.reason, reason, ctx.exception.detail)
        self.assertEqual(read_bytes(dest), b"previous file")               # not replaced
        self.assertEqual(os.listdir(dest_dir), ["marketlens.db"])          # no temporary left behind

    def test_check_1_the_ciphertext_digest(self):
        self.checked_in_order({"ciphertext_sha256": "0" * 64}, None, "digest_mismatch")

    def test_check_2_authenticated_decryption_even_if_the_ledger_digest_was_rewritten(self):
        def flip(path):
            data = bytearray(read_bytes(path))
            data[enc.HEADER_BYTES + 5] ^= 0x01
            write_bytes(path, bytes(data))
        self.checked_in_order({}, flip, "authentication_failed")

    def test_check_3_the_plaintext_digest(self):
        def re_encrypt_other_content(path):
            other = make_db(os.path.join(self.root, "other.db"), (99,))
            os.remove(path)
            enc.encrypt_file(other, path, TEST_KEY)
        self.checked_in_order({}, re_encrypt_other_content, "digest_mismatch")

    def test_wrong_or_missing_key_downloads_nothing(self):
        self.bootstrap()
        for label, key, hook, reason in (("wrong key", OTHER_KEY, None, "wrong_key"),
                                         ("no key", None, no_key, "key_missing")):
            with self.subTest(label):
                path, reader = self.writer(f"reader-{label.replace(' ', '-')}")
                dest = os.path.join(path, "marketlens.db")
                with mock.patch.object(pub, "_default_key", hook or (lambda: TEST_KEY)):
                    with self.assertRaises(pub.PublicationError) as ctx:
                        pub.download(reader, self.store, dest, os.path.join(path, "state.json"), key=key)
                self.assertEqual(ctx.exception.reason, reason)
                self.assertFalse(os.path.exists(dest))
                self.assertFalse(os.path.exists(os.path.join(path, "state.json")))
                self.assertEqual([f for f in os.listdir(path) if f.startswith(".download-")], [])

    def test_v1_parent_still_downloads_without_any_key(self):
        digest = self.v1_bootstrap(rows=(1, 2))
        path, reader = self.writer("reader")
        dest = os.path.join(path, "marketlens.db")
        with mock.patch.object(pub, "_default_key", no_key):              # a reader with no key at all
            state = pub.download(reader, self.store, dest, os.path.join(path, "state.json"))
        self.assertEqual((state["sha256"], state["asset"]), (digest, f"marketlens-{digest}.db"))
        self.assertEqual(pub.sha256_file(dest), digest)


class TestV1ToV2Transition(EncryptedRemote):
    def test_first_encrypted_publish_chains_to_the_v1_parent(self):
        v1_sha = self.v1_bootstrap()
        ledger_git, db, state = self.job("writer")
        make_db(db, (2,))
        result = pub.publish(ledger_git, self.store, db, state, pub.Identity("daily", "1"))
        self.assertEqual(result["status"], "published")
        _, ledger = self.remote_ledger()
        first, second = ledger.entries
        self.assertEqual((first["schema"], second["schema"]), ("db-publication-ledger-v1", "db-publication-ledger-v2"))
        self.assertEqual(second["parent_sha256"], v1_sha)                  # same meaning: plaintext identity
        self.assertEqual(second["asset"], f"marketlens-{result['sha256']}.db.enc")
        self.assertTrue(self.store.exists(pub.asset_name(v1_sha)))        # old plaintext asset stays published
        self.assertEqual(self.store.uploads, [pub.asset_name(v1_sha), second["asset"]])
        # The next reader gets the encrypted pointer, decrypted and verified.
        path, reader = self.writer("next-reader")
        state_2 = pub.download(reader, self.store, os.path.join(path, "db"), os.path.join(path, "s.json"))
        self.assertEqual(state_2["sha256"], result["sha256"])
        # ... and the next publish is v2 again, chained to the v2 pointer.
        git_3, db_3, state_3 = self.job("writer-3")
        make_db(db_3, (3,))
        third = pub.publish(git_3, self.store, db_3, state_3, pub.Identity("daily", "2"))
        self.assertEqual(third["parent_sha256"], result["sha256"])
        self.assertEqual(self.remote_ledger()[1].pointer["schema"], "db-publication-ledger-v2")

    def test_compare_and_swap_is_unchanged_across_the_transition(self):
        v1_sha = self.v1_bootstrap()
        git_a, db_a, state_a = self.job("writer-a")
        git_b, db_b, state_b = self.job("writer-b")
        make_db(db_a, (2,))
        make_db(db_b, (3,))
        winner = pub.publish(git_a, self.store, db_a, state_a, pub.Identity("a", "1"))
        with self.assertRaises(pub.CasRejected) as ctx:
            pub.publish(git_b, self.store, db_b, state_b, pub.Identity("b", "1"))
        self.assertIn(v1_sha, ctx.exception.detail)
        self.assertIn(winner["sha256"], ctx.exception.detail)
        self.assertEqual(self.remote_ledger()[1].pointer["new_sha256"], winner["sha256"])


class TestPublishFailsClosed(EncryptedRemote):
    def test_publish_without_or_with_a_malformed_key_refuses_with_no_upload_call(self):
        self.bootstrap()
        ledger_git, db, state = self.job("writer")
        make_db(db, (2,))
        uploads_before, head_before, state_before = list(self.store.uploads), self.remote_head(), load(state)
        bad = base64.b64encode(b"\x07" * 16).decode("ascii")
        for label, hook, reason in (
                ("no key", no_key, "key_missing"),
                ("malformed key", lambda: enc.load_key(env={"DB_ENCRYPTION_KEY": bad}), "key_invalid")):
            with self.subTest(label):
                with mock.patch.object(pub, "_default_key", hook):
                    with self.assertRaises(pub.PublicationError) as ctx:
                        pub.publish(ledger_git, self.store, db, state, pub.Identity("wf", "1"))
                self.assertEqual(ctx.exception.reason, reason)
                self.assertEqual(self.store.uploads, uploads_before)      # no upload call at all
                self.assertEqual(self.remote_head(), head_before)         # pointer unchanged
                self.assertEqual(load(state), state_before)

    def test_bootstrap_without_a_key_refuses_with_no_upload_and_no_ledger(self):
        path, ledger_git = self.writer("operator")
        db = make_db(os.path.join(path, "seed.db"))
        with mock.patch.object(pub, "_default_key", no_key):
            with self.assertRaises(pub.PublicationError) as ctx:
                pub.bootstrap(ledger_git, self.store, db, pub.sha256_file(db), OP)
        self.assertEqual(ctx.exception.reason, "key_missing")
        self.assertEqual(self.store.uploads, [])
        self.assertIsNone(ledger_git.remote_head())

    def test_cli_publish_without_a_key_refuses_before_reading_the_database(self):
        self.bootstrap()
        ledger_git, db, state = self.job("writer")
        make_db(db, (2,))
        with mock.patch.object(pub, "_default_key", no_key), \
                mock.patch("src.safety.protected_paths.connect_read_only") as probe, \
                contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(["publish", "--db", db, "--state", state, "--git-dir", ledger_git.repo_dir,
                             "--store", "dir:" + self.store.directory, "--workflow", "wf", "--workflow-run", "1"])
        self.assertEqual(code, pub.EXIT_FAIL_CLOSED)
        self.assertIn("REFUSED (key_missing)", err.getvalue())
        self.assertIn("DB_ENCRYPTION_KEY", err.getvalue())                 # names the variable
        probe.assert_not_called()
        self.assertEqual(len(os.listdir(self.store.directory)), 1)         # only the bootstrap asset

    def test_cli_publish_with_a_missing_key_file_refuses(self):
        self.bootstrap()
        ledger_git, db, state = self.job("writer")
        make_db(db, (2,))
        with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(["publish", "--db", db, "--state", state, "--git-dir", ledger_git.repo_dir,
                             "--store", "dir:" + self.store.directory, "--workflow", "wf", "--workflow-run", "1",
                             "--key-file", os.path.join(self.root, "absent.key")])
        self.assertEqual(code, pub.EXIT_FAIL_CLOSED)
        self.assertIn("REFUSED (key_missing)", err.getvalue())
        self.assertEqual(len(os.listdir(self.store.directory)), 1)         # only the bootstrap asset


class TestResearchStoreRefusal(EncryptedRemote):
    def research_store(self, directory):
        from src.research_store.writer import ResearchStoreWriter
        path = os.path.join(directory, "research.db")
        with ResearchStoreWriter(path) as writer:
            writer.commit()
        return path

    def test_a_research_store_is_never_published_by_path_or_by_marker(self):
        self.bootstrap()
        ledger_git, db, state = self.job("writer")
        under = os.path.join(self.root, "workspace", "_research_store")
        os.makedirs(under)
        by_path = make_db(os.path.join(under, "copy.db"), (2,))           # an ordinary db, refused by location
        elsewhere = os.path.join(self.root, "elsewhere")
        os.makedirs(elsewhere)
        by_marker = self.research_store(elsewhere)                         # a real store, refused by its marker
        for label, path in (("by path", by_path), ("by marker", by_marker)):
            with self.subTest(label):
                with self.assertRaises(pub.PublicationError) as ctx:
                    pub.publish(ledger_git, self.store, path, state, pub.Identity("wf", "1"))
                self.assertEqual(ctx.exception.reason, "research_store_refused")
                with self.assertRaises(pub.PublicationError) as ctx:
                    pub.bootstrap(ledger_git, self.store, path, pub.sha256_file(path), OP)
                self.assertEqual(ctx.exception.reason, "research_store_refused")
                with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
                    code = cli.main(["publish", "--db", path, "--state", state, "--git-dir", ledger_git.repo_dir,
                                     "--store", "dir:" + self.store.directory])
                self.assertEqual(code, pub.EXIT_FAIL_CLOSED)
                self.assertIn("research_store_refused", err.getvalue())
        self.assertEqual(len(self.store.uploads), 1)                       # only the bootstrap asset
        self.assertEqual(len(os.listdir(self.store.directory)), 1)


class TestDependencyOrder(EncryptedRemote):
    """
    Defence in depth. In Part A every workflow ran the download BEFORE `pip install`
    (owner question O-M09-2); since the Part B reorder the install runs first
    (TestInstallBeforeDownload). Should a download still run without `cryptography`, a v1
    pointer needs no third-party package and a v2 pointer is REFUSED (exit 3), never used and
    never a traceback.
    """

    BLOCKED = {name: None for name in ("cryptography", "cryptography.exceptions",
                                       "cryptography.hazmat.primitives.ciphers")}

    def test_v1_download_needs_no_third_party_package(self):
        digest = self.v1_bootstrap()
        path, reader = self.writer("reader")
        with mock.patch.dict(sys.modules, self.BLOCKED):
            state = pub.download(reader, self.store, os.path.join(path, "db"), None)
        self.assertEqual(state["sha256"], digest)

    def test_v2_download_without_the_package_is_refused_with_nothing_used(self):
        self.bootstrap()
        path, reader = self.writer("reader")
        dest = os.path.join(path, "marketlens.db")
        with mock.patch.dict(sys.modules, self.BLOCKED),                 contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(["download", "--db", dest, "--git-dir", reader.repo_dir,
                             "--store", "dir:" + self.store.directory])
        self.assertEqual(code, pub.EXIT_FAIL_CLOSED)
        self.assertIn("REFUSED (dependency_missing)", err.getvalue())
        self.assertFalse(os.path.exists(dest))
        self.assertEqual([f for f in os.listdir(path) if f.startswith(".download-")], [])


class TestInstallBeforeDownload(unittest.TestCase):
    """
    O-M09-2 (owner decision (a), M09 Part B): in EVERY job that runs
    `scripts/db_publication.py download`, the "Install dependencies" step (the P14 line, which
    installs the pinned `cryptography` from requirements.txt) runs BEFORE the download. So the
    second-run failure mode of Part A -- a v2 (`.db.enc`) download on a fresh interpreter,
    `REFUSED (dependency_missing)` -- can no longer happen in any job. TestDependencyOrder above
    keeps the fail-closed refusal itself as a defence in depth.
    """

    INSTALL_LINE = "pip install -r requirements.txt -c constraints.txt"

    @staticmethod
    def _workflows():
        import glob
        import yaml
        folder = os.path.join(os.path.dirname(__file__), "..", "..", ".github", "workflows")
        for path in sorted(glob.glob(os.path.join(folder, "*.yml"))):
            with open(path, encoding="utf-8") as handle:
                yield os.path.basename(path), yaml.safe_load(handle)

    def test_the_install_step_precedes_every_download(self):
        jobs = 0
        for name, doc in self._workflows():
            for job_name, job in doc["jobs"].items():
                steps = job.get("steps", []) or []
                runs = [(s.get("run", "") or "") for s in steps]
                downloads = [i for i, r in enumerate(runs) if "scripts/db_publication.py download" in r]
                if not downloads:
                    continue
                jobs += 1
                installs = [i for i, r in enumerate(runs) if "pip install -r requirements.txt" in r]
                with self.subTest(workflow=name, job=job_name):
                    self.assertEqual(len(installs), 1)
                    self.assertEqual(runs[installs[0]].strip(), self.INSTALL_LINE)       # the P14 line, unchanged
                    self.assertEqual(steps[installs[0]].get("name"), "Install dependencies")
                    self.assertLess(installs[0], min(downloads))                      # installed BEFORE any download
                    for index in range(installs[0]):                                 # nothing earlier runs project code
                        self.assertNotIn("scripts/", runs[index])
                        self.assertNotIn("python3 ", runs[index])
        self.assertEqual(jobs, 24)                               # the O-M09-2 inventory

    def test_the_installed_requirements_pin_the_decryption_dependency(self):
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        with open(os.path.join(root, "requirements.txt"), encoding="utf-8") as handle:
            requirements = [line.split("#", 1)[0].strip().lower() for line in handle]
        with open(os.path.join(root, "constraints.txt"), encoding="utf-8") as handle:
            constraints = [line.split("#", 1)[0].strip().lower() for line in handle]
        pinned = [line for line in requirements if line.startswith("cryptography==")]
        self.assertEqual(len(pinned), 1)
        self.assertIn(pinned[0], constraints)


class TestWorkflowKeyWiring(unittest.TestCase):
    """A8.6 / §2.6: the key reaches exactly the download, publish and bootstrap steps, as env, from the secret."""

    COMMANDS = ("scripts/db_publication.py download", "scripts/db_publication.py publish",
                "scripts/db_publication.py bootstrap")

    def test_every_download_publish_and_bootstrap_step_gets_the_key_from_the_secret_only(self):
        import glob
        import yaml
        workflows = os.path.join(os.path.dirname(__file__), "..", "..", ".github", "workflows")
        wired = 0
        for path in sorted(glob.glob(os.path.join(workflows, "*.yml"))):
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            doc = yaml.safe_load(text)
            self.assertNotIn("DB_ENCRYPTION_KEY", str(doc.get("env", {})), path)        # never workflow-wide
            for job in doc["jobs"].values():
                self.assertNotIn("DB_ENCRYPTION_KEY", str(job.get("env", {})), path)    # never job-wide
                for step in job.get("steps", []):
                    run = step.get("run", "") or ""
                    self.assertNotIn("DB_ENCRYPTION_KEY", run, path)                    # never echoed or inlined
                    env = step.get("env", {}) or {}
                    if any(cmd in run for cmd in self.COMMANDS):
                        self.assertEqual(env.get("DB_ENCRYPTION_KEY"), "${{ secrets.DB_ENCRYPTION_KEY }}",
                                         f"{os.path.basename(path)}: {step.get('name')}")
                        wired += 1
                    else:
                        self.assertNotIn("DB_ENCRYPTION_KEY", env, f"{os.path.basename(path)}: {step.get('name')}")
            self.assertLessEqual(text.count("secrets.DB_ENCRYPTION_KEY"),
                                 sum(text.count(cmd) for cmd in self.COMMANDS), path)
        self.assertEqual(wired, 44)                          # the A8.6 inventory (24 downloads, 19 publishes, 1 bootstrap)


class TestKeyNeverInOutput(EncryptedRemote):
    """The key never appears in stdout, stderr, logs or exception text (captured and scanned)."""

    def test_cli_round_trip_and_failures_never_print_the_key(self):
        key_path = os.path.join(self.root, "db_encryption.key")
        write_bytes(key_path, base64.b64encode(TEST_KEY.material()) + b"\r\n")
        captured = io.StringIO()
        handler = logging.StreamHandler(captured)
        root_logger = logging.getLogger()
        old_level = root_logger.level
        root_logger.addHandler(handler)
        root_logger.setLevel(logging.DEBUG)
        self.addCleanup(root_logger.removeHandler, handler)
        self.addCleanup(root_logger.setLevel, old_level)
        exceptions = []

        who = ["--workflow", "wf", "--workflow-run", "1"]

        def run(*argv):
            with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
                return cli.main(list(argv))

        op_path, op_git = self.writer("operator")
        seed = make_db(os.path.join(op_path, "seed.db"))
        self.assertEqual(run("bootstrap", "--db", seed, "--git-dir", op_git.repo_dir, "--store",
                             "dir:" + self.store.directory, "--expected-sha256", pub.sha256_file(seed),
                             "--confirm", "BOOTSTRAP", "--key-file", key_path, *who), 0)
        w_path, w_git = self.writer("writer")
        db, state = os.path.join(w_path, "marketlens.db"), os.path.join(w_path, "state.json")
        common = ["--git-dir", w_git.repo_dir, "--store", "dir:" + self.store.directory]
        self.assertEqual(run("download", "--db", db, "--state", state, "--key-file", key_path, *common), 0)
        self.assertEqual(run("status", *common), 0)
        self.assertIn('"encrypted": true', captured.getvalue())
        make_db(db, (2,))
        self.assertEqual(run("publish", "--db", db, "--state", state, "--key-file", key_path, *common, *who), 0)
        self.assertIn("PUBLISHED marketlens-", captured.getvalue())
        # failures: a wrong key file, a malformed key file, a corrupted asset
        wrong = os.path.join(self.root, "wrong.key")
        write_bytes(wrong, base64.b64encode(OTHER_KEY.material()))
        r_path, r_git = self.writer("reader")
        self.assertEqual(run("download", "--db", os.path.join(r_path, "db"), "--key-file", wrong,
                             "--git-dir", r_git.repo_dir, "--store", "dir:" + self.store.directory), 3)
        malformed = os.path.join(self.root, "malformed.key")
        write_bytes(malformed, base64.b64encode(TEST_KEY.material()[:31]))
        self.assertEqual(run("download", "--db", os.path.join(r_path, "db"), "--key-file", malformed,
                             "--git-dir", r_git.repo_dir, "--store", "dir:" + self.store.directory), 3)
        for call in (lambda: enc.load_key(key_file=malformed),
                     lambda: enc.decrypt_file(os.path.join(self.store.directory, os.listdir(self.store.directory)[0]),
                                              os.path.join(self.root, "x"), OTHER_KEY),
                     lambda: pub.download(r_git, self.store, os.path.join(r_path, "db"), None, key=OTHER_KEY)):
            try:
                call()
            except Exception as exc:              # noqa: BLE001 -- the text of every refusal is scanned
                exceptions.append(f"{exc!r} {exc}")
        self.assertEqual(len(exceptions), 3)
        text = captured.getvalue() + "\n".join(exceptions)
        self.assertIn("REFUSED (wrong_key)", text)
        self.assertIn("REFUSED (key_invalid)", text)
        for form in key_forms(TEST_KEY) + key_forms(OTHER_KEY):
            self.assertNotIn(form, text)
        malformed_text = base64.b64encode(TEST_KEY.material()[:31]).decode("ascii")
        self.assertNotIn(malformed_text, text)


if __name__ == "__main__":
    unittest.main()
