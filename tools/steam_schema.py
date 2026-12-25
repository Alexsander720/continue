"""The achievements of a game as Steam lists them on every computer that has it: open texts in the languages of the game.

    achievements(Path("<Steam>/appcache/stats/UserGameStatsSchema_<AppID>.bin").read_bytes())

For the table generators in games/<slug>/tables.py. Python standard library only; nothing is written.
"""
LANGUAGES = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")
STEAM = {"en": "english", "ru": "russian", "de": "german", "es": "spanish", "pt-br": "brazilian", "zh-cn": "schinese"}


def binary_vdf(raw: bytes, at: int = 0):
    """Steam's binary KeyValues: a tree with texts and numbers."""
    tree = {}
    while True:
        kind, at = raw[at], at + 1
        if kind == 8:
            return tree, at
        end = raw.index(b"\0", at)
        key, at = raw[at:end].decode("utf-8", "replace"), end + 1
        if kind == 0:
            tree[key], at = binary_vdf(raw, at)
        elif kind == 1:
            end = raw.index(b"\0", at)
            tree[key], at = raw[at:end].decode("utf-8", "replace"), end + 1
        elif kind in (2, 3, 7):
            size = 8 if kind == 7 else 4
            tree[key], at = int.from_bytes(raw[at:at + size], "little"), at + size
        else:
            raise ValueError(f"a value of kind {kind}")


def achievements(raw: bytes) -> dict:
    """{name in the code: {language: (title, description)}}"""
    stats = next(iter(binary_vdf(raw)[0].values()))["stats"].values()
    return {bit["name"]: {code: (bit["display"]["name"].get(name, "").strip(), bit["display"]["desc"].get(name, "").strip())
                          for code, name in STEAM.items()}
            for stat in stats for bit in (stat.get("bits") or {}).values()}
