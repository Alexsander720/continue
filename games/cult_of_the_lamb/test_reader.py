"""Portable known-answer and independently mapped local golden tests."""
import json
from pathlib import Path
import struct
import tempfile
import unittest
try:
    from . import reader
except ImportError:
    import reader


def metadata(day=12, followers=3, seconds=3661.5):
    return ["synthetic", followers, 2, 1, day, 1, seconds] + [False] * 14 + [0] * 5 + [False] * 3 + ["synthetic", False]


def pack(value):
    if value is None:
        return b"\xc0"
    if isinstance(value, bool):
        return b"\xc3" if value else b"\xc2"
    if isinstance(value, int):
        return b"\xd2" + struct.pack(">i", value)
    if isinstance(value, float):
        return b"\xca" + struct.pack(">f", value)
    if isinstance(value, str):
        b = value.encode()
        return b"\xdb" + struct.pack(">I", len(b)) + b
    if isinstance(value, bytes):
        return b"\xc6" + struct.pack(">I", len(value)) + value
    return b"\xdc" + struct.pack(">H", len(value)) + b"".join(map(pack, value))


def compressed(value):
    payload = pack(value)
    n = len(payload) - 15
    length = bytearray()
    while n >= 255:
        length.append(255)
        n -= 255
    length.append(n)
    block = b"\xf0" + length + payload
    sizes = pack(len(payload))
    return b"\x92\xc7" + bytes([len(sizes)]) + b"\x62" + sizes + pack(block)


class DecoderTests(unittest.TestCase):
    def test_nist_aes128_cbc_known_answer(self):
        key = bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c")
        iv = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
        cipher = bytes.fromhex("7649abac8119b246cee98e9b12e9197d5086cb9b507219ee95db113a917678b2")
        expected = bytes.fromhex("6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e51")
        self.assertEqual(reader.aes_cbc_decrypt(key, iv, cipher), expected)

    def test_messagepack_lz4_and_plain_json(self):
        value = metadata()
        self.assertEqual(reader.decode_payload(pack(value)), value)
        self.assertEqual(reader.decode_payload(compressed(value)), value)
        self.assertEqual(reader.decode_payload(json.dumps({"Day": 12}).encode()), {"Day": 12})

    def test_lz4_overlap_and_invalid_offset(self):
        self.assertEqual(reader.lz4_block(b"\x35abc\x03\x00\x50abcde", 17), b"abcabcabcabcabcde")
        with self.assertRaises(ValueError):
            reader.lz4_block(b"\x00\x00\x00", 4)

    def test_metadata_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "meta_0.mp"
            p.write_bytes(compressed(metadata()))
            card = reader.read(p)
            self.assertEqual(card["progress"], {"day": 12, "followers": 3, "play_seconds": 3661.5})
            self.assertEqual([f["value"] for f in card["facts"]], ["12", "3", "1:01:01"])
            self.assertNotIn("synthetic", json.dumps(card))


STAGES = Path(__file__).parent / "stages"
GOLDEN = [
    ("stage_01_bak_274", 499, 38, 328307.5625, 328307.53125),
    ("stage_02_bak_277", 500, 37, 328480.6875, 328480.6875),
    ("stage_03_bak_280", 500, 37, 328482.40625, 328482.40625),
    ("stage_04_bak_283", 500, 37, 328504.96875, 328504.96875),
    ("stage_99_current_slot0", 500, 37, 328504.96875, 328504.96875),
]
HAS_STAGES = all((STAGES / row[0] / "meta_0.mp").is_file() for row in GOLDEN)


@unittest.skipUnless(HAS_STAGES, "local proof stages not checked in")
class RealStageTests(unittest.TestCase):
    def test_golden_metadata_and_independent_world_fields(self):
        for name, day, followers, seconds, world_seconds in GOLDEN:
            with self.subTest(stage=name):
                card = reader.read(STAGES / name)
                self.assertEqual(card["progress"], {"day": day, "followers": followers, "play_seconds": seconds})
                world = reader.decode_payload((STAGES / name / "slot_0.mp").read_bytes())
                self.assertEqual(world[422], day)
                self.assertEqual(world[20], world_seconds)
                self.assertEqual(len(world[1109]), followers)

    @unittest.skipUnless((STAGES / "alt_slot10/meta_10.mp").is_file(), "local alternate slot not checked in")
    def test_alternate_slot_is_separate(self):
        card = reader.read(STAGES / "alt_slot10")
        self.assertEqual(card["progress"], {"day": 378, "followers": 24, "play_seconds": 276807.4375})
        world = reader.decode_payload((STAGES / "alt_slot10/slot_10.mp").read_bytes())
        self.assertEqual((world[422], len(world[1109]), world[20]), (378, 24, 276844.46875))


if __name__ == "__main__":
    unittest.main()
