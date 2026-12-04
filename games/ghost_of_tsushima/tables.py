"""Ghost of Tsushima DIRECTOR'S CUT numeric reader requires no extracted game archive.

Card facts are pure numeric counters (Sakai Katana tier, unlocked Charm Slots out of 6,
Supplies, Flowers) labeled via Continue?'s 7-language _labels.json.
"""
import argparse


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.parse_args()
    print("Numeric facts use Continue? _labels.json; psarc localization archives are not required.")


if __name__ == "__main__":
    main()
