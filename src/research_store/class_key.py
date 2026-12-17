"""
src/research_store/class_key.py
-------------------------------
M10A2 WP3: `class-key-v3`, the stable key and the kind of one class of securities, read from ONE cover
fact's class title (`dei:Security12bTitle`). Design: docs/quanonic/research/SECURITY_MASTER_V3_DESIGN.md §4.
`class-key-v3` (M10A2 independent review F2 and Q-M10A2-6) replaces `class-key-v2`, which gave one class two keys
when an issuer's covers changed wording (`Class A Common Stock` / `Common Stock, Class A`; `Shares of Common
Stock`; `Common Shares of Beneficial Interest`; `Common Stock - NYSE`; `Common Stock $.01 par`; the dangling `of`
of `Common Stock of 50 cents par value`), which closed a segment by rule (a) and opened another; and which gave
`Class A Shares` the kind `other`. Builds made with `class-key-v2` are superseded (security_master_v3.RULES).

Point in time by construction: the key and kind of a fact depend on that fact's own title only (no other
fact of the issuer, earlier or later, is read), so a key is knowable exactly when its cover is. This
replaces `class-key-v1`, which chose `primary` or per-title keys from ALL cover facts of the issuer
(a look-ahead, M10A B3 review) and split META on par-value wording.

Normalization (in order):
1. Unicode NFKC, lower case, curly quotes and dashes made plain, whitespace collapsed.
2. Par-value and nominal-value wording is removed (`par value $0.000006 per share`, `$0.000006 par value`,
   `no par value`, `without par value`, `nominal value EUR 0.01 per share`, `stated value ...`, and in v3 the bare
   `$.01 par` / `par $.01`); in v3 also a dash suffix naming an exchange (`- NYSE`, `- The Nasdaq Stock Market`).
3. The HEAD phrase is the title up to the first `,` `;` `(` or a linking word (` each `, ` representing `,
   ` consisting `, ` and associated `, ` with associated `, ` together with `, ` including `), extended by
   a directly following `class X` / `series X` segment (`Common Stock, Class A`).
4. Generic share words are unified: `common stock`, `common shares`, `common share`, `ordinary shares`,
   `capital stock`, and in v3 `(common) shares of beneficial interest` and `class X shares` -> `common`.
5. (v3) A leading `shares of` and a trailing linking word (`of`, `with`, `at`) are dropped, and every `class X` /
   `series X` designator moves to the front in the order written (`common class a` -> `class a common`), so the
   key does not depend on word order.

KIND (`class-kind` part of this rule), decided on the head phrase in this order (first match wins):
  `unit`                    unit(s)                      (also MLP "common units": not a common stock)
  `warrant_or_right`        warrant(s), right(s)
  `preferred_or_depositary` preferred, pfd, depositary/depository, ADS/ADR
  `notes_or_debt`           note(s), debenture(s), bond(s), debt, guarantee(s), senior, subordinated, `due 20xx`
  `other`                   fund-like words (ETF, ETN, fund, index, iShares, SPDR)
  `common`                  common, ordinary shares, capital stock, shares of beneficial interest
  `other`                   anything else (kept as evidence)
A missing title gives kind `untitled`. Only `common` can ever be a universe member.

KEY: the slug of the unified head phrase (`class-a-common`, `common`, `class-c-common`,
`series-a-liberty-siriusxm-common`); non-common kinds are prefixed with their kind (`preferred-...`).
A symbol change within one (CIK, key) is a rename, never a cessation (security-master-v3).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional, Tuple

RULE_VERSION = "class-key-v3"
SUPERSEDED = ("class-key-v1", "class-key-v2")
KINDS = ("common", "preferred_or_depositary", "notes_or_debt", "warrant_or_right", "unit", "other", "untitled")
MAX_KEY = 64

_MONEY = r"(?:(?:us\s*)?[$€£]|usd|eur|gbp|chf)?\s*\.?\d[\d.,]*(?:\s*(?:usd|eur|dollars?|cents?)\b)?"
_PAR_PATTERNS = (
    re.compile(r"\(?\s*(?:with\s+)?(?:a\s+)?(?:no|without)\s+(?:par|nominal)\s+value(?:\s+per\s+share)?\s*\)?"),
    # v3: the bare "par" without "value" ("$.01 par", "par $.01")
    re.compile(r"\(?\s*" + _MONEY + r"\s*par\b(?!\s+value)(?:\s+per\s+(?:share|unit))?\s*\)?"),
    re.compile(r"\(?\s*\bpar\s+(?!value)" + _MONEY + r"(?:\s+per\s+(?:share|unit))?\s*\)?"),
    re.compile(r"\(?\s*" + _MONEY + r"\s*(?:par|nominal|stated)\s+value(?:\s+per\s+(?:share|unit))?\s*\)?"),
    re.compile(r"\(?\s*(?:with\s+)?(?:a\s+)?(?:par|nominal|stated)\s+value\s*(?:of\s*)?(?:" + _MONEY + r")?"
               r"(?:\s+per\s+(?:share|unit))?\s*\)?"),
)
_HEAD_STOP = re.compile(r"[,;(]|\s(?:each|representing|consisting|and associated|with associated|together with|"
                        r"including|which|that)\s")
_DESIGNATOR = re.compile(r"\A(?:class|series)\s+[a-z0-9]{1,4}\Z")
_DESIGNATOR_ANY = re.compile(r"\b(?:class|series)\s+[a-z0-9]{1,4}\b")
_EXCHANGE_SUFFIX = re.compile(r"\s+-\s+(?:listed\s+on\s+)?(?:the\s+)?(?:nyse|nasdaq|new\s+york\s+stock\s+exchange|"
                              r"cboe|bats|iex|amex|american\s+stock\s+exchange|nyse\s+american|nyse\s+arca|nyse\s+mkt)"
                              r"\b.*\Z")
_SHARE_WORDS = (
    (re.compile(r"\b(?:common\s+)?shares?\s+of\s+beneficial\s+interest\b"), "common"),          # v3
    (re.compile(r"\bcommon\s+stock\b|\bcommon\s+shares?\b|\bordinary\s+shares?\b|\bcapital\s+stock\b"), "common"),
    (re.compile(r"\b(class\s+[a-z0-9]{1,4})\s+shares?\b"), r"\1 common"),                         # v3
)
_KIND_RULES = (
    (re.compile(r"\bunits?\b"), "unit"),
    (re.compile(r"\bwarrants?\b|\brights?\b"), "warrant_or_right"),
    (re.compile(r"\bpreferred\b|\bpref\b|\bpfd\b|\bdepositary\b|\bdepository\b|\bads\b|\badss\b|\badrs?\b"),
     "preferred_or_depositary"),
    (re.compile(r"\bnotes?\b|\bdebentures?\b|\bbonds?\b|\bdebt\b|\bguarantees?\b|\bsenior\b|\bsubordinated\b|"
                r"\bdue\s+(?:19|20)\d\d\b"), "notes_or_debt"),
    (re.compile(r"\betfs?\b|\betns?\b|\bfunds?\b|\bindex\b|\bishares\b|\bspdr\b"), "other"),
    (re.compile(r"\bcommon\b|\bshares\s+of\s+beneficial\s+interest\b"), "common"),
)
_KIND_PREFIX = {"preferred_or_depositary": "preferred", "notes_or_debt": "notes", "warrant_or_right": "warrant",
                "unit": "unit", "other": "other"}


def normalize_title(title: Optional[str]) -> str:
    """Steps 1 and 2: plain, lower-case text without par-value wording."""
    text = unicodedata.normalize("NFKC", title or "").lower()
    text = (text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
            .replace("–", "-").replace("—", "-").replace(" ", " "))
    text = re.sub(r"\s+", " ", text).strip()
    for rx in _PAR_PATTERNS:
        text = rx.sub(" ", text)
    text = re.sub(r"\(\s*\)", " ", text)
    text = _EXCHANGE_SUFFIX.sub("", re.sub(r"\s+", " ", text))
    return re.sub(r"\s+", " ", text).strip(" ,;")


def head_phrase(normalized: str) -> str:
    """Step 3: the head phrase of a normalized title (with a directly following class/series designator)."""
    text = f" {normalized} "
    match = _HEAD_STOP.search(text)
    head = text[:match.start()] if match else text
    if match and match.group(0).strip() in (",", ";"):
        rest = text[match.end():]
        nxt = re.split(r"[,;(]", rest, maxsplit=1)[0].strip()
        if _DESIGNATOR.match(nxt):
            head = f"{head} {nxt}"
    head = re.sub(r"^\s*the\s+", " ", head)
    return re.sub(r"\s+", " ", head).strip(" .,;-")


def _unify(head: str) -> str:
    for rx, word in _SHARE_WORDS:
        head = rx.sub(word, head)
    head = re.sub(r"\s+", " ", head).strip()
    head = re.sub(r"\Ashares\s+of\s+", "", head)                       # v3: "shares of common" -> "common"
    head = re.sub(r"(?:\s+(?:of|with|at))+\Z", "", head)                # v3: a dangling linking word
    designators = _DESIGNATOR_ANY.findall(head)                           # v3: designators first, as written
    if designators:
        rest = _DESIGNATOR_ANY.sub(" ", head)
        head = " ".join(designators + [rest])
    return re.sub(r"\s+", " ", head).strip()


def classify(title: Optional[str]) -> Tuple[str, str, str]:
    """(kind, key, head) of one class title. Pure; never raises."""
    if not (title or "").strip():
        return "untitled", "untitled", ""
    normalized = normalize_title(title)
    head = head_phrase(normalized) or normalized
    unified = _unify(head)
    kind = "other"
    for rx, name in _KIND_RULES:
        if rx.search(unified):
            kind = name
            break
    slug = re.sub(r"[^a-z0-9]+", "-", unified).strip("-") or "untitled"
    if kind != "common":
        slug = f"{_KIND_PREFIX.get(kind, kind)}-{slug}"
    return kind, slug[:MAX_KEY].strip("-"), head


def class_key(title: Optional[str]) -> str:
    return classify(title)[1]


def class_kind(title: Optional[str]) -> str:
    return classify(title)[0]


__all__ = ["RULE_VERSION", "SUPERSEDED", "KINDS", "classify", "class_key", "class_kind", "normalize_title", "head_phrase"]
