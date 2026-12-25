"""Shared PC/Deck visuals: offline, isolated fixtures, no owner state."""
import importlib.util
import json
import struct
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


sys.path.insert(0, str(ROOT / 'plugin/py_modules'))


def load_visuals():
    path = ROOT / 'plugin/py_modules/game_visuals.py'
    assert path.exists(), 'Shared game visual metadata loader is missing'
    spec = importlib.util.spec_from_file_location('rails_test_visuals', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def png(width=20, height=400):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress((b'\0' + b'\xff\0\0\xff' * width) * height)) + chunk(b'IEND', b''))


def fixture(tmp_path, entry):
    (tmp_path / 'rails').mkdir(exist_ok=True)
    (tmp_path / 'rails/108710.png').write_bytes(png())
    (tmp_path / 'game_styles.json').write_text(json.dumps({'108710': entry}), 'utf-8')
    return tmp_path


def test_shared_metadata_and_asset_bounds(tmp_path):
    mod = load_visuals()
    root = fixture(tmp_path, {'accent': '#d8dfe6', 'rail': 'rails/108710.png'})
    value = mod.game_visual(root, 108710)
    assert value['accent'] == '#d8dfe6'
    assert value['rail'].startswith('data:image/png;base64,') and len(value['rail_sha256']) == 64
    assert value['rail_width'] <= 48
    assert mod.game_visual(root, 1) == {}


def test_bad_assets_keep_accent_and_explicit_fallback(tmp_path):
    mod = load_visuals()
    root = fixture(tmp_path, {'accent': '#ffffff', 'rail': '../outside.png'})
    assert mod.game_visual(root, 108710) == {'accent': '#ffffff', 'fallback': 'legacy'}
    root.joinpath('game_styles.json').write_text('{bad', 'utf-8')
    assert mod.game_visual(root, 108710) == {}
    fixture(tmp_path, {'accent': 'red; background:url(https://bad)', 'rail': 'rails/108710.png'})
    assert 'accent' not in mod.game_visual(root, 108710)
    root.joinpath('rails/108710.png').write_bytes(png(49, 400))
    assert mod.game_visual(root, 108710)['fallback'] == 'legacy'
    root.joinpath('rails/108710.png').write_bytes(b'x' * 30721)
    assert 'rail' not in mod.game_visual(root, 108710)


def test_svg_rails_need_no_xml_package(tmp_path, monkeypatch):
    """The Python of Decky has no xml.*: with it the lines of two dozen games were silently missing on the Deck."""
    for name in [name for name in sys.modules if name == 'xml' or name.startswith('xml.')]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setitem(sys.modules, 'xml', None)
    mod = load_visuals()
    root = fixture(tmp_path, {'accent': '#d8dfe6', 'rail': 'rails/108710.png'})
    (root / 'rails/999999.svg').write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="768" viewBox="0 0 48 768" preserveAspectRatio="xMidYMid meet"><rect x="0" y="0" width="48" height="768" fill="#ffffff"/></svg>',
        encoding='utf-8',
    )
    styles = json.loads((root / 'game_styles.json').read_text(encoding='utf-8'))
    styles['999999'] = {'accent': '#abcdef', 'rail': 'rails/999999.svg'}
    (root / 'game_styles.json').write_text(json.dumps(styles), encoding='utf-8')
    mod._rail.cache_clear()
    assert mod.game_visual(root, 108710)['rail'].startswith('data:image/png;base64,')
    assert mod.game_visual(root, 999999)['rail'].startswith('data:image/svg+xml;base64,')


def test_only_plain_shapes_pass_as_a_rail():
    mod = load_visuals()
    head = ('<svg xmlns="http://www.w3.org/2000/svg" width="48" height="768" viewBox="0 0 48 768" '
            'preserveAspectRatio="xMidYMid meet"%s>')
    good = head % '' + '<defs><linearGradient id="a"><stop offset="0" stop-color="#fff"/></linearGradient></defs><path d="M0 0" fill="url(#a)"/></svg>'
    assert mod._static_svg(good.encode())
    for bad in ('<script/>', '<image href="x"/>', '<path onload="x"/>', '<path fill="url(https://bad)"/>', '<path>text</path>',
                '<svg xmlns="http://www.w3.org/2000/svg"/>', '<path/>' * 128, '<path>'):
        assert not mod._static_svg((head % '' + bad + '</svg>').encode()), bad
    assert not mod._static_svg((head % ' onload="x"' + '</svg>').encode())
    assert not mod._static_svg(good.replace('http://www.w3.org/2000/svg', 'http://bad').encode())
    assert not mod._static_svg(b'<!DOCTYPE svg [<!ENTITY a "b">]>' + good.encode())


def test_every_supported_game_has_a_line_of_its_own():
    """Without one a game got the colour of a guessed genre: Hades II and Cult of the Lamb a red line like SILENT HILL 2."""
    import deck_saves
    mod, assets = load_visuals(), ROOT / 'plugin/assets'
    styles = json.loads((assets / 'game_styles.json').read_text('utf-8'))
    lines = {}
    for appid in deck_saves.READERS:
        deck = mod.game_visual(assets, appid, ornaments=True)
        assert deck.get('rail') and deck.get('accent'), f'{appid}: no line on the Deck'
        lines[str(appid)] = deck['rail_sha256']
        pc = mod.game_visual(assets, appid, ornaments=False)
        assert pc.get('rail') or '#cardCopyFrame' in styles[str(appid)]['css'], f'{appid}: no line on the PC'
    assert lines.pop('2149010') == lines['424840']   # two editions of one game
    assert len(set(lines.values())) == len(lines)
    named = {row[key] for row in styles.values() for key in ('rail', 'ornament') if row.get(key)}
    assert named == {f'rails/{path.name}' for path in (assets / 'rails').iterdir()}, 'a picture nobody shows'


