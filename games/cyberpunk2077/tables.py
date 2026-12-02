"""Cyberpunk 2077 numeric reader requires no extracted game table.

Runtime uses Continue?'s own seven-language _labels.json. Place, chapter and
objective remain None because their LocKey text is in RDAR archives. No archive
extraction, decompression, decryption or invented translations are attempted.
"""
import argparse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print('Numeric facts use Continue? labels. RDAR names remain unavailable.')


if __name__ == '__main__':
    main()
