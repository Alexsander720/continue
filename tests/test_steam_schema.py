"""tools/steam_schema.py on a small list of achievements made here."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import steam_schema  # noqa: E402


def text(key, value):
    return b"\1" + key + b"\0" + value.encode() + b"\0"


class Schema(unittest.TestCase):
    raw = (b"\0" b"367520\0" b"\0" b"stats\0" b"\0" b"1\0" b"\0" b"bits\0" b"\0" b"0\0" + text(b"name", "CHARMED") + b"\2bit\0\5\0\0\0"
           b"\0display\0" b"\0name\0" + text(b"english", "Charmed ") + b"\x08\0desc\0" + text(b"english", "Acquire your first Charm")
           + b"\x08" * 8)

    def test_an_achievement(self):
        said = steam_schema.achievements(self.raw)["CHARMED"]
        self.assertEqual(said["en"], ("Charmed", "Acquire your first Charm"))
        self.assertEqual(said["ru"], ("", ""))                                    # Steam has no text in this language
        self.assertEqual(set(said), set(steam_schema.LANGUAGES) - {"uk"})

    def test_an_unknown_kind_and_a_cut_file(self):
        with self.assertRaisesRegex(ValueError, "kind 9"):
            steam_schema.binary_vdf(b"\x09x\0")
        with self.assertRaises((ValueError, IndexError)):
            steam_schema.achievements(self.raw[:-9])


if __name__ == "__main__":
    unittest.main()
