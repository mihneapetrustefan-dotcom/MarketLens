"""
tests/safety/test_m05_action_pinning.py
------------------------------------------
Mission M05, P7 (QB-010 remainder, O-M04-6): every third-party action is
pinned to a full 40-hex commit SHA with its tag as a comment, and the pin
edits changed nothing else -- in particular no `on:` trigger, schedule or
`concurrency` group (OG-3).

The SHAs were resolved on 2026-12-01 with
`git ls-remote https://github.com/<owner>/<action>.git refs/tags/<tag> refs/tags/<tag>^{}`
(no peeled entry was returned: the three tags are lightweight tags that name
a commit directly). None is invented; DEFERRED_ACTIONS lists any reference
that could not be resolved (none).

`FROZEN_TRIGGERS` fingerprints, per workflow, the text of every `on:` and
`concurrency:` block as it stands at HEAD 50e0517 (before P7). The existing
`test_schedules_and_concurrency_groups_are_unchanged` needs `git show HEAD:`
and therefore cannot run in a copy without `.git`; this check can.
"""

import hashlib
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")

#: owner/action -> (commit SHA, tag in the comment, exact release with that SHA).
#: M08 (A6, owner decision D-M08-10): upgraded from the Node-20 releases of M05
#: (checkout v4.4.0 11d5960a…, setup-python v5.6.0 a26af69b…, upload-artifact
#: v4.6.2 ea165f8d…) to the latest Node-24 releases, resolved on 2026-12-04 the
#: same way (lightweight tags; each SHA confirmed a commit object). Manifest:
#: docs/quanonic/ci/ACTIONS_PINS.md (tests/safety/test_m08_actions_manifest.py).
PINNED_ACTIONS = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7", "v7.0.1"),
    "actions/setup-python": ("6d4fd22b20465ccc0f7354476588e8df7c9ca0e0", "v7", "v7.1.0"),
    "actions/upload-artifact": ("cf430e030ddbb5b0abf93d22962f4752f3646cd9", "v7", "v7.0.2"),
}
#: References left on a tag because the SHA could not be established (none in M05).
DEFERRED_ACTIONS = {}

FROZEN_TRIGGERS = {
    # M08 (A7): new manual workflow; its `on:` / `concurrency:` text is frozen as created.
    "alert-selftest.yml": "942e70e6fb22cf76",
    "archive_articles.yml": "8f33e124f35407fb",
    "backfill_article_entities.yml": "a5db54df570e373e",
    "bootstrap_db_publication.yml": "6f158ae0f629620e",
    "build_event_studies.yml": "1a9cb7587f226f40",
    "build_research_observations.yml": "74dcddc57a52c48a",
    "cache_price_candles.yml": "a90ee09551b6f8a5",
    "compute_features.yml": "49542bbf1e0a1641",
    "daily.yml": "7a7f7cf1d6fd5fd8",
    "evaluate_portfolio_risk.yml": "2e1a6ef0b921dc55",
    "evaluate_signals.yml": "cb3d9618d6eecace",
    "fuse_events.yml": "b3d9d9a2b55c321f",
    "generate_signals.yml": "97aefd11ea21c76c",
    "migrate_db_to_release.yml": "d1cf680f235370ae",
    "migrate_phase1.yml": "cb3d9618d6eecace",
    "monthly_backfill.yml": "cb3d9618d6eecace",
    "pipeline.yml": "7e205147cbea627d",
    "populate_events.yml": "245ee74f07f8a4dc",
    "predict.yml": "6cec6d3076b919fe",
    "rebuild_dashboard.yml": "cb3d9618d6eecace",
    "reduce_db_size.yml": "cb3d9618d6eecace",
    "run_backtest.yml": "0e2099eb49b9cc3b",
    "run_paper_session.yml": "d91879d8d2ad161f",
    "run_trading_loop.yml": "c379211e4f355f4a",
    "test_email.yml": "02027503923d6232",
    "tests.yml": "bfa611c996966af9",
    "train_models.yml": "8617cf98c43fb5f5",
    "verify_phases.yml": "02027503923d6232",
    "version_comparison.yml": "e57b5d3d2f9c79e5",
}

USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)(.*)$")


def _workflows():
    return sorted(n for n in os.listdir(WORKFLOWS) if n.endswith((".yml", ".yaml")))


def _text(name):
    with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
        return handle.read()


def trigger_blocks(text):
    """The text of every `on:` / `concurrency:` block (top level or job level), line endings normalised."""
    lines = text.replace("\r\n", "\n").split("\n")
    out, i = [], 0
    while i < len(lines):
        match = re.match(r"^(\s*)(on|concurrency):(.*)$", lines[i])
        if not match:
            i += 1
            continue
        indent, block, j = len(match.group(1)), [lines[i]], i + 1
        while j < len(lines) and (lines[j].strip() == "" or len(lines[j]) - len(lines[j].lstrip()) > indent):
            block.append(lines[j])
            j += 1
        out.append("\n".join(block).rstrip())
        i = j
    return out


def fingerprint(text):
    return hashlib.sha256("\n---\n".join(trigger_blocks(text)).encode("utf-8")).hexdigest()[:16]


class TestActionPinning(unittest.TestCase):
    def test_every_third_party_action_is_pinned_to_a_sha_with_its_tag(self):
        seen = 0
        for name in _workflows():
            for line in _text(name).splitlines():
                match = USES.match(line)
                if not match:
                    continue
                ref, rest = match.group(1), match.group(2)
                if ref.startswith("./"):
                    continue                                   # local actions are exempt
                action, _, version = ref.partition("@")
                seen += 1
                if action in DEFERRED_ACTIONS:
                    continue
                self.assertIn(action, PINNED_ACTIONS, (name, line))
                sha, tag, _release = PINNED_ACTIONS[action]
                self.assertRegex(version, r"^[0-9a-f]{40}$", (name, line))
                self.assertEqual(version, sha, (name, line))
                self.assertEqual(rest.strip(), f"# {tag}", (name, line))
        self.assertEqual(seen, 58)   # M08: + alert-selftest.yml (checkout, setup-python)

    def test_no_sha_is_malformed_or_duplicated_per_action(self):
        for action, (sha, tag, release) in PINNED_ACTIONS.items():
            self.assertRegex(sha, r"^[0-9a-f]{40}$")
            self.assertTrue(release.startswith(tag + "."), action)


class TestTriggersUnchanged(unittest.TestCase):
    def test_the_workflow_set_is_the_frozen_one(self):
        self.assertEqual(_workflows(), sorted(FROZEN_TRIGGERS))

    def test_triggers_schedules_and_concurrency_equal_head(self):
        for name in _workflows():
            self.assertEqual(fingerprint(_text(name)), FROZEN_TRIGGERS[name], name)

    def test_the_fingerprint_sees_a_schedule_change(self):
        text = _text("pipeline.yml")
        self.assertNotEqual(fingerprint(text.replace("0 2 * * 0", "0 3 * * 0")), FROZEN_TRIGGERS["pipeline.yml"])
        self.assertNotEqual(fingerprint(text.replace("group: marketlens-data-write", "group: other")),
                            FROZEN_TRIGGERS["pipeline.yml"])


if __name__ == "__main__":
    unittest.main()
