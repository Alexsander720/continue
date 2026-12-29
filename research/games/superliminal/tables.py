"""Structural constants for the five observed streams. No display strings."""

VERSIONS = {"Avocado": 3, "DrPierceARealDr": 3, "ExitSignPerson": 1,
            "LoagieSonic": 2, "SaturdayBeans": 1}

# Array widths in this layout only. These are not gameplay totals.
WIDTHS = {"PullFireAlarm": 67, "ClickFireExtinguisher": 94,
          "SeeConstellation": 7, "CollectChessPieces": 15,
          "ClickBlueprint": 15, "SodaTypes": 7, "ActualEggs": 8}


class BlockedError(ValueError):
    """No verified official display-name source yet."""


def generate(game_files=None, language="en", output=None):
    raise BlockedError("blocked pending official name sources and sequential evidence")


if __name__ == "__main__":
    raise SystemExit(2)
