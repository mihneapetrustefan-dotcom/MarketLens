"""
src/pipeline/db_encryption.py
-----------------------------
`db-publication-v2` (M09, A8; owner decision D3): the encrypted container of the
published production database.

The repository is public, so the published release asset is encrypted before upload
and decrypted after download. AES-256-GCM through the `cryptography` package (pinned
in requirements.txt and constraints.txt), streamed in 1 MiB chunks; ONE authentication
tag covers the header and the whole content.

FILE LAYOUT
    header (45 bytes, authenticated as AAD)
        magic             8  b"QNDB-ENC"
        format version    1  2  (db-publication-v2)
        key id           16  SHA-256("quanonic-db-publication-key-id-v1\\0" || key)[:16]
        nonce            12  random per publish (os.urandom)
        plaintext length  8  big-endian unsigned
    ciphertext            plaintext length bytes
    tag                  16

KEY
    32 random bytes, base64-encoded: GitHub secret `DB_ENCRYPTION_KEY` in workflows;
    locally `_secrets\\db_encryption.key` (owner-created, RUNBOOK_DB_ENCRYPTION_KEY.md).
    The key id is a short domain-separated hash prefix, never the key. `EncryptionKey`
    never prints the key; every error names the variable or file, never a value.

DECRYPTION fails closed: a wrong magic/version, a key id that is not the key's, a
length that does not match the file, or a failed tag (tampering, truncation, wrong key)
raises, and the partial output is deleted. Nothing decrypted is used before the tag is
verified.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import struct
from typing import Mapping, Optional

FORMAT = "db-publication-v2"
FORMAT_VERSION = 2
MAGIC = b"QNDB-ENC"
KEY_ENV = "DB_ENCRYPTION_KEY"
KEY_BYTES = 32
NONCE_BYTES = 12
TAG_BYTES = 16
KEY_ID_BYTES = 16
_KEY_ID_DOMAIN = b"quanonic-db-publication-key-id-v1\x00"
_HEADER = struct.Struct(">8sB16s12sQ")
HEADER_BYTES = _HEADER.size  # 45
CHUNK = 1 << 20


class EncryptionError(Exception):
    """A refusal. `reason` is a short code; the message never contains key material."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


class EncryptionKey:
    """A 32-byte key that never prints itself."""

    __slots__ = ("_key", "key_id")

    def __init__(self, raw: bytes):
        if not isinstance(raw, (bytes, bytearray)) or len(raw) != KEY_BYTES:
            raise EncryptionError("key_invalid", f"the key must be exactly {KEY_BYTES} bytes")
        self._key = bytes(raw)
        self.key_id = key_id_of(self._key)

    def material(self) -> bytes:
        return self._key

    def __repr__(self) -> str:
        return f"EncryptionKey(key_id={self.key_id})"

    __str__ = __repr__


def key_id_of(raw: bytes) -> str:
    return hashlib.sha256(_KEY_ID_DOMAIN + raw).digest()[:KEY_ID_BYTES].hex()


def parse_key_text(text: str, origin: str) -> EncryptionKey:
    """A base64 key (whitespace ignored). `origin` names the variable or file in errors."""
    compact = "".join((text or "").split())
    if not compact:
        raise EncryptionError("key_missing", f"{origin} is empty")
    try:
        raw = base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError):
        raise EncryptionError("key_invalid", f"{origin} is not valid base64") from None
    if len(raw) != KEY_BYTES:
        raise EncryptionError("key_invalid", f"{origin} does not decode to {KEY_BYTES} bytes")
    return EncryptionKey(raw)


def load_key(env: Optional[Mapping[str, str]] = None, key_file: Optional[str] = None) -> EncryptionKey:
    """
    The key from `key_file` (local tools) or else from the environment variable
    `DB_ENCRYPTION_KEY` (workflows). Missing or malformed: EncryptionError (fail closed).
    """
    if key_file:
        if not os.path.isfile(key_file):
            raise EncryptionError("key_missing", "the key file does not exist")
        with open(key_file, "r", encoding="ascii", errors="strict") as handle:
            try:
                text = handle.read()
            except UnicodeDecodeError:
                raise EncryptionError("key_invalid", "the key file is not base64 text") from None
        return parse_key_text(text, "the key file")
    env = os.environ if env is None else env
    value = env.get(KEY_ENV)
    if value is None or not value.strip():
        raise EncryptionError("key_missing", f"{KEY_ENV} is not set")
    return parse_key_text(value, KEY_ENV)


def generate_key_text() -> str:
    """32 random bytes, base64 (used by the owner runbook through a one-line command)."""
    return base64.b64encode(os.urandom(KEY_BYTES)).decode("ascii")


def _crypto():
    """
    The `cryptography` primitives, or a refusal naming the missing package (fail closed).
    A workflow step that runs before `pip install -r requirements.txt` has no such package:
    a v1 (plaintext) download never gets here, a v2 one is refused with this reason.
    """
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ImportError:
        raise EncryptionError("dependency_missing", "the `cryptography` package is not installed in this "
                                                    "Python (requirements.txt); db-publication-v2 needs it") from None
    return Cipher, algorithms, modes, InvalidTag


