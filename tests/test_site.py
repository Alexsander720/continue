"""The website: its texts, its cards, its pictures and the parts that are cut out of the plugin."""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
sys.path[:0] = [str(ROOT / 'plugin/py_modules'), str(ROOT / 'tools')]

import ui_i18n  # noqa: E402
from validate_community_reader import validate_definition  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which('node'), reason='node is not installed')
CONSTANTS = ('AUTHOR', 'REPO', 'DONATE', 'RELEASE', 'LANGS', 'DEMO', 'NO_COVER', 'VIDEO', 'POWER', 'BATTERY', 'EXAMPLE',
             'STR', 'POINTS', 'NEWS', 'FAQ', 'CARDS', 'GLYPHS', 'CATALOG')
LANGUAGES = ['en', 'uk', 'ru']


def text(name):
    return (SITE / name).read_text(encoding='utf-8')


@pytest.fixture(scope='module')
def data():
    files = [str(SITE / name) for name in ('data.js', 'cards.js', 'catalog.js')]
    script = ("const code = process.argv.slice(1).map(file => require('fs').readFileSync(file, 'utf8')).join('\\n');"
              "process.stdout.write(JSON.stringify(require('vm').runInThisContext(code + ';({" + ','.join(CONSTANTS) + "})')))")
    done = subprocess.run(['node', '-e', script, *files], capture_output=True, check=True)
    return json.loads(done.stdout.decode('utf-8'))


