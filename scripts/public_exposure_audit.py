"""
scripts/public_exposure_audit.py
---------------------------------
M08 (A9.3, owner decision D-M08-5): scan the GENERATED PUBLIC files that GitHub
Pages serves from `docs/` for protected identifiers, secrets and account
identifiers, and report COUNTS AND LOCATIONS ONLY.

What it reads
  * an explicit allowlist of generated public files (`ALLOWLIST`), or the
    allowlisted files below `--root`; nothing else. `docs/recovery/` and
    `docs/QUANT_MODELS_V4_*` are refused even if named.
  * for the dashboard page, the embedded data (`var D = {...};`) is parsed as
    JSON and walked, so a hit is located by its JSON path (list indices
    collapsed to `[*]`); the rest of the page (layout and code) is located by
    line number and reported as `template`.

What it prints
  file, location (JSON path or line), pattern NAME, count. Never a matched
  value, never surrounding text. Exit 0 = no NEVER-class hit, 1 = at least one,
  2 = usage error / refused path.

Where the patterns come from
  `src/safety/protected_content.py` (the M05/M06 protection rule): the protected
  predictors, the d20/d60 label prefixes, the anchor-v2 label names and suffix,
  the protected-experiment markers, the protected windows and horizon days. The
  secret / account / e-mail patterns are generic shapes.

Usage
  python scripts/public_exposure_audit.py                  # the allowlist under the repository
  python scripts/public_exposure_audit.py --root <dir>     # the same names under another root (a copy)
  python scripts/public_exposure_audit.py --file <html>    # one file (e.g. the local owner view)
  python scripts/public_exposure_audit.py --sizes          # A9.4.4: byte counts only (see `sizes`)
  add --json for machine-readable output.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from src.safety import protected_content as pc  # noqa: E402
from src.safety.public_exposure import EXPOSURE_RULE_VERSION, scan_text  # noqa: E402

AUDIT_VERSION = "public-exposure-audit-v1"

#: Generated public files served by Pages (relative to the root). Static assets
#: and data files the dashboard generator may write are listed by prefix.
ALLOWLIST = ("docs/index.html", "docs/signals.html")
ALLOWLIST_PREFIXES = ("docs/assets/", "docs/data/")
ALLOWLIST_SUFFIXES = (".html", ".js", ".json", ".css")
#: Never read, whatever the caller names.
REFUSED = re.compile(r"(^|/)docs/recovery(/|$)|(^|/)QUANT_MODELS_V4_", re.I)


def _refused(rel: str) -> bool:
    return bool(REFUSED.search(rel.replace("\\", "/")))


def allowlisted_files(root: str) -> List[str]:
    found = [p for p in ALLOWLIST if os.path.isfile(os.path.join(root, p))]
    for prefix in ALLOWLIST_PREFIXES:
        base = os.path.join(root, prefix)
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            rel = prefix + name
            if name.lower().endswith(ALLOWLIST_SUFFIXES) and os.path.isfile(os.path.join(root, rel)):
                found.append(rel)
    return [p for p in found if not _refused(p)]


def audit(root: str, files: Optional[List[str]] = None) -> Dict[str, Any]:
    targets = files if files is not None else allowlisted_files(root)
    results: List[Dict[str, Any]] = []
    for rel in targets:
        if _refused(rel):
            raise ValueError(f"refused path (protected): {rel}")
        path = rel if os.path.isabs(rel) else os.path.join(root, rel)
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        for (where, name, cls), count in sorted(scan_text(text).items()):
            results.append({"file": rel.replace("\\", "/") if not os.path.isabs(rel) else os.path.basename(rel),
                            "location": where, "pattern": name, "class": cls, "count": count})
    never = sum(r["count"] for r in results if r["class"] == "NEVER")
    return {"audit_version": AUDIT_VERSION, "rule": pc.PROTECTED_CONTENT_VERSION,
            "exposure_rule": EXPOSURE_RULE_VERSION,
            "files": [t.replace("\\", "/") if not os.path.isabs(t) else os.path.basename(t) for t in targets],
            "hits": results, "never_class_hits": never,
            "info_hits": sum(r["count"] for r in results if r["class"] == "INFO")}


#: Top-level payload keys are fixed names in the generator code; anything else is pooled.
_KEY = re.compile(r"^[a-z_]{1,40}$")


def sizes(root: str, files: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    A9.4.4: page weight, as BYTE COUNTS ONLY -- per file the raw size, the gzip
    size (level 6, what a web server typically sends), and for the dashboard page
    the layout/code part, the embedded data as written, the same data
    re-serialised compactly (`separators=(",", ":")`), and the compact size of
    each top-level payload key (fixed names from the generator). No value is
    returned or printed.
    """
    from src.safety.public_exposure import DATA_LINE
    targets = files if files is not None else allowlisted_files(root)
    out: List[Dict[str, Any]] = []
    for rel in targets:
        if _refused(rel):
            raise ValueError(f"refused path (protected): {rel}")
        path = rel if os.path.isabs(rel) else os.path.join(root, rel)
        with open(path, "rb") as fh:
            raw = fh.read()
        item: Dict[str, Any] = {"file": rel.replace("\\", "/") if not os.path.isabs(rel) else os.path.basename(rel),
                                "raw_bytes": len(raw), "gzip_bytes": len(gzip.compress(raw, compresslevel=6))}
        text = raw.decode("utf-8", errors="replace")
        for line in text.splitlines():
            match = DATA_LINE.match(line)
            if not match:
                continue
            blob = match.group(1)
            data = json.loads(blob)
            compact = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
            item["data_bytes"] = len(blob.encode("utf-8"))
            item["template_bytes"] = len(raw) - item["data_bytes"]
            item["data_compact_bytes"] = len(compact.encode("utf-8"))
            keys: Dict[str, int] = {}
            for key, value in (data.items() if isinstance(data, dict) else []):
                name = key if _KEY.match(str(key)) else "(other)"
                keys[name] = keys.get(name, 0) + len(json.dumps(value, ensure_ascii=False,
                                                                separators=(",", ":")).encode("utf-8"))
            item["data_keys_compact_bytes"] = dict(sorted(keys.items(), key=lambda kv: -kv[1]))
            break
        out.append(item)
    return {"audit_version": AUDIT_VERSION, "files": out}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Count protected identifiers in generated public files.")
    parser.add_argument("--root", default=REPO_ROOT, help="root holding docs/ (default: the repository)")
    parser.add_argument("--file", action="append", help="scan only this file (repeatable)")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--sizes", action="store_true", help="print byte counts only (A9.4.4), no scan")
    args = parser.parse_args(argv)
    if args.sizes:
        try:
            report = sizes(args.root, args.file)
        except ValueError as exc:
            print(f"REFUSED: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(report, indent=1))
        return 0
    try:
        report = audit(args.root, args.file)
    except ValueError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=1, sort_keys=True))
    else:
        print(f"{AUDIT_VERSION} ({report['rule']}): {len(report['files'])} file(s): {', '.join(report['files'])}")
        for r in report["hits"]:
            print(f"  [{r['class']}] {r['file']} :: {r['location']} :: {r['pattern']} x{r['count']}")
        print(f"NEVER-class hits: {report['never_class_hits']}   INFO hits: {report['info_hits']}")
    return 1 if report["never_class_hits"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
