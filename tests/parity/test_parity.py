"""py3 driver must behave exactly like the shipped py2.7 driver (master, 3.0.5).

Both run as real driver processes against the same emulated Polatis switch (TL1 over
TCP); every L1 response and the TL1 command stream the switch received must match.

Needs the baseline checked out and a py2.7 env with the 3.0.5 packages:
    git worktree add ../polatis-master origin/master
    POLATIS_PY27=<py2.7 python>  (default .venv27)
Skipped when either is missing. Point POLATIS_PY3/POLATIS_SRC at an installed
release (Drivers/cloudshell-L1-polatis) to test the zip instead of the repo.
"""

from __future__ import annotations

import os
import re
import sys

import pytest

from tests.parity.l1_harness import REPO, Run

PY27 = os.environ.get(
    "POLATIS_PY27", os.path.join(REPO, ".venv27", "Scripts", "python.exe")
)
BASELINE = os.environ.get(
    "POLATIS_BASELINE", os.path.join(REPO, "..", "polatis-master")
)
NEW_PY = os.environ.get("POLATIS_PY3", sys.executable)
NEW_SRC = os.environ.get("POLATIS_SRC", REPO)

pytestmark = pytest.mark.skipif(
    not (os.path.isfile(PY27) and os.path.isdir(os.path.join(BASELINE, "polatis"))),
    reason="py2.7 baseline driver not available",
)

IP = "127.0.0.1"


def p(port: int) -> str:
    return f"{IP}/{port}"


LOGIN = ("Login", [("Address", IP), ("User", "admin"), ("Password", "admin")])
AUTOLOAD = ("GetResourceDescription", [("Address", IP)])
NOT_IMPLEMENTED = [
    ("MapTap", [("SrcPort", p(1)), ("DstPort", p(20))]),
    (
        "SetSpeedManual",
        [("SrcPort", p(1)), ("DstPort", p(20)), ("Speed", "1"), ("Duplex", "full")],
    ),
    ("GetAttributeValue", [("Address", p(1)), ("Attribute", "Port Speed")]),
    (
        "SetAttributeValue",
        [("Address", p(1)), ("Attribute", "Port Speed"), ("Value", "1")],
    ),
]

# switch: 16 ingress (1..16) x 16 egress (17..32), patch 3->19 exists
SCENARIOS = {
    "physical": [
        ("Login", [("Address", IP), ("User", "admin"), ("Password", "wrong")]),
        LOGIN,
        AUTOLOAD,
        ("GetStateId", []),
        ("SetStateId", [("StateId", "cs-sync-42")]),
        ("MapBidi", [("MapPort_A", p(1)), ("MapPort_B", p(20))]),
        ("MapBidi", [("MapPort_A", p(2)), ("MapPort_B", p(5))]),  # two ingress: DENY
        ("MapBidi", [("MapPort_A", p(3)), ("MapPort_B", p(21))]),  # 3 in use: DENY
        ("MapUni", [("SrcPort", p(4)), ("DstPort", p(22))]),  # not in physical mode
        AUTOLOAD,
        ("MapClearTo", [("SrcPort", p(1)), ("DstPort", p(20))]),
        ("MapClear", [("MapPort", p(3))]),
        *NOT_IMPLEMENTED,
        AUTOLOAD,
    ],
    # LOGICAL: port N is the pair (ingress N, egress N+16)
    "logical": [
        LOGIN,
        AUTOLOAD,
        ("MapBidi", [("MapPort_A", p(1)), ("MapPort_B", p(2))]),
        ("MapUni", [("SrcPort", p(4)), ("DstPort", p(5)), ("DstPort", p(6))]),
        AUTOLOAD,
        ("MapClearTo", [("SrcPort", p(4)), ("DstPort", p(5))]),
        AUTOLOAD,
        # MapClear is not here: 3.0.5 crashes on it in LOGICAL mode, see test_py3_driver
    ],
}


def _py2_log(log: str) -> str:
    """py2 errors are str(('Class', 'msg')); py3 drops the tuple dump."""
    m = re.fullmatch(r"\('\w+', '(.*)'\)", log)
    return m.group(1) if m else log


def _same(old: dict, new: dict) -> bool:
    return old == new or dict(old, Log=_py2_log(old.get("Log", ""))) == new


_cache: dict = {}


def results(which: str, variant: str):
    key = (which, variant)
    if key not in _cache:
        python, src = (PY27, BASELINE) if which == "old" else (NEW_PY, NEW_SRC)
        with Run(python, src, port_mode=variant.upper()) as run:
            responses = [run.send(n, *prm) for n, prm in SCENARIOS[variant]]
            _cache[key] = (responses, run.switch_commands(), run.workdir)
    return _cache[key]


@pytest.mark.parametrize("variant", SCENARIOS)
def test_responses_match_py2_driver(variant):
    old, _, old_dir = results("old", variant)
    new, _, new_dir = results("new", variant)
    steps = SCENARIOS[variant]
    diffs = [
        f"step {i}: {steps[i][0]}\n  py2: {o}\n  py3: {n}"
        for i, (o, n) in enumerate(zip(old, new))
        if not _same(o, n)
    ]
    assert not diffs, f"logs: {old_dir} vs {new_dir}\n" + "\n".join(diffs)


@pytest.mark.parametrize("variant", SCENARIOS)
def test_switch_receives_same_commands(variant):
    _, old, _ = results("old", variant)
    _, new, _ = results("new", variant)
    assert new == old


def test_baseline_is_not_trivially_failing():
    """Guard: if the baseline itself fails everything, parity proves nothing."""
    old, cmds, _ = results("old", "physical")
    assert [r["success"] for r in old[1:3]] == ["true", "true"]
    assert old[5]["success"] == "true"
    assert any(c.startswith("ENT-PATCH:") for c in cmds)
