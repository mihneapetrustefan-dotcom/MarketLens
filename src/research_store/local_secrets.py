"""
src/research_store/local_secrets.py
-----------------------------------
Runtime loading of the owner's local secret files (M09, §2.4, D10).

The files live in `$env:USERPROFILE\\Documents\\marketlens\\_secrets\\` (outside the
repository) and are created by the owner at gate G1:

* `alpaca.env`       -- `ALPACA_API_KEY_ID`, `ALPACA_API_SECRET_KEY`
* `sec_contact.env`  -- `QUANONIC_SEC_CONTACT_EMAIL`

Rules: values are loaded only when a live call is about to be made; they are wrapped
in `Secret`, whose `str()` and `repr()` are `[REDACTED]`; an error names the missing
VARIABLE or file, never a value; `file_status` reports metadata only.
"""

from __future__ import annotations

import pathlib
import re
from typing import Dict, Iterable

from src.research_store import location

ALPACA_FILE = "alpaca.env"
ALPACA_KEYS = ("ALPACA_API_KEY_ID", "ALPACA_API_SECRET_KEY")
SEC_CONTACT_FILE = "sec_contact.env"
SEC_CONTACT_KEY = "QUANONIC_SEC_CONTACT_EMAIL"

_LINE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
_EMAIL = re.compile(r"^[^@\s<>\"']+@[^@\s<>\"']+\.[A-Za-z]{2,}$")


class MissingSecretError(SystemExit):
    """A required secret is missing or malformed. Exit code 3; the message never holds a value."""

    def __init__(self, message: str):
        super().__init__(3)
        self.message = message

    def __str__(self) -> str:
        return self.message


class Secret:
    """A secret value that never prints itself."""

    __slots__ = ("_value",)

    def __init__(self, value: str):
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __str__(self) -> str:
        return "[REDACTED]"

    __repr__ = __str__

    def __bool__(self) -> bool:
        return bool(self._value)


def file_status(name: str, directory=None) -> dict:
    """Metadata only: does the file exist, and is it non-empty. The file is never opened."""
    path = pathlib.Path(directory or location.secrets_dir()) / name
    exists = path.is_file()
    return {"file": name, "exists": exists, "non_empty": bool(exists and path.stat().st_size > 0)}


def _parse(path: pathlib.Path) -> Dict[str, str]:
    values = {}
    with open(path, "r", encoding="utf-8-sig") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            match = _LINE.match(line)
            if not match:
                continue
            value = match.group(2)
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            values[match.group(1)] = value
    return values


def load(name: str, keys: Iterable[str], directory=None) -> Dict[str, Secret]:
    path = pathlib.Path(directory or location.secrets_dir()) / name
    keys = tuple(keys)
    if not path.is_file():
        raise MissingSecretError(f"missing secret file _secrets/{name} (needs {', '.join(keys)})")
    values = _parse(path)
    out = {}
    for key in keys:
        value = values.get(key, "")
        if not value or value.startswith("<") or value.lower() in ("changeme", "placeholder"):
            raise MissingSecretError(f"missing or placeholder value for {key} in _secrets/{name}")
        out[key] = Secret(value)
    return out


def load_alpaca(directory=None) -> Dict[str, Secret]:
    return load(ALPACA_FILE, ALPACA_KEYS, directory)


def load_sec_contact(directory=None) -> Secret:
    value = load(SEC_CONTACT_FILE, (SEC_CONTACT_KEY,), directory)[SEC_CONTACT_KEY]
    if not _EMAIL.match(value.reveal()):
        raise MissingSecretError(f"{SEC_CONTACT_KEY} in _secrets/{SEC_CONTACT_FILE} is not an e-mail address")
    return value


def scrub(text: str, secrets: Iterable[Secret]) -> str:
    """Replace any secret value in `text` with [REDACTED] (defence in depth for messages)."""
    for secret in secrets:
        if secret and secret.reveal():
            text = text.replace(secret.reveal(), "[REDACTED]")
    return text


__all__ = ["Secret", "MissingSecretError", "file_status", "load", "load_alpaca", "load_sec_contact", "scrub",
           "ALPACA_KEYS", "SEC_CONTACT_KEY", "ALPACA_FILE", "SEC_CONTACT_FILE"]
