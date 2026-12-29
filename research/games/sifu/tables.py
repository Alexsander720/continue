"""File roles only. Suffixes convey no verified chronology or slot mapping."""

ROLES = {"SifuProfile.sav": "profile", "SifuProfile-1.sav": "profile",
         "SifuSaveGame0.sav": "slot", "SifuSaveGame0-1.sav": "slot"}


class BlockedError(ValueError):
    """No verified official display-name source yet."""


def generate(game_files=None, language="en", output=None):
    raise BlockedError("blocked pending official name sources and sequential evidence")


if __name__ == "__main__":
    raise SystemExit(2)
