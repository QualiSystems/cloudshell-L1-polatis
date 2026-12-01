"""Polatis TL1 emulator: a 16x16 optical switch over raw TCP (port 3082 on a device).

python -m tests.emulator.polatis_tl1 --port 3082 --transcript out.txt

Only the TL1 commands the driver sends are implemented, in the response shapes it
parses; there is no real-device capture, so the py2.7 driver is the reference and
both drivers must get the same answers. Every command is appended to --transcript.
"""

from __future__ import annotations

import argparse
import re
import socket
import threading

USER, PASSWORD = "admin", "admin"
NAME = "QA Polatis 1"  # has a space: 3.0.5 fixed name parsing for such names
SIZE = 16  # 16 ingress (1..16) x 16 egress (17..32)
SERIAL = "001234"


class Switch:
    def __init__(self):
        self.patches = {3: 19}  # ingress -> egress, one pre-existing connection
        self.lock = threading.Lock()

    def _ingress(self, p):
        return 1 <= p <= SIZE

    def _egress(self, p):
        return SIZE < p <= 2 * SIZE

    def handle(self, verb: str, tid: str, aid: str, logged_in: bool):
        """Return (status, data lines)."""
        if verb == "ACT-USER":
            return "COMPLD", []
        if not logged_in:
            return "DENY", ["   /* Privilege, login not active */"]
        if tid not in ("", f'"{NAME}"'):
            return "DENY", ["   /* Input, invalid target identifier */"]
        if verb == "RTRV-INV" and aid == "OCS":
            return "COMPLD", [f'   "OCS:,SN={SERIAL},PRODUCT=OST,DATE=2019-03-07"']
        if verb == "RTRV-NETYPE":
            return "COMPLD", ['   "POLATIS,OST-16x16,OPTICAL SWITCH,6.5.1.12"']
        if verb == "RTRV-EQPT" and aid == "SYSTEM":
            return "COMPLD", [f'   "SYSTEM:SIZE={SIZE}x{SIZE}"']
        if verb == "RTRV-PATCH":
            return "COMPLD", [f'   "{i},{e}"' for i, e in sorted(self.patches.items())]
        m = re.fullmatch(r"(\d+)&&(\d+)", aid)
        if verb in ("RTRV-PORT-POWER", "RTRV-PORT-PMON", "RTRV-PORT-SHUTTER") and m:
            ports = range(int(m.group(1)), int(m.group(2)) + 1)
            if verb == "RTRV-PORT-POWER":
                return "COMPLD", [f'   "{p}:{-1.0 - p / 10:.2f}"' for p in ports]
            if verb == "RTRV-PORT-PMON":
                return "COMPLD", [
                    f'   "{p}:{1310 if p % 2 else 1550}.00,-1.50,0.00"' for p in ports
                ]
            return "COMPLD", [f'   "{p}:OPEN"' for p in ports]
        m = re.fullmatch(r"(\d+),(\d+)", aid)
        if verb == "ENT-PATCH" and m:
            a, b = int(m.group(1)), int(m.group(2))
            ing, eg = (a, b) if self._ingress(a) else (b, a)
            if not (self._ingress(ing) and self._egress(eg)):
                return "DENY", ["   /* Input, invalid access identifier */"]
            if ing in self.patches or eg in self.patches.values():
                return "DENY", ["   /* Equipage, port already connected */"]
            self.patches[ing] = eg
            return "COMPLD", []
        if verb == "DLT-PATCH" and re.fullmatch(r"\d+(&\d+)*", aid):
            for p in map(int, aid.split("&")):
                for i, e in list(self.patches.items()):
                    if p in (i, e):
                        del self.patches[i]
            return "COMPLD", []
        return "DENY", ["   /* Input, invalid command */"]


def _response(ctag: str, status: str, lines: list[str]) -> str:
    body = "".join(f"\r\n{line}" for line in lines)
    return f"\r\n\n   {NAME} 26-12-01 10:00:00\r\nM  {ctag} {status}{body}\r\n;\r\n"


def serve(conn: socket.socket, switch: Switch, transcript: str):
    logged_in = False
    buf = ""
    with conn:
        while True:
            data = conn.recv(4096)
            if not data:
                return
            buf += data.decode(errors="replace")
            while ";" in buf:
                raw, buf = buf.split(";", 1)
                cmd = raw.strip()
                if not cmd:
                    continue
                parts = (cmd.split(":") + [""] * 4)[:4]
                verb, tid, aid, ctag = (p.strip() for p in parts)
                with switch.lock:
                    shown = (
                        cmd.replace(PASSWORD, "<password>")
                        if verb == "ACT-USER"
                        else cmd
                    )
                    with open(transcript, "a", encoding="utf-8") as f:
                        f.write(shown + ";\n")
                    if verb == "ACT-USER":
                        ok = cmd == f"ACT-USER::{USER}:{ctag}::{PASSWORD}"
                        status, lines = (
                            ("COMPLD", [])
                            if ok
                            else ("DENY", ["   /* Privilege, illegal user identity */"])
                        )
                        logged_in = ok
                    else:
                        status, lines = switch.handle(verb, tid, aid, logged_in)
                conn.sendall(_response(ctag, status, lines).encode())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--transcript", required=True)
    a = p.parse_args()
    open(a.transcript, "w").close()
    switch = Switch()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", a.port))
    sock.listen(10)
    while True:
        conn, _ = sock.accept()
        threading.Thread(
            target=serve, args=(conn, switch, a.transcript), daemon=True
        ).start()


if __name__ == "__main__":
    main()
