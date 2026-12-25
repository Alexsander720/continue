# Contributing

Thank you for helping. Games, translations and reports from devices I do not own are worth the most.

| You want to | Start here |
|---|---|
| Add a game without programming | One JSON file: [guide](docs/community-readers.md), then [send it to the shared list](community_readers/README.md) |
| Add a game with a full reader | `games/<slug>/`: [guide](docs/add-a-game.md), rules in [AGENTS.md](AGENTS.md) |
| Ask for a game | [Game request](https://github.com/Alexsander720/continue/issues/new?template=game_request.yml), saves in [Discussions](https://github.com/Alexsander720/continue/discussions/6) |
| Report a problem | [Bug report](https://github.com/Alexsander720/continue/issues/new?template=bug_report.yml), [what to put into it](docs/alpha-testers.md) |
| Correct a translation | See "Where things are" below |

## Where things are

| Folder | What it is |
|---|---|
| `plugin/` | The Decky plugin. `dist/index.js` is written by hand, there is no build step. `main.py` and `py_modules/` are the backend, `py_modules/ddsaves/` holds one reader per game |
| `pc/` | Big Picture and desktop Steam on Windows and Linux: service, installer, page scripts |
| `site/` | The website. `python tools/preview.py` opens it at <http://127.0.0.1:8811/> |
| `games/`, `community_readers/` | Contributed readers with their proof, and the list of JSON definitions |
| `tools/`, `tests/` | Checks, packaging, tests |
| `docs/` | Guides. `.uk.md` and `.ru.md` are the translations |

Interface text lives in `I18N` in `plugin/dist/index.js`, in `plugin/py_modules/ui_i18n.py` and in the scripts under `pc/`; the names of the lines on a card (Level, Deaths, Play time) are in `plugin/py_modules/ddsaves/data/_labels.json`. Always in seven languages. [Where the names inside the games come from](docs/game-text-sources.md) is written down separately.

## Rules

- **Python standard library only.** Decky's Python also lacks `html.parser`, `http.server`, `socketserver` and `xml`; a test stops them.
- **Saves are read, never written.** No starting games, no restarting Steam, no getting around encryption or DRM.
- **Nothing unproven on the card.** A field has to change the right way between at least two saves of one playthrough. Names and totals come from the game's own files, not from memory or a wiki. A game that has no translation keeps its English names.
- **A card starts with the main things.** Everything the card says enough without is marked `extra` in the reader, and every line has a switch with a name of its own.
- **New network requests** need a reason in [SECURITY.md](docs/SECURITY.md) and a switch that is off by default.
- **Nothing private in Git:** no saves, account numbers, user names or personal paths, also not in screenshots.
- AI coding agents are welcome. A person checks the evidence.

## Before a pull request

Install the test tools once with `pip install -r requirements-dev.txt`, then run everything:

```sh
python tools/local_ci.py
```

It takes a while. For a small change these are enough:

```sh
python -m pytest -q tests/test_name.py
python tools/check_links.py
python tools/scan_private.py
node --check plugin/dist/index.js
```

Say in the pull request what you tried on a real device and what you could not. A new reader in `games/` is moved into the plugin by the maintainer after a review.

The website draws the card with the code of the plugin and takes its table of games from the documents. After a change of the card or of `docs/supported-games*.md` run `python tools/build_site_cards.py`.

New examples for the website need their source in [DEMO_SOURCES.md](site/DEMO_SOURCES.md), pictures in [ASSET_SOURCES.md](site/img/ASSET_SOURCES.md).

## License

Contributions are published under GNU GPL v3 with the terms in [NOTICE.md](NOTICE.md).