def _cipher(key: EncryptionKey, nonce: bytes, tag: Optional[bytes] = None):
    Cipher, algorithms, modes, _ = _crypto()
    mode = modes.GCM(nonce) if tag is None else modes.GCM(nonce, tag)
    return Cipher(algorithms.AES(key.material()), mode)


def read_header(path: str) -> dict:
    size = os.path.getsize(path)
    if size < HEADER_BYTES + TAG_BYTES:
        raise EncryptionError("format_invalid", "the file is shorter than a header and a tag")
    with open(path, "rb") as handle:
        header = handle.read(HEADER_BYTES)
    magic, version, kid, nonce, length = _HEADER.unpack(header)
    if magic != MAGIC:
        raise EncryptionError("format_invalid", "not a db-publication-v2 file (magic)")
    if version != FORMAT_VERSION:
        raise EncryptionError("format_unsupported", f"format version {version} is not {FORMAT_VERSION}")
    if size != HEADER_BYTES + length + TAG_BYTES:
        raise EncryptionError("format_invalid", "the file length does not match the header (truncated or extended)")
    return {"header": header, "key_id": kid.hex(), "nonce": nonce, "length": length}


def encrypt_file(src: str, dst: str, key: EncryptionKey, *, nonce: Optional[bytes] = None) -> dict:
    """Encrypt `src` to `dst`. Returns ciphertext_sha256, ciphertext_size, plaintext_sha256, key_id."""
    nonce = nonce if nonce is not None else os.urandom(NONCE_BYTES)
    if len(nonce) != NONCE_BYTES:
        raise EncryptionError("nonce_invalid", "the nonce must be 12 bytes")
    length = os.path.getsize(src)
    header = _HEADER.pack(MAGIC, FORMAT_VERSION, bytes.fromhex(key.key_id), nonce, length)
    encryptor = _cipher(key, nonce).encryptor()
    encryptor.authenticate_additional_data(header)
    cipher_digest, plain_digest = hashlib.sha256(), hashlib.sha256()
    written = 0
    try:
        with open(src, "rb") as source, open(dst, "wb") as out:
            out.write(header)
            cipher_digest.update(header)
            for block in iter(lambda: source.read(CHUNK), b""):
                plain_digest.update(block)
                written += len(block)
                chunk = encryptor.update(block)
                out.write(chunk)
                cipher_digest.update(chunk)
            tail = encryptor.finalize()
            out.write(tail)
            cipher_digest.update(tail)
            out.write(encryptor.tag)
            cipher_digest.update(encryptor.tag)
        if written != length:
            raise EncryptionError("source_changed", "the source file changed while it was encrypted")
    except BaseException:
        if os.path.exists(dst):
            os.remove(dst)
        raise
    return {"ciphertext_sha256": cipher_digest.hexdigest(), "ciphertext_size": os.path.getsize(dst),
            "plaintext_sha256": plain_digest.hexdigest(), "plaintext_size": length, "key_id": key.key_id,
            "format": FORMAT}


def decrypt_file(src: str, dst: str, key: EncryptionKey, *, expected_key_id: Optional[str] = None) -> dict:
    """
    Decrypt and AUTHENTICATE `src` into `dst`. On any failure `dst` is removed and
    EncryptionError raised. Returns plaintext_sha256 and plaintext_size.
    """
    InvalidTag = _crypto()[3]
    info = read_header(src)
    if expected_key_id is not None and info["key_id"] != expected_key_id:
        raise EncryptionError("key_id_mismatch", "the file was encrypted under a different key id than recorded")
    if info["key_id"] != key.key_id:
        raise EncryptionError("wrong_key", "the key does not match the file's key id")
    with open(src, "rb") as handle:
        handle.seek(HEADER_BYTES + info["length"])
        tag = handle.read(TAG_BYTES)
    decryptor = _cipher(key, info["nonce"], tag).decryptor()
    decryptor.authenticate_additional_data(info["header"])
    digest = hashlib.sha256()
    remaining = info["length"]
    try:
        with open(src, "rb") as source, open(dst, "wb") as out:
            source.seek(HEADER_BYTES)
            while remaining > 0:
                block = source.read(min(CHUNK, remaining))
                if not block:
                    raise EncryptionError("format_invalid", "the ciphertext ended early")
                remaining -= len(block)
                plain = decryptor.update(block)
                out.write(plain)
                digest.update(plain)
            try:
                tail = decryptor.finalize()
            except InvalidTag:
                raise EncryptionError("authentication_failed",
                                      "the ciphertext or header was altered, truncated, or the key is wrong") from None
            out.write(tail)
            digest.update(tail)
    except BaseException:
        if os.path.exists(dst):
            os.remove(dst)
        raise
    return {"plaintext_sha256": digest.hexdigest(), "plaintext_size": info["length"], "key_id": info["key_id"]}
