"""AES against the examples of the standards: FIPS 197, appendix C, and NIST SP 800-38A, appendix F.2."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin/py_modules"))
from ddsaves import _aes  # noqa: E402

PLAIN = bytes.fromhex("6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e51"
                      "30c81c46a35ce411e5fbc1191a0a52eff69f2445df4f9b17ad2b417be66c3710")
CHAINED = {
    "2b7e151628aed2a6abf7158809cf4f3c":
        "7649abac8119b246cee98e9b12e9197d5086cb9b507219ee95db113a917678b2"
        "73bed6b8e3c1743b7116e69e222295163ff1caa1681fac09120eca307586e1a7",
    "8e73b0f7da0e6452c810f32b809079e562f8ead2522c6b7b":
        "4f021db243bc633d7178183a9fa071e8b4d9ada9ad7dedf4e5e738763f69145a"
        "571b242012fb7ae07fa9baac3df102e008b0e27988598881d920a9e64f5615cd",
    "603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4":
        "f58c4c04d6e5f1ba779eabfb5f7bfbd69cfc4e967edb808d679f777bc6702c7d"
        "39f23369a9d9bacfa530e26304231461b2eb05e2c39be9fcda6c19078c6a9d1b",
}


class AesTest(unittest.TestCase):
    def test_one_block_with_every_key_size(self):
        plain = bytes.fromhex("00112233445566778899aabbccddeeff")
        for size, cipher in ((16, "69c4e0d86a7b0430d8cdb78070b4c55a"), (24, "dda97ca4864cdfe06eaf70a0ec0d7191"),
                             (32, "8ea2b7ca516745bfeafc49904b496089")):
            with self.subTest(key=size):
                self.assertEqual(_aes.ecb_decrypt(bytes(range(size)), bytes.fromhex(cipher)), plain)

    def test_chained_blocks(self):
        for key, cipher in CHAINED.items():
            with self.subTest(key=len(key) // 2):
                self.assertEqual(_aes.cbc_decrypt(bytes.fromhex(key), bytes(range(16)), bytes.fromhex(cipher)), PLAIN)

    def test_every_block_is_independent(self):
        key, cipher = next(iter(CHAINED.items()))
        key, cipher = bytes.fromhex(key), bytes.fromhex(cipher)
        single = [_aes.ecb_decrypt(key, cipher[at:at + 16]) for at in range(0, len(cipher), 16)]
        self.assertEqual(_aes.ecb_decrypt(key, cipher * 50), b"".join(single) * 50)

    def test_padding(self):
        self.assertEqual(_aes.unpad(b"save" + b"\x0c" * 12), b"save")
        self.assertEqual(_aes.unpad(b"\x10" * 16), b"")
        for broken in (b"", b"save" + b"\0" * 12, b"save" + b"\x0b" + b"\x0c" * 11, b"\x11" * 32, b"\x05\x05"):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                _aes.unpad(broken)

    def test_wrong_sizes_are_refused(self):
        for key, first, data in ((bytes(15), bytes(16), bytes(16)), (bytes(16), bytes(16), b""),
                                 (bytes(16), bytes(16), bytes(17)), (bytes(16), bytes(8), bytes(16))):
            with self.subTest(sizes=(len(key), len(first), len(data))), self.assertRaises(ValueError):
                _aes.cbc_decrypt(key, first, data)


if __name__ == "__main__":
    unittest.main()