@pytest.fixture(scope='module')
def tool():
    spec = importlib.util.spec_from_file_location('build_site_cards', ROOT / 'tools/build_site_cards.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def words(value):
    """Every text of a card in its own languages, however deep it stands."""
    if isinstance(value, dict):
        if set(value) == set(LANGUAGES):
            yield value
        else:
            for item in value.values():
                yield from words(item)
    elif isinstance(value, list):
        for item in value:
            yield from words(item)


def test_every_language_has_every_text(data):
    assert data['LANGS'] == LANGUAGES
    for part in ('STR', 'POINTS', 'NEWS', 'FAQ'):
        assert list(data[part]) == LANGUAGES
    for name in LANGUAGES:
        assert list(data['STR'][name]) == list(data['STR']['en'])
        for key, english in data['STR']['en'].items():
            assert data['STR'][name][key].strip(), (name, key)
            assert set(re.findall(r'\{\w+\}', data['STR'][name][key])) == set(re.findall(r'\{\w+\}', english)), (name, key)
        for part in ('POINTS', 'NEWS', 'FAQ'):
            assert len(data[part][name]) == len(data[part]['en']), (name, part)
            for index, entry in enumerate(data[part][name]):
                if part == 'NEWS':
                    assert isinstance(entry, str) and entry.strip(), (name, part, index)
                else:
                    assert isinstance(entry, list) and len(entry) == 2, (name, part, index)
                    assert all(isinstance(line, str) and line.strip() for line in entry), (name, part, index)
    assert not re.search('[А-Яа-яЁёЇїІіЄєҐґ]', json.dumps([data[part]['en'] for part in ('STR', 'POINTS', 'NEWS', 'FAQ')], ensure_ascii=False))


@pytest.mark.parametrize('language,account,downloads,toggle,off', [
    ('en', 'without an account', 'extra downloads', 'switch', 'off by default'),
    ('uk', 'без акаунта', 'додаткових завантажень', 'перемикач', 'вимкнено'),
    ('ru', 'без аккаунта', 'дополнительных загрузок', 'переключатели', 'выключен'),
], ids=LANGUAGES)
def test_optional_features_and_smooth_start(data, language, account, downloads, toggle, off):
    points = data['POINTS'][language]
    assert downloads in data['STR'][language]['hero.lead']
    assert all(term in points[0][1] for term in (account, downloads, toggle, off, 'YouTube', 'SteamGridDB'))
    question, answer = data['FAQ'][language][0]
    assert '?' in question and 'YouTube' in answer and 'Python' in answer

    # Use the labels players actually see in the Windows settings.
    settings = (ROOT / 'pc/bp_public_settings.js').read_text(encoding='utf-8')
    row = re.search(rf'PC_SETTINGS_TEXT\["{language}"\], \{{launch_curtain:"([^"]+)".*?launch_curtain_test:"([^"]+)"', settings)
    title, button = row.groups()
    assert title.lower().split()[0] in question.lower()
    assert points[1][0] == title
    for item in (' '.join(points[1]), data['NEWS'][language][0]):
        assert all(term in item for term in (title, button, off, 'Windows', 'Big Picture', 'Steam'))


@pytest.mark.parametrize('language,key,picker', [
    ('en', 'your own API key', 'open the artwork picker'),
    ('uk', 'свій ключ API', 'відкриєш вікно вибору зображень'),
    ('ru', 'свой ключ API', 'откроешь окно выбора изображений'),
], ids=LANGUAGES)
def test_steamgriddb_requires_a_key_and_the_artwork_picker(data, language, key, picker):
    for section in ('POINTS', 'FAQ'):
        mentions = [sentence for _, body in data[section][language]
                    for sentence in body.split('.') if 'SteamGridDB' in sentence]
        assert mentions and all(key in s and picker in s for s in mentions), (section, mentions)


@pytest.mark.parametrize('language,buttons,confirm', [
    ('en', ['Install / Update', 'Check status', 'Diagnostics', 'Uninstall'], 'confirm'),
    ('uk', ['Встановити / Оновити', 'Перевірити статус', 'Діагностика', 'Видалити'], 'підтвердь'),
    ('ru', ['Установить / Обновить', 'Проверить статус', 'Диагностика', 'Удалить'], 'подтверди'),
], ids=LANGUAGES)
def test_windows_setup_buttons_confirmation_and_cli(data, language, buttons, confirm):
    strings = data['STR'][language]
    steps = strings['in.w2'] + ' ' + strings['in.w3']
    assert re.findall(r'<b>(.*?)</b>', steps) == buttons
    assert confirm in steps.split(f'<b>{buttons[-1]}</b>')[1]
    assert '<code>setup.cmd --cli</code>' in steps


def test_install_and_hero_fallback_match_english(data):
    page = text('index.html')
    for key in ('hero.lead', 'in.d1', 'in.d2', 'in.d3', 'in.w1', 'in.w2', 'in.w3', 'in.linux.p'):
        assert f'data-i18n="{key}">{data["STR"]["en"][key]}<' in page
    for language in LANGUAGES:
        strings = data['STR'][language]
        steps = ' '.join(strings[f'in.w{i}'] for i in range(1, 4))
        assert r'Continue\setup.cmd' in steps and 'Steam' in steps
        assert 'Python 3.10' in strings['in.linux.p']
        for guide in re.findall(r'data-doc="([^"]+)"', page):
            suffix = '' if language == 'en' else '.' + language
            assert (ROOT / 'docs' / f'{guide}{suffix}.md').is_file()


def test_the_page_asks_only_for_texts_that_exist(data):
    known, page, code = set(data['STR']['en']), text('index.html'), text('app.js')
    asked = set(re.findall(r'data-i18n(?:-\w+)?="([^"]+)"', page)) | set(re.findall(r'T\("([\w.]+)"', code)) | {row[0] for row in data['POWER']}
    asked |= set(re.findall(r'"((?:card|demo|clips|games|src)\.[\w.]+)"', code)) | {'bg.art', *('bg.' + kind for kind in data['VIDEO'].values())}
    assert asked <= known, sorted(asked - known)
    assert not known - asked, f'texts nobody shows: {sorted(known - asked)}'


def test_numbers_and_addresses_belong_to_this_release(data):
    version = json.loads((ROOT / 'plugin/package.json').read_text(encoding='utf-8'))['version']
    assert data['RELEASE']['version'] == version
    for name, address in data['RELEASE'].items():
        assert name == 'version' or address.count(version) == 2 and address.startswith(f'{data["REPO"]}/releases/download/v{version}/continue-')
    for language in LANGUAGES:   # numbers of games are counted, never typed
        assert '{games}' in data['STR'][language]['games.p'] and '{demo}' in data['STR'][language]['games.p']
        assert str(len(data['CATALOG'])) not in json.dumps([data[part][language] for part in ('STR', 'POINTS', 'FAQ')], ensure_ascii=False)
        assert version in data['STR'][language]['news.h3'] or '{version}' in data['STR'][language]['news.h3']


def test_the_card_says_what_the_plugin_says(data):
    for language in LANGUAGES:
        # This established card heading is the single exception to informal site copy.
        expected = {'uk': 'Де ви зупинилися', 'ru': 'Где вы остановились'}.get(language, ui_i18n.I18N[language]['where_left_off'])
        assert data['STR'][language]['card.kicker'] == expected


def test_the_levels_are_called_as_in_the_settings(data):
    script = (ROOT / 'plugin/dist/index.js').read_text(encoding='utf-8')
    for language in LANGUAGES:
        row = re.search(rf'Object\.assign\(I18N\["{language}"\], (\{{"card_layout_title".*?\}})\);', script)
        names = json.loads(row[1])
        for level in ('few', 'main', 'all'):
            assert data['STR'][language][f'set.{level}'] == names[f'card_details_{level}'], (language, level)


def test_a_card_starts_with_the_main_things(data):
    """The cards were overloaded once. What a card shows of its own accord stays short, the rest is a switch away."""
    for appid, card in data['CARDS'].items():
        shown = {fact['id'] for fact in card['facts'] if not fact.get('off')}
        assert 1 <= len(shown) <= 6, (appid, sorted(shown))
        assert shown <= {fact['id'] for fact in card['facts']}


def test_sally_face_demo_hides_locked_achievement_names(data):
    card = data['CARDS']['541570']
    left = next(fact for fact in card['facts'] if fact['id'] == 'episode_left')
    assert not left.get('cells')
    for language in LANGUAGES:
        assert left['label'][language].endswith(' · 7')
    serialized = json.dumps(card, ensure_ascii=False)
    for name in ('Suffer', 'Catching Up', 'Brothers', 'Teeth', 'Dark Melodies', 'Destroyer', 'Her Fate',
                 'Страдания', 'Давно не виделись', 'Братья', 'Зубы', 'Мрачные ноты', 'Уничтожитель', 'Ее судьба'):
        assert name not in serialized
    assert 'ACH_4_' not in serialized


@pytest.mark.parametrize('language', LANGUAGES)
@pytest.mark.parametrize('unlocked,percent', [(199, 99), (0, 0), (200, 100), (201, 100)])
def test_achievement_percentage_reaches_100_only_when_complete(tool, monkeypatch, language, unlocked, percent):
    from types import SimpleNamespace
    monkeypatch.setenv('CONTINUE_LANG', language)
    pictures = SimpleNamespace(add=lambda icon, appid: icon)
    fact = tool.achievements(lambda card, appid: None, pictures, '541570', (unlocked, 200))
    assert fact['value'] == f'{unlocked} / 200 · {percent}%'
    from ddsaves import _common
    assert fact['label'] == _common.labels()['labels']['achievements'][language]


def test_the_demo_has_a_card_for_every_game(data):
    assert len(data['DEMO']) == len(set(data['DEMO'])) and set(data['DEMO']) == set(data['CARDS'])
    assert set(data['VIDEO']) <= set(data['DEMO']) <= {game['id'] for game in data['CATALOG']}
    for appid, card in data['CARDS'].items():
        assert card['title'] and card['facts'] and len(card['hours']) == 2, appid
        assert re.fullmatch('#[0-9a-f]{6}', card['accent']), appid
        source = card['source']
        assert ('url' in source) == ('author' in source) and (source.get('author') or source.get('date') or source.get('made')), appid
        assert source.get('url', 'https://').startswith('https://'), appid
        for value in words(card):
            assert all(value.values()) and not re.search('[А-Яа-яЁё]', value['en']), (appid, value)
        assert not re.search(r'[A-Z]:[\\/]|7656119|[\\/]Users[\\/]', json.dumps(card)), appid


def test_every_switch_under_a_card_has_a_name_of_its_own(data):
    for appid, card in data['CARDS'].items():
        for language in LANGUAGES:
            labels = [fact['label'] if isinstance(fact['label'], dict) else {'en': fact['label']} for fact in card['facts']]
            names = [label.get(language, label['en']) for label in labels]
            assert len(names) == len(set(names)), (appid, language, names)


def test_every_picture_is_there_and_none_is_left_over(data):
    used = {'media/desktop-steam/desktop-sh2.jpg'}
    for game in data['CATALOG']:
        used |= set() if game['id'] in data['NO_COVER'] else {f'media/{game["id"]}/cover.jpg'}
    for appid, card in data['CARDS'].items():
        used |= {f'media/{appid}/{name}' for name in ('logo.png', 'poster.jpg', card['rail'], *(['loop.mp4'] if appid in data['VIDEO'] else []))}
        for fact in card['facts']:
            for item in [fact, *fact.get('cells', []), *fact.get('people', [])]:
                if item.get('icon') and item['icon'] not in data['GLYPHS']:
                    used.add('media/' + item['icon'])
    page = text('index.html') + text('style.css') + text('app.js')
    used |= set(re.findall(r'(?:media|img)/[\w./-]+\.(?:png|jpg|webp|svg|mp4)', page))
    here = {path.relative_to(SITE).as_posix() for path in SITE.rglob('*') if path.suffix in ('.png', '.jpg', '.svg', '.mp4', '.webp')}
    assert not used - here, 'the page asks for pictures that are not there'
    readme = {f'img/{name}' for name in re.findall(r'site/img/([\w.-]+)', (ROOT / 'README.md').read_text(encoding='utf-8'))}
    assert not here - used - readme, 'nobody shows these files'


def test_the_drawing_of_the_card_is_the_one_of_the_plugin(tool):
    css, script = tool.plugin_look()
    hint = 'run python tools/build_site_cards.py'
    assert text('plugin-card.css') == css, hint
    assert text('plugin-card.js') == script, hint


def test_the_table_of_games_is_the_one_of_the_documents(tool, data):
    assert data['CATALOG'] == tool.catalogue(), 'run python tools/build_site_cards.py'


def test_a_card_out_of_a_save(tool, tmp_path):
    """The whole way from a save to a card of the site, on a save made here."""
    save = tmp_path / 'saves'
    save.mkdir()
    (save / 'SaveGame.txt').write_text('{"$type":"SaveFile","currentRun":null}', encoding='utf-8')
    with pytest.raises(SystemExit, match='1092790'):
        tool.build({'1092790': {'save': str(save)}}, tmp_path / 'media')
    merged = tool.merged([{'a': '1', 'b': ['x', 'y']}, {'a': '1', 'b': ['x', 'z']}, {'a': '1', 'b': ['x', 'y']}])
    assert merged == {'a': '1', 'b': ['x', {'en': 'y', 'uk': 'z', 'ru': 'y'}]}
    with pytest.raises(SystemExit):
        tool.merged([['one'], ['one', 'two'], ['one']])


def test_the_example_is_a_working_description(data, tmp_path):
    path, save = tmp_path / '999999.json', tmp_path / 'save.json'
    path.write_text(data['EXAMPLE'], encoding='utf-8')
    save.write_text('{"player": {"area": "forest_01", "level": 7}, "inventory": {"gold": 120}}', encoding='utf-8')
    card = validate_definition(path, save_sample=save)['card']
    assert card['place'] == 'Old Forest' and [fact['value'] for fact in card['facts']] == ['7', '120']


@pytest.mark.parametrize('name', ['app.js', 'data.js', 'cards.js', 'catalog.js', 'plugin-card.js'])
def test_syntax(name):
    assert subprocess.run(['node', '--check', str(SITE / name)], capture_output=True).returncode == 0


def test_initial_html_install_metadata_and_private_save_guidance(data):
    from html.parser import HTMLParser

    class Page(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ids, self.links = [], []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if 'id' in attrs:
                self.ids.append(attrs['id'])
            if tag == 'a' and ('data-release' in attrs or 'data-doc' in attrs):
                self.links.append(attrs)

    source = text('index.html')
    page = Page()
    page.feed(source)
    assert len(page.ids) == len(set(page.ids))
    assert re.search(r'<h1[^>]*>[^<]+</h1>', source)
    assert '<noscript>' in source and 'docs/supported-games.md' in source
    for link in page.links:
        assert link['href'].startswith(data['REPO'])
        if 'data-release' in link:
            assert link['href'] == data['RELEASE'][link['data-release']]
    metadata = json.loads(re.search(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', source, re.S)[1])
    assert metadata['@type'] == 'SoftwareApplication'
    assert metadata['softwareVersion'] == data['RELEASE']['version']
    assert metadata['operatingSystem'] == 'Windows, SteamOS'
    assert metadata['codeRepository'] == data['REPO']
    assert metadata['license'] == data['REPO'] + '/blob/main/LICENSE'
    assert 'alpha' in metadata['description']
    assert not {'aggregateRating', 'interactionStatistic'} & metadata.keys()
    assert source.count('rel="canonical"') == 1
    assert source.count('property="og:title"') == 1
    command = re.search(r'<pre id="deckCommand"[^>]*>(.*?)</pre>', source)[1].replace('&amp;', '&')
    assert f'--version {data["RELEASE"]["version"]}' in command
    assert command in (ROOT / 'docs/install-deck.md').read_text(encoding='utf-8')
    assert 'bash pc/install_linux.sh install --dry-run' in source
    for language in LANGUAGES:
        assert not re.search(r'\?{3,}', json.dumps(data['STR'][language], ensure_ascii=False))
        assert 'discussions' not in data['STR'][language]['add.w1.p'].lower()
        assert 'community_reader.yml' in data['STR'][language]['add.w1.p']


@pytest.mark.parametrize('suffix', ['', '.ru', '.uk'])
def test_deck_guide_pins_primary_and_sudo_commands(data, suffix):
    guide = (ROOT / f'docs/install-deck{suffix}.md').read_text(encoding='utf-8')
    commands = re.findall(r'(?:sudo )?bash install_deck\.sh[^`\n]*', guide)
    assert len(commands) == 2
    assert any(command.startswith('sudo ') for command in commands)
    assert all(command.strip().endswith(f'--version {data["RELEASE"]["version"]}') for command in commands)
