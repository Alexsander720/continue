"""Little Nightmares Enhanced Edition (2149010): the slots of the first game, in a folder of their own.

The program has the same class of save, and its open files the same levels and the same things under the same names
(games/little_nightmares/proof.md). Each of the two games shows only its own slots.
"""
import os
from pathlib import Path

from ddsaves._common import newest, proton_user
from ddsaves.little_nightmares import SLOTS, find as find_slot, read_slot

APPID = 2149010
SUB = "Little Nightmares Enhanced Edition/Saved/SaveGames"


def find(path_or_dir=None):
    if path_or_dir is not None:
        return find_slot(path_or_dir)
    roots = [Path(os.environ["LOCALAPPDATA"])] if os.environ.get("LOCALAPPDATA") else []
    roots += [user / "AppData/Local" for user in proton_user(APPID)]
    return newest(slot for root in roots for slot in (root / SUB).glob(SLOTS))


def read(path_or_dir=None):
    return read_slot(find(path_or_dir))
