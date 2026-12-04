"""Verify unencrypted Dispatch totals (8 episodes, 13 shifts) without touching encrypted .pak files.

Card facts are pure numeric counters labeled via Continue?'s 7-language _labels.json.
When given a Dispatch install root, verifies Ep101..Ep108 in Master.strings.bank and
EShiftName::Shift_1..Shift_8c in Dispatch-Win64-Shipping.exe.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re


def inspect_install(install_dir: Path) -> dict:
    exe = install_dir / "Dispatch/Binaries/Win64/Dispatch-Win64-Shipping.exe"
    bank = install_dir / "Dispatch/Content/FMOD/Desktop/Master.strings.bank"
    shifts: list[str] = []
    episodes: list[str] = []
    sources: dict[str, dict] = {}
    if exe.is_file():
        raw = exe.read_bytes()
        sources["shipping_exe"] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        shifts = sorted(
            {m.group(0).decode("ascii") for m in re.finditer(rb"EShiftName::Shift_[0-9][a-z]?", raw)}
        )
    if bank.is_file():
        raw_b = bank.read_bytes()
        sources["master_strings_bank"] = {"bytes": len(raw_b), "sha256": hashlib.sha256(raw_b).hexdigest()}
        episodes = sorted({m.group(0).decode("ascii") for m in re.finditer(rb"Ep10[1-8]", raw_b)})
    return {"episodes": episodes, "shifts": shifts, "_source": sources}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("install_dir", nargs="?", type=Path, help="Optional Dispatch installation directory")
    args = ap.parse_args()
    if args.install_dir:
        print(json.dumps(inspect_install(args.install_dir), indent=2))
    else:
        print("Numeric facts use Continue? _labels.json; encrypted .pak files are never accessed.")


if __name__ == "__main__":
    main()
