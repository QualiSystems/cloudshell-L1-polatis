"""py3 driver behaviour that differs from 3.0.5 on purpose."""

from __future__ import annotations

import sys

from tests.parity.l1_harness import REPO, Run

IP = "127.0.0.1"
LOGIN = ("Login", [("Address", IP), ("User", "admin"), ("Password", "admin")])


def test_map_clear_in_logical_mode():
    # 3.0.5 did "&".join() on ints and failed with TypeError before reaching the switch
    steps = [
        LOGIN,
        ("MapBidi", [("MapPort_A", f"{IP}/1"), ("MapPort_B", f"{IP}/2")]),
        ("MapClear", [("MapPort", f"{IP}/1")]),
    ]
    with Run(sys.executable, REPO, port_mode="LOGICAL") as run:
        responses = [run.send(n, *p) for n, p in steps]
        commands = run.switch_commands()
    assert [r["success"] for r in responses] == ["true"] * 3, responses
    assert any(
        c.startswith('DLT-PATCH:"QA Polatis 1":1&17:') for c in commands
    ), commands
