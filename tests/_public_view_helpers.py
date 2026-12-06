"""
Test helper (M08 Part B, owner decisions P6/P8/P10/P11).

The public payload leaves out the sections moved to the owner view and lists
them in `meta.public_view.unpublished`. The page's normalisation shim gives each
of them an empty value before any view or the sidebar reads it. A sidebar key
that is absent from the payload is therefore safe only when BOTH hold; the
"blank terminal" guards use this to stay strict about every other key.
"""

import re

_SHIM = re.compile(r"function normaliseAbsentSections\(\) \{(.*?)\n  \}\)\(\);", re.S)


def absent_but_normalised(html: str, data: dict, name: str) -> bool:
    """True when `name` is listed as unpublished AND the page's shim defines it."""
    listed = name in ((data.get("meta") or {}).get("public_view") or {}).get("unpublished", [])
    shim = _SHIM.search(html)
    if not (listed and shim):
        return False
    body = shim.group(1)
    return ('"%s"' % name) in body or ("D.%s " % name) in body
