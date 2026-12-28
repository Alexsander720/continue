"""Public standalone theme engine tests: isolated fixtures only, never owner Steam."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[2] / 'pc'
MODNAME = "continue_public_themes"


def test_theme_picker_serializes_intents_ignores_stale_lists_and_unmount():
    import subprocess
    script = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const source=fs.readFileSync('pc/bp_public_controls.js','utf8');
let cursor=0,slots=[],effects=[],pending=[],writes=[],updates=0;
const c=vm.createContext({Promise,console,React:{},DFL:{Focusable:'f',ModalRoot:'modal'},
 useLanguage(){},startupMovieOn:()=>false,t:k=>k,I18N:{en:{}},LANGUAGE:'en',fmtCustomizationErr:String,
 h:(type,props,...children)=>({type,props:props||{},children:children.flat(Infinity)}),
 useState:v=>{const i=cursor++;if(!(i in slots))slots[i]=v;return [slots[i],v=>{updates++;slots[i]=v}];},
 useRef:v=>{const i=cursor++;return slots[i]??= {current:v};},
 useEffect:fn=>{cursor++;effects.push(fn)},
 call:(...args)=>{writes.push(args);return new Promise((resolve,reject)=>pending.push({args,resolve,reject}))}
});
vm.runInContext(source.slice(source.indexOf('function ThemePicker('),source.indexOf('function openThemes(')),c);
const render=()=>{cursor=0;effects=[];return c.ThemePicker({})};
const flush=async()=>{for(let i=0;i<20;i++)await Promise.resolve()};
const themes=()=>['Round','Outline'].map(name=>({name,active:false,required_by:[],patches:name==='Round'?[{name:'Corners',values:['Square','Round','Soft'],value:'Square'}]:[]}));
const nodes=n=>n&&typeof n==='object'?[n,...n.children.flatMap(nodes)]:[];
const toggle=(tree,key)=>nodes(tree).find(n=>n.props.key===key).children[0].props.onClick();
(async()=>{
 render();const firstEffect=effects[0],cleanup=firstEffect();
 let backend=themes();pending.shift().resolve(backend);await flush();let tree=render();
 // An obsolete list request (effect replay) must not overwrite subsequent writes.
 cleanup();const replayCleanup=firstEffect();const staleList=pending.shift();
 const a=toggle(tree,'Round'),b=toggle(tree,'Outline');await flush();
 assert.equal(pending.length,1,'second mutation waits for the first');
 assert.deepEqual(writes.filter(x=>x[0]==='themes_set').map(x=>x[1]),['Round']);
 backend=backend.map(t=>({...t,active:t.name==='Round'}));pending.shift().resolve(backend);await flush();
 assert.equal(pending.length,1);assert.equal(pending[0].args[1],'Outline');
 assert.equal(slots[0][0].active,false,'superseded intermediate snapshot is not displayed');
 backend=backend.map(t=>({...t,active:true}));pending.shift().resolve(backend);await Promise.all([a,b]);
 staleList.resolve(themes());await flush();assert(slots[0].every(t=>t.active));
 // Two same-theme clicks use the previous backend reply rather than the rendered closure.
 tree=render();const one=toggle(tree,'Round'),two=toggle(tree,'Round');await flush();
 assert.equal(pending[0].args[3],false);backend=backend.map(t=>({...t,active:t.name!=='Round'}));
 pending.shift().resolve(backend);await flush();assert.equal(pending[0].args[3],true);
 backend=backend.map(t=>({...t,active:true}));pending.shift().resolve(backend);await Promise.all([one,two]);
 // Rapid variant cycles also compute from the preceding backend snapshot.
 tree=render();nodes(tree).find(n=>n.props.key==='Round').children[2].props.onClick();tree=render();
 const advance=nodes(tree).find(n=>n.props.key==='Round/Corners').children[1].props.onClick;
 const p1=advance(),p2=advance();await flush();assert.equal(pending[0].args[3],'Round');
 backend=backend.map(t=>({...t,patches:t.patches.map(p=>({...p,value:'Round'}))}));pending.shift().resolve(backend);await flush();
 assert.equal(pending[0].args[3],'Soft');backend=backend.map(t=>({...t,patches:t.patches.map(p=>({...p,value:'Soft'}))}));
 pending.shift().resolve(backend);await Promise.all([p1,p2]);
 // If the last intent fails, display the most recent successful snapshot.
 tree=render();const saved=toggle(tree,'Round'),broken=toggle(tree,'Outline');await flush();
 backend=backend.map(t=>({...t,active:t.name!=='Round'}));pending.shift().resolve(backend);await flush();
 pending.shift().reject(Error('last failed'));await Promise.all([saved,broken]);
 assert.equal(slots[0][0].active,false);assert.equal(slots[0][1].active,true);assert(slots[2]);
 // A rejected write cannot poison the queue.
 tree=render();const failed=toggle(tree,'Round'),next=toggle(tree,'Outline');await flush();
 pending.shift().reject(Error('fixture'));await flush();assert.equal(pending[0].args[1],'Outline');
 pending.shift().resolve(backend);await Promise.all([failed,next]);
 tree=render();const inflight=toggle(tree,'Round'),queued=toggle(tree,'Outline');await flush();
 replayCleanup();cleanup();const before=updates;pending.shift().resolve(themes());
 await Promise.all([inflight,queued]);assert.equal(updates,before);assert.equal(pending.length,0);
 // Unmounted initial list responses and errors are inert too.
 render();const close=effects[0]();const list=pending.shift();close();const old=updates;
 list.resolve(themes());await flush();assert.equal(updates,old);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    result = subprocess.run(['node', '-e', script], cwd=SOURCE.parent, capture_output=True,
                            text=True, encoding='utf-8', timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def load_mod():
    assert (SOURCE / "public_themes.py").exists(), "public_themes.py missing"
    sys.path.insert(0, str(SOURCE))
    spec = importlib.util.spec_from_file_location(MODNAME, SOURCE / "public_themes.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def make_assets(base: Path):
    """Minimal public package: two themes + translations table."""
    assets = base / "assets"
    (assets / "ThemeA").mkdir(parents=True)
    (assets / "ThemeA" / "theme.json").write_text(json.dumps({
        "name": "ThemeA",
        "inject": {"shared.css": ["SP"]},
        "patches": {
            "Mode": {"default": "Off", "type": "checkbox",
                     "values": {"No": {}, "Yes": {"extra.css": ["SP"]}}},
            "Level": {"default": "0", "type": "slider",
                      "values": {"0": {"--x-lift": ["0", "SP"]},
                                 "1": {"--x-lift": ["10px", "SP"]}}},
            "Tint": {"default": "Solid", "type": "dropdown",
                     "values": {"Solid": {}, "Grad": {"grad.css": ["SP"]}},
                     "components": [{"name": "Color", "type": "color-picker",
                                     "on": "Solid", "default": "#112233",
                                     "css_variable": "--x-tint", "tabs": ["SP"]}]},
            "Section": {"type": "none", "values": {"_": {}}},
        },
    }), encoding="utf-8")
    (assets / "ThemeA" / "shared.css").write_text(
        ".OldClass { color: red; height: calc(100vh - 80px - 14px); }", encoding="utf-8")
    (assets / "ThemeA" / "extra.css").write_text(".OldClass { color: blue; }", encoding="utf-8")
    (assets / "ThemeA" / "grad.css").write_text(":root { --x: 1; }", encoding="utf-8")
    (assets / "ThemeB").mkdir(parents=True)
    (assets / "ThemeB" / "theme.json").write_text(json.dumps({
        "name": "ThemeB",
        "dependencies": {"ThemeA": {}},
        "inject": {"b.css": ["MainMenu"]},
    }), encoding="utf-8")
    (assets / "ThemeB" / "b.css").write_text(".MenuCls { color: green; }", encoding="utf-8")
    (assets / "css_translations.json").write_text(json.dumps({
        "row": ["OldClass", "MidClass", "NewClass"],
    }), encoding="utf-8")
    return assets


def test_import_and_construction_have_no_side_effects(tmp_path):
    mod = load_mod()
    assets = tmp_path / "a"
    assets.mkdir()
    root = tmp_path / "r"
    root.mkdir()
    mod.PublicThemes(assets, root)
    assert list(root.iterdir()) == []
    assert list(assets.iterdir()) == []


def test_no_owner_path_leakage(tmp_path):
    mod = load_mod()
    src = (SOURCE / "public_themes.py").read_text(encoding="utf-8")
    for banned in ("E:" + "/Scripts", "E:" + r"\Scripts", "deck@", "192.168", "config_USER",
                   "subprocess", "scp", "Deck API"):
        assert banned not in src, banned
    assets = tmp_path / "assets"
    assets.mkdir()
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(assets, root)
    assert pt.call("themes_list", []) == []
    assert pt.call("themes_css", []) == {"bp": "", "menu": "", "qam": ""}


def test_themes_list_full_contract(tmp_path):
    mod = load_mod()
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(make_assets(tmp_path), root)
    lst = pt.call("themes_list", [])
    assert {t["name"] for t in lst} == {"ThemeA", "ThemeB"}
    for t in lst:
        assert set(t) == {"name", "active", "required_by", "pc_note", "patches"}
        assert isinstance(t["name"], str) and isinstance(t["active"], bool)
        assert isinstance(t["required_by"], list) and isinstance(t["pc_note"], str)
        assert isinstance(t["patches"], list)
        for p in t["patches"]:
            assert set(p) == {"name", "type", "values", "value"}
            assert p["type"] in ("dropdown", "checkbox", "slider")
            assert isinstance(p["values"], list) and p["value"] in p["values"]
    # type=none section header is not a setting
    a = next(t for t in lst if t["name"] == "ThemeA")
    assert "Section" not in [p["name"] for p in a["patches"]]
    assert a["active"] is False
    # dependency shows up as required_by
    b = next(t for t in lst if t["name"] == "ThemeB")
    assert b["required_by"] == []
    assert a["required_by"] == []


def test_themes_set_toggle_and_validation(tmp_path):
    mod = load_mod()
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(make_assets(tmp_path), root)
    with pytest.raises(ValueError):
        pt.call("themes_set", ["Nope", None, True])
    with pytest.raises(ValueError):
        pt.call("themes_set", ["ThemeA", "Nope", "Yes"])
    with pytest.raises(ValueError):
        pt.call("themes_set", ["ThemeA", "Mode", "Maybe"])
    with pytest.raises(ValueError):
        pt.call("themes_set", ["ThemeA", None, "yes"])
    updated = pt.call("themes_set", ["ThemeA", None, True])
    assert next(t for t in updated if t["name"] == "ThemeA")["active"] is True
    updated = pt.call("themes_set", ["ThemeA", "Mode", "Yes"])
    assert next(t for t in updated if t["name"] == "ThemeA")["patches"][0]["value"] == "Yes"


def test_atomic_write_and_unrelated_state_preserved(tmp_path):
    mod = load_mod()
    root = tmp_path / "root"
    root.mkdir()
    assets = make_assets(tmp_path)
    (root / "themes.json").write_text(json.dumps({"_unrelated": {"x": 1}}), encoding="utf-8")
    pt = mod.PublicThemes(assets, root)
    pt.call("themes_set", ["ThemeA", None, True])
    assert list(root.glob("*.tmp")) == []
    st = json.loads((root / "themes.json").read_text(encoding="utf-8"))
    assert st["_unrelated"] == {"x": 1}
    assert st["ThemeA"]["active"] is True


def test_dependency_css_included(tmp_path):
    mod = load_mod()
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(make_assets(tmp_path), root)
    assert pt.call("themes_css", []) == {"bp": "", "menu": "", "qam": ""}
    pt.call("themes_set", ["ThemeB", None, True])
    css = pt.call("themes_css", [])
    # ThemeB (menu) pulls dependency ThemeA (bp)
    assert "MenuCls" in css["menu"]
    assert "OldClass" in css["bp"] or "MidClass" in css["bp"] or "NewClass" in css["bp"]
    lst = pt.call("themes_list", [])
    assert next(t for t in lst if t["name"] == "ThemeA")["required_by"] == ["ThemeB"]


def test_class_translation_newest_existing(tmp_path):
    mod = load_mod()
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(make_assets(tmp_path), root)
    pt.call("themes_set", ["ThemeA", None, True])
    css = pt.call("themes_css", [])
    assert ".NewClass" in css["bp"] and ".OldClass" not in css["bp"]
    css2 = pt.call("themes_css", [["MidClass"]])
    assert ".MidClass" in css2["bp"] and ".NewClass" not in css2["bp"]
    # PC fix applied like owner engine
    assert "calc(100vh - 40px - 14px" in css["bp"]


def test_tab_cycle_terminates(tmp_path):
    mod = load_mod()
    assets = tmp_path / "assets"
    (assets / "Loop").mkdir(parents=True)
    (assets / "Loop" / "theme.json").write_text(json.dumps({
        "name": "Loop", "tabs": {"a": ["b"], "b": ["a"]},
        "inject": {"l.css": ["a"]},
    }), encoding="utf-8")
    (assets / "Loop" / "l.css").write_text(".x{}", encoding="utf-8")
    (assets / "css_translations.json").write_text("{}", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(assets, root)
    pt.call("themes_set", ["Loop", None, True])
    assert pt.call("themes_css", []) == {"bp": "", "menu": "", "qam": ""}


def test_malformed_and_missing_json(tmp_path):
    mod = load_mod()
    assets = tmp_path / "assets"
    (assets / "Broken").mkdir(parents=True)
    (assets / "Broken" / "theme.json").write_text("{bad", encoding="utf-8")
    (assets / "Plain").mkdir(parents=True)
    (assets / "Plain" / "theme.css").write_text(".p{color:red}", encoding="utf-8")
    (assets / "Missing").mkdir(parents=True)
    (assets / "Missing" / "theme.json").write_text(json.dumps({
        "name": "Missing", "inject": {"ghost.css": ["SP"]}}), encoding="utf-8")
    (assets / "css_translations.json").write_text("{}", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(assets, root)
    names = [t["name"] for t in pt.call("themes_list", [])]
    assert "Broken" not in names
    assert "Plain" in names
    pt.call("themes_set", ["Missing", None, True])
    assert pt.call("themes_css", []) == {"bp": "", "menu": "", "qam": ""}


def test_path_traversal_rejected(tmp_path):
    mod = load_mod()
    assets = tmp_path / "assets"
    (assets / "Evil").mkdir(parents=True)
    (assets / "Evil" / "theme.json").write_text(json.dumps({
        "name": "Evil",
        "inject": {"../outside.css": ["SP"], "sub/../../x.css": ["SP"],
                   "file:///etc/passwd": ["SP"], "https://evil/x.css": ["SP"],
                   "/abs.css": ["SP"], "": ["SP"]},
    }), encoding="utf-8")
    (assets / "outside.css").write_text("EVIL-MARKER", encoding="utf-8")
    (assets / "css_translations.json").write_text("{}", encoding="utf-8")
    outside = tmp_path / "sneaky.css"
    outside.write_text("EVIL-MARKER", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(assets, root)
    pt.call("themes_set", ["Evil", None, True])
    css = pt.call("themes_css", [])
    assert "EVIL-MARKER" not in css["bp"]


def test_symlink_escape_rejected(tmp_path):
    mod = load_mod()
    assets = tmp_path / "assets"
    (assets / "Link").mkdir(parents=True)
    secret = tmp_path / "secret.css"
    secret.write_text("SECRET-MARKER", encoding="utf-8")
    try:
        (assets / "Link" / "evil.css").symlink_to(secret)
    except OSError:
        pytest.skip("symlink privilege unavailable")
    (assets / "Link" / "theme.json").write_text(json.dumps({
        "name": "Link", "inject": {"evil.css": ["SP"]}}), encoding="utf-8")
    (assets / "css_translations.json").write_text("{}", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(assets, root)
    pt.call("themes_set", ["Link", None, True])
    assert "SECRET-MARKER" not in pt.call("themes_css", [])["bp"]


def test_css_variables_and_color_components(tmp_path):
    mod = load_mod()
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(make_assets(tmp_path), root)
    pt.call("themes_set", ["ThemeA", None, True])
    pt.call("themes_set", ["ThemeA", "Level", "1"])
    css = pt.call("themes_css", [])
    assert "--x-lift" in css["bp"] and "10px" in css["bp"]
    css2 = pt.call("themes_css", [])
    assert "--x-tint" in css2["bp"] and "#112233" in css2["bp"]
    assert "_r:" in css2["bp"] and "_rgb:" in css2["bp"]


def test_checkbox_without_yes_no_becomes_dropdown(tmp_path):
    mod = load_mod()
    assets = tmp_path / "assets"
    (assets / "Odd").mkdir(parents=True)
    (assets / "Odd" / "theme.json").write_text(json.dumps({
        "name": "Odd",
        "patches": {"Pick": {"type": "checkbox", "default": "A",
                             "values": {"A": {}, "B": {}}}}}), encoding="utf-8")
    (assets / "css_translations.json").write_text("{}", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    lst = mod.PublicThemes(assets, root).call("themes_list", [])
    assert next(t for t in lst if t["name"] == "Odd")["patches"][0]["type"] == "dropdown"


def test_pc_off_defaults_and_note(tmp_path):
    mod = load_mod()
    assets = tmp_path / "assets"
    for name in ("Clean Gameview", "No What's New", "Round"):
        (assets / name).mkdir(parents=True)
        (assets / name / "theme.json").write_text(json.dumps({"name": name}), encoding="utf-8")
    (assets / "css_translations.json").write_text("{}", encoding="utf-8")
    (assets / "defaults.json").write_text(json.dumps({
        "Clean Gameview": {"active": True},
        "No What's New": {"active": True},
        "Round": {"active": True}}), encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    lst = mod.PublicThemes(assets, root).call("themes_list", [])
    by = {t["name"]: t for t in lst}
    assert by["Clean Gameview"]["active"] is False
    assert by["No What's New"]["active"] is False
    assert by["Clean Gameview"]["pc_note"] != ""
    assert by["Round"]["active"] is True


def test_defaults_json_sanitized(tmp_path):
    mod = load_mod()
    assets = make_assets(tmp_path)
    (assets / "defaults.json").write_text(json.dumps({
        "ThemeA": {"Mode": "Yes", "Nope": "x", "Level": "HACK"},
        "Ghost": {"active": True},
        "__proto__": {"x": 1}}), encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    lst = mod.PublicThemes(assets, root).call("themes_list", [])
    a = next(t for t in lst if t["name"] == "ThemeA")
    assert next(p for p in a["patches"] if p["name"] == "Mode")["value"] == "Yes"
    assert next(p for p in a["patches"] if p["name"] == "Level")["value"] == "0"


def test_strict_validation(tmp_path):
    mod = load_mod()
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(make_assets(tmp_path), root)
    with pytest.raises(ValueError):
        pt.call("themes_set", ["ThemeA", None, True, "extra", "x", "y", "z", "w", "v"])
    with pytest.raises(ValueError):
        pt.call("themes_set", ["x" * 500, None, True])
    with pytest.raises(ValueError):
        pt.call("themes_set", [123, None, True])
    with pytest.raises(ValueError):
        pt.call("themes_css", [["x" * 500]])
    with pytest.raises(ValueError):
        pt.call("nope", [])
    with pytest.raises(ValueError):
        pt.call("themes_list", "x")
    assert mod.PublicThemes.METHODS == {"themes_list", "themes_set", "themes_css"}


def test_no_shell_network_imports():
    src = (SOURCE / "public_themes.py").read_text(encoding="utf-8")
    for banned in ("subprocess", "socket", "urllib", "http.client", "os.system",
                   "os.popen", "scp", "deck@", "192.168"):
        assert banned not in src, banned


def test_patch_value_preserves_components_dict(tmp_path):
    mod = load_mod()
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(make_assets(tmp_path), root)
    pt.call("themes_set", ["ThemeA", "Tint", "Grad"])
    st = json.loads((root / "themes.json").read_text(encoding="utf-8"))
    assert st["ThemeA"]["Tint"] == "Grad"


def test_read_permission_error_and_corrupt_state_never_wipe_themes_json(tmp_path, monkeypatch):
    """Regression (VERIFY-R14 #2): read-only themes_list/themes_css never overwrite themes.json on PermissionError/corrupt JSON."""
    mod = load_mod()
    assets = tmp_path / "assets"
    for name in ("Clean Gameview", "Round"):
        (assets / name).mkdir(parents=True)
        (assets / name / "theme.json").write_text(json.dumps({"name": name}), encoding="utf-8")
    (assets / "css_translations.json").write_text("{}", encoding="utf-8")
    (assets / "defaults.json").write_text(json.dumps({
        "Clean Gameview": {"active": True},
        "Round": {"active": True},
    }), encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    pt = mod.PublicThemes(assets, root)
    pt.call("themes_set", ["Round", None, False])
    pt.call("themes_set", ["Clean Gameview", None, True])
    state_file = root / "themes.json"
    saved_before = state_file.read_bytes()

    real_open = Path.open
    calls = {"n": 0}

    def transient_lock(self, *args, **kwargs):
        if self == state_file and "rb" in args:
            calls["n"] += 1
            if calls["n"] == 1:
                raise PermissionError("transient AV lock")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(mod.time, "sleep", lambda _s: None)
    # 1. Transient single PermissionError retries and returns real user state
    monkeypatch.setattr(Path, "open", transient_lock)
    lst_retry = {t["name"]: t["active"] for t in pt.call("themes_list", [])}
    assert lst_retry["Round"] is False and lst_retry["Clean Gameview"] is True
    assert state_file.read_bytes() == saved_before

    # 2. Persistent PermissionError during themes_list / themes_css NEVER wipes disk; themes_set raises
    def persistent_lock(self, *args, **kwargs):
        if self == state_file and "rb" in args:
            raise PermissionError("persistent AV lock")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", persistent_lock)
    pt.call("themes_list", [])
    pt.call("themes_css", [])
    assert state_file.read_bytes() == saved_before
    with pytest.raises(PermissionError):
        pt.call("themes_set", ["Round", None, True])
    assert state_file.read_bytes() == saved_before

    # 3. Corrupt themes.json is not wiped by themes_list/themes_css and raises in themes_set
    monkeypatch.setattr(Path, "open", real_open)
    state_file.write_bytes(b"{truncated")
    pt.call("themes_list", [])
    pt.call("themes_css", [])
    assert state_file.read_bytes() == b"{truncated"
    with pytest.raises(ValueError):
        pt.call("themes_set", ["Round", None, True])
    assert state_file.read_bytes() == b"{truncated"