def test_shared_native_button_and_image_lifecycle():
    result = subprocess.run(['node', str(Path(__file__).with_name('game_rails.cjs'))], capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stdout + result.stderr


def test_adaptive_game_visual_genre_deterministic_wcag_and_css_safety():
    mod = load_visuals()
    # Genre-matched moods (EN + Cyrillic + CJK)
    horror = mod.adaptive_game_visual(900001, name='Nightmare Mansion', about={'genres': ['Horror', 'Action']})
    scifi = mod.adaptive_game_visual(900002, name='Neon Station', about={'genres': ['Sci-Fi', 'Cyberpunk']})
    rpg = mod.adaptive_game_visual(900003, name='Elder Blade', about={'genres': ['Ролевые игры']})
    offline = mod.adaptive_game_visual(900004)
    assert horror['mood'] == 'horror' and horror['adaptive'] is True
    assert scifi['mood'] == 'scifi' and scifi['adaptive'] is True
    assert rpg['mood'] == 'fantasy' and rpg['adaptive'] is True
    assert offline['adaptive'] is True and offline == mod.adaptive_game_visual(900004)
    # L3 word-boundary check: "Sports" / "starts here" must NOT misfire on "rts" -> tactical!
    sports = mod.adaptive_game_visual(900005, name='Pro Tour', about={'genres': ['Sports'], 'short': 'Your career starts here.'})
    assert sports['mood'] == 'action', sports
    # Invalid appids fail closed
    for bad in (0, -1, True, 'bad', 0x100000000):
        assert mod.adaptive_game_visual(bad) == {}

    # Verify EVERY adaptive palette accent has WCAG >= 5.0 contrast on #0b1016 AND gameAdaptiveCss rejects injection!
    script = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync('plugin/dist/index.js','utf8');
const c=vm.createContext({DFL:{appActionButtonClasses:{PlayButtonContainer:'p',ButtonChild:'c',ButtonText:'t'}}});
vm.runInContext(s.slice(s.indexOf('// Shared game visuals start'),s.indexOf('// Shared game visuals end')),c);
const palettes=JSON.parse(process.argv[1]);
for(const p of palettes){
  c.v=p;
  assert(vm.runInContext('gameColorContrast(v.accent,"#0b1016")>=5.0',c),'low contrast '+p.accent);
  const css=vm.runInContext('gameAdaptiveCss(v,900001,null)',c);
  assert(css.includes('.gh-rule:not(.gh-has-rail)')&&css.includes(p.accent)&&css.includes(p.shade_rgb));
}
// Bespoke rail or palette must NEVER be overridden by gameAdaptiveCss
assert.equal(vm.runInContext('gameAdaptiveCss({adaptive:true,accent:"#7cd4e8",rail:"data:image/png;base64,AA=="},108710,null)',c),'');
assert.equal(vm.runInContext('gameAdaptiveCss({adaptive:true,accent:"#7cd4e8",palette:"courier-blue"},1850570,null)',c),'');
// Malicious liveAccent or shade_rgb falls back cleanly (zero CSS injection)
const safe=vm.runInContext('gameAdaptiveCss({adaptive:true,accent:"#7cd4e8",shade_rgb:"1,2,3;body{display:none}"},900001,"red;body{display:none}")',c);
assert(!safe.includes('display:none')&&safe.includes('#7cd4e8')&&safe.includes('6,8,12'));
console.log('ADAPTIVE_VISUALS_OK');
"""
    palettes = [
        {'adaptive': True, 'accent': acc, 'shade_rgb': shade, 'mood': mood}
        for mood, acc, shade, _ in mod._ADAPTIVE_PALETTES
    ]
    res = subprocess.run(['node', '-e', script, json.dumps(palettes)], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    assert res.returncode == 0 and 'ADAPTIVE_VISUALS_OK' in res.stdout, res.stdout + res.stderr


def test_candidate_archives_exclude_backups_and_preserve_semver(tmp_path):
    spec = importlib.util.spec_from_file_location('rails_build_fixture', ROOT / 'tests/test_pc_build.py')
    fixture_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture_module)
    fixture_module.create_fixture(tmp_path)
    (tmp_path / 'plugin/main.py.bak-rails').write_text('# backup must stay local', 'utf-8')
    assets = tmp_path / 'plugin/assets'
    assets.mkdir(parents=True, exist_ok=True)
    (assets / 'game_styles.json.bak-rails').write_text('{}', 'utf-8')
    (assets / 'game_styles.json').write_text('{}', 'utf-8')
    import zipfile
    for name in ['pc', 'deck']:
        spec = importlib.util.spec_from_file_location('rails_builder_' + name, ROOT / f'tools/build_{name}_zip.py')
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        archive, checksum = builder.build(tmp_path, '0.1.5', 'r2')
        assert archive.name == f'continue-{name}-0.1.5-r2.zip'
        assert checksum.exists()
        with zipfile.ZipFile(archive) as z:
            assert not any(n.endswith('.bak-rails') for n in z.namelist())
            assert json.loads(z.read('Continue/RELEASE.json'))['version'] == '0.1.5'

