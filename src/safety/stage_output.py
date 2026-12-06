"""
src/safety/stage_output.py
--------------------------
M08 Part B (owner decision P21): the pipeline stages print into the PUBLIC
GitHub Actions log. A line that names protected content -- the protected
predictor, a protected label, a protected experiment, or a protected window
standing as a table key -- is replaced in the PRINTED output by a short
"withheld" marker.

  * Output only. Stored data, computations, exit codes and stage behaviour are
    unchanged: the filter wraps `sys.stdout` / `sys.stderr` of the process and
    nothing else.
  * The identifiers come from the code's own definitions
    (`protected_content` through the NEVER patterns of `public_exposure`), never
    from literals here.
  * Guard notices pass unchanged: a line that documents that a guard excluded
    protected content (stage 8's `predictori protejati exclusi: ...`) names it
    on purpose, and the name is already public in the code.
  * Child processes that write to the file descriptors directly are not
    covered (no pipeline stage starts one that prints such tables).
  * B9 review (F4, F5): the traceback of an uncaught exception and the text of
    a message exit (`SystemExit("text")`) are printed through the filter too,
    and a write error that the line buffering deferred is raised again when
    nothing else is failing, so the exit code is what it was without the filter.

Use it only around a stage's `main()` when run as a script:

    if __name__ == "__main__":
        with public_stage_output():
            raise SystemExit(main())
"""

from __future__ import annotations

import contextlib
import io
import logging
import re
import sys
import traceback
from typing import Iterator, List, Optional, Tuple

from src.safety import protected_content as pc
from src.safety import public_exposure as pe

STAGE_OUTPUT_FILTER_VERSION = "stage-output-filter-v1"
WITHHELD_LINE = "[line withheld from the public log: protected identifier]"

#: The NEVER patterns that name the protected study (secrets, accounts, e-mail
#: addresses and paths are other guards' business and do not occur in stage tables).
_PROTECTED_PATTERN_NAMES = ("protected_predictor", "protected_label_name", "anchor_v2_label",
                            "protected_experiment_id")
_PATTERNS = [rx for name, rx in pe.NEVER_PATTERNS if name in _PROTECTED_PATTERN_NAMES]
#: A protected window as a standalone token (a per-window table key such as
#: "  d20   0.018"). Lookback features such as `volume_zscore_20d` are not
#: matched: they are joined to the token by `_` or `.`.
_WINDOW = re.compile(r"(?<![A-Za-z0-9_.])(?:%s)(?![A-Za-z0-9_.])" % "|".join(
    re.escape(w) for w in sorted(pc.EXCLUDED_WINDOWS, key=len, reverse=True)), re.I)
#: Guard notices that name protected content ON PURPOSE (owner addendum P21.3).
GUARD_NOTICE_MARKERS = ("predictori protejati exclusi:",)


def protected_line(line: str) -> bool:
    """True when `line` names protected content and is not a guard notice."""
    if any(marker in line for marker in GUARD_NOTICE_MARKERS):
        return False
    return any(rx.search(line) for rx in _PATTERNS) or bool(_WINDOW.search(line))


def filter_text(text: str) -> Tuple[str, int]:
    """(`text` with every protected line replaced by the marker, number replaced). Line endings kept."""
    out: List[str] = []
    withheld = 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        if protected_line(body):
            out.append(WITHHELD_LINE + line[len(body):])
            withheld += 1
        else:
            out.append(line)
    return "".join(out), withheld


class FilteredStream(io.TextIOBase):
    """A text stream that passes complete lines through `filter_text`."""

    def __init__(self, raw):
        super().__init__()
        self._raw = raw
        self._pending = ""
        self.withheld = 0

    def writable(self) -> bool:
        return True

    def write(self, s: str) -> int:
        self._pending += s
        cut = max(self._pending.rfind("\n"), self._pending.rfind("\r"))
        if cut >= 0:
            ready, self._pending = self._pending[:cut + 1], self._pending[cut + 1:]
            text, n = filter_text(ready)
            self.withheld += n
            self._raw.write(text)
        return len(s)

    def flush(self) -> None:
        if self._pending:
            text, n = filter_text(self._pending)
            self.withheld += n
            self._pending = ""
            self._raw.write(text)
        self._raw.flush()

    @property
    def encoding(self) -> Optional[str]:            # type: ignore[override]
        return getattr(self._raw, "encoding", None)

    def isatty(self) -> bool:
        return bool(getattr(self._raw, "isatty", lambda: False)())

    def fileno(self) -> int:
        return self._raw.fileno()


def _stream_handlers():
    """Every logging StreamHandler (root and named loggers)."""
    loggers = [logging.getLogger()] + [lg for lg in logging.Logger.manager.loggerDict.values()
                                       if isinstance(lg, logging.Logger)]
    for lg in loggers:
        for handler in list(lg.handlers):
            if isinstance(handler, logging.StreamHandler) and not isinstance(handler, logging.FileHandler):
                yield handler


def _filtered_excepthook(exc_type, exc, tb) -> None:
    """Print an uncaught exception's traceback through the filter (B9 review F4)."""
    text, _withheld = filter_text("".join(traceback.format_exception(exc_type, exc, tb)))
    sys.stderr.write(text)
    sys.stderr.flush()


@contextlib.contextmanager
def public_stage_output() -> Iterator[Tuple[FilteredStream, FilteredStream]]:
    """
    Filter this process's printed output (stdout and stderr) for the duration.
    Logging handlers bound to the original streams at import time (modules that
    call `logging.basicConfig` on import) are re-pointed too, and restored after.
    """
    old_out, old_err = sys.stdout, sys.stderr
    out, err = FilteredStream(old_out), FilteredStream(old_err)
    swapped = []
    for handler in _stream_handlers():
        target = out if handler.stream is old_out else err if handler.stream is old_err else None
        if target is not None:
            swapped.append((handler, handler.stream))
            handler.stream = target
    sys.stdout, sys.stderr = out, err
    # The interpreter prints an uncaught exception after this block has restored the
    # streams, so the filtered hook stays in place when one escapes (B9 review F4).
    old_hook = sys.excepthook
    sys.excepthook = _filtered_excepthook
    escaping: Optional[BaseException] = None
    try:
        yield out, err
    except SystemExit as exc:
        if exc.code is None or isinstance(exc.code, int):
            escaping = exc
            raise
        # A message exit: Python prints the text to stderr and exits with 1. Same here,
        # with the text through the filter.
        err.write(f"{exc.code}\n")
        escaping = SystemExit(1)
        raise escaping from None
    except BaseException as exc:
        escaping = exc
        raise
    finally:
        flush_error: Optional[Exception] = None
        for stream in (out, err):
            try:
                stream.flush()
            except Exception as exc:  # noqa: BLE001 -- restore the streams first, then report
                flush_error = flush_error or exc
        sys.stdout, sys.stderr = old_out, old_err
        for handler, stream in swapped:
            handler.stream = stream
        if escaping is None or isinstance(escaping, SystemExit):
            sys.excepthook = old_hook
            if flush_error is not None:
                # B9 review F5: without the filter this write error would have been
                # raised by the print itself, so raise it here, not swallow it.
                raise flush_error
