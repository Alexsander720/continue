"""Silksong research boundary: encrypted saves are intentionally never decoded.

The shipped GameManager has encryption/decryption branches. No keys, decryption,
BinaryFormatter deserialization or speculative plaintext fallback belong here.
"""
from safe_data import empty

APPID = 1030300


def candidates():
    return iter(())  # Do not automatically inspect protected owner data.


def read(path_or_dir=None, *, language=None):
    card = empty()
    card['blocked'] = 'encrypted_save'
    return card
