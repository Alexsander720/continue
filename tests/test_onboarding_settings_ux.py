"""Exercise the settings component without a Steam client or an installer run."""
import ast
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from textwrap import dedent

import pytest


ROOT = Path(__file__).resolve().parents[1]
SETTINGS = "pc/bp_public_settings.js"


def run(*args, data=b""):
    result = subprocess.run(args, cwd=ROOT, input=data, capture_output=True, timeout=30)
    assert result.returncode == 0, (result.stdout + result.stderr).decode("utf-8", "replace")


def test_settings_syntax():
    run("node", "--check", SETTINGS)


JS = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const src = require('node:fs').readFileSync('pc/bp_public_settings.js','utf8');
const ctx = vm.createContext({});
vm.runInContext(src + '\nthis.words = PC_SETTINGS_TEXT;', ctx);
const {words} = ctx;
"""


def node(script):
    run("node", "-", data=(JS + script).encode())


def test_complete_translations():
    node(r"""
const locales = ['en','ru','uk','de','es','pt-br','zh-cn'];
assert.deepEqual(Object.keys(words).sort(), locales.sort());
const added = ['active_now','desktop_window','storage_heading','optional','automatic_music',
  'artwork_connections','sfw_mode_detail','sfw_hide_game_detail','home_installed_first_detail',
  'needs_desktop','needs_live','needs_achievements','tabs_managed','art_needs_game'];
for (const [lang, entries] of Object.entries(words)) {
  assert.deepEqual(Object.keys(entries).sort(), Object.keys(words.en).sort(), lang);
  for (const key of Object.keys(entries)) {
    assert.equal(typeof entries[key], 'string', lang + '.' + key);
    assert(entries[key].trim(), lang + '.' + key);
  }
  for (const key of added) {
    assert(entries[key], key);
    if (lang !== 'en') assert.notEqual(entries[key], words.en[key], lang + '.' + key);
  }
}
assert.equal(words.ru.story,'Где вы остановились');
assert.equal(words.uk.story,'Де ви зупинилися');
""")


# Retain hook state across clicks and run the component's initial data fetch.
# Leave nested components unmounted so all actions stay inside this fixture.
UI = r"""
const w = words.en;
const noop = () => {};
async function mount({page=0,desktop=false,settings={},key=false,achievements=true,tabs=false,tidy=true}={}) {
  let index, first=true;
  const state = [];
  const data = { get_settings: settings, get_card_preferences: {global:{achievements}},
    get_pc_media_status: {bytes:3145728}, themes_list: [], sgdb_status: {configured:key} };
  Object.assign(ctx, {
    LANGUAGE:'en', I18N:{en:{}}, React:{Fragment:'fragment'}, DFL:{Focusable:'focus',ModalRoot:'root'},
    window:{__continueDesktopTidy:{available:tidy}}, t:k=>k, log:noop,
    useLanguage:noop, useViewing:noop, viewing:null, startupMovieOn:()=>false, currentAppId:()=>0,
    otherTabMaster:()=>tabs, sceneOptions:()=>[], cardDetailChoices:()=>[],
    ScenePacks:noop, UpdateRow:noop, TekkenWavuSettings:noop, call:async k=>data[k],
    h:(type,props,...children)=>({type,props:props||{},children}),
    useRef:current=>{
      const i=index++;
      if(first) state[i]={current};
      return state[i];
    },
    useEffect:fn=>{if(first) fn();},
    useState:init=>{
      const i=index++;
      if(first) state[i]=init;
      return [state[i],value=>{state[i]=value;}];
    }
  });
  function render(){
    index=0;
    const tree=ctx.PcSettings({desktop,page,closeModal:noop});
    first=false;
    return tree;
  }
  render();
  await new Promise(resolve=>setImmediate(resolve));
  return render;
}
function nodes(n) {
  return n && typeof n==='object' ? [n,...n.children.flatMap(nodes)] : [];
}
const text=n=>typeof n==='string'?n:n?.children?.map(text).join('')||'';
const byClass=(n,c)=>nodes(n).filter(x=>x.props.className===c);
const content=tree=>byClass(tree,'cps-content')[0];
const rows=tree=>byClass(content(tree),'cps-row');
const button=n=>nodes(n).find(x=>x.props.onClick);
const nav=(tree,key)=>nodes(byClass(tree,'cps-nav')[0]).find(x=>x.props.key===key);
const go=(render,key)=>{nav(render(),key).props.onClick(); return render();};
const row=(tree,label)=>rows(tree).find(r=>r.children[0].children[0]===label);
const headings=tree=>nodes(content(tree)).filter(n=>n.type==='h3').map(text);
const preview=tree=>nodes(tree).find(n=>n.props.onClick && text(n)===w.launch_curtain_test);
"""


def ui(script):
    node(UI + "\n(async()=>{\n" + script + "\n})().catch(e=>{console.error(e);process.exitCode=1;});")


def test_overview_states_and_jumps():
    ui(r"""
for (const enabled of [false,true]) {
  const render=await mount({settings:{desktop_page:enabled,launch_curtain:enabled,
    theme_music_consent:enabled,hub_music:enabled},key:enabled});
  const status=enabled?w.on:w.off;
  const tree=render();
  assert(text(content(tree)).includes(w.core_ready));
  for (const [name,detail,target] of [
    [w.start_universal,w.ready,'card'], [w.desktop_window,status,'backgrounds'],
    [w.launch_curtain,status+' · '+w.optional,'backgrounds'],
    [w.automatic_music,enabled?w.music_ready:w.setup_optional,'music'],
    [w.artwork_connections,enabled?w.key_ready:w.key_missing,'connections']
  ]) {
    const r=row(go(render,'start'),name);
    assert(text(r).includes(detail),name);
    button(r).props.onClick();
    assert.equal(nav(render(),target).props.current,true,target);
  }
}
const homeOnly=await mount({settings:{theme_music_consent:true,hub_music:false,home_music:true}});
assert(text(row(homeOnly(),w.automatic_music)).includes(w.music_ready));
const desktop=await mount({desktop:true});
assert(!row(desktop(),w.automatic_music));
assert(text(desktop()).includes(w.desktop_rest));
assert(text(row(desktop(),w.desktop_window)).includes(w.on));
assert(text(row(desktop(),w.launch_curtain)).includes(w.off));
""")


def test_background_sections_and_preview_notices():
    ui(r"""
for (const desktop of [false,true]) {
  const render=await mount({page:42,desktop,settings:{launch_curtain:true}});
  const tree=go(render,'backgrounds');
  assert.deepEqual(headings(tree),[w.live,w.desktop_window,w.launch_curtain,w.this_game+' · 42',w.storage_heading]);
  assert.equal(!!row(tree,w.home_video),!desktop);
  assert(text(tree).includes('3 MB'));
  assert(nodes(tree).some(n=>n.type===ctx.ScenePacks));
  for (const [response,success] of [
    [{ok:true,started:true},true], [{ok:true,started:false},false],
    [{ok:true},false], [{ok:true,started:1},false], [{ok:false,started:true},false]
  ]) {
    ctx._pcTestLaunchCurtain=async fromDesktop=>{assert.equal(fromDesktop,desktop);return response;};
    const pending=preview(render()).props.onClick();
    assert(!text(render()).includes(w.launch_curtain_tested));
    assert.equal(await pending,success);
    assert.equal(text(content(render())).includes(w.launch_curtain_tested),success);
    const message=success?w.launch_curtain_tested:w.error;
    const notice=nodes(content(render())).find(n=>text(n)===message);
    assert.equal(notice.props.className,success?'cps-status':'cps-status error');
    assert.equal(notice.props.role,success?'status':'alert');
  }
  assert(!text(go(render,'start')).includes(w.error));
}
const render=await mount();
const tree=go(render,'backgrounds');
assert.deepEqual(headings(tree),[w.live,w.desktop_window,w.launch_curtain,w.storage_heading]);
assert(!text(tree).includes(w.launch_curtain_test));
assert(!text(tree).includes(w.request));
""")


def test_preview_blocks_reentry_before_render_and_releases_after_failure():
    ui(r"""
const render=await mount({settings:{launch_curtain:true}});
const click=preview(go(render,'backgrounds')).props.onClick;
let calls=0, reject;
const deferred=new Promise((_,fail)=>{reject=fail;});
ctx._pcTestLaunchCurtain=()=>{calls++;return deferred;};
const first=click(), second=click();
assert.equal(calls,1);
assert(preview(render()).props.disabled);
reject(new Error('preview failed'));
assert.deepEqual(await Promise.all([first,second]),[false,false]);
assert(text(content(render())).includes(w.error));
assert(!preview(render()).props.disabled);
ctx._pcTestLaunchCurtain=async()=>({ok:true,started:true});
assert(await preview(render()).props.onClick());
assert(!text(content(render())).includes(w.error));
""")


def test_section_change_discards_late_action_and_refresh_notices():
    ui(r"""
for (const outcome of ['error','success','refresh error']) {
  const render=await mount({settings:{launch_curtain:true}});
  const tree=go(render,'backgrounds');
  let finish;
  ctx._pcTestLaunchCurtain=()=>new Promise(resolve=>{finish=resolve;});
  if(outcome==='refresh error') ctx.call=async()=>{throw new Error('offline');};
  const pending=preview(tree).props.onClick();
  // Navigation was already dispatched before React could disable the buttons.
  nav(tree,'start').props.onClick();
  assert(nav(render(),'start').props.current);
  finish({ok:outcome!=='error',started:true});
  await pending;
  const current=content(render());
  assert(!text(current).includes(w.error),outcome);
  assert(!text(current).includes(w.launch_curtain_tested),outcome);
  assert.equal(byClass(current,'cps-status busy').length,0);
}
""")


def test_dependencies_and_library_details():
    ui(r"""
function check(tree,label,...hints) {
  const r=row(tree,label);
  assert.equal(button(r).props.disabled,!!hints.length,label);
  for (const hint of hints) assert(text(r).includes(hint),label+' / '+hint);
}
for (const desktop_page of [true,false]) for (const live of [true,false]) {
  const render=await mount({settings:{desktop_page,live_bg:live?'always':'off'},tidy:live});
  const tree=go(render,'backgrounds');
  const pageHint=desktop_page?[]:[w.needs_desktop], liveHint=live?[]:[w.needs_live];
  check(tree,w.home_video,...liveHint);
  check(tree,'desktop_video',...pageHint,...liveHint);
  check(tree,'drive_filter',...pageHint);
  check(tree,'desktop_tidy',...pageHint,...(live?[]:['desktop_tidy_unsupported']));
}
for (const blocked of [false,true]) {
  const render=await mount({achievements:!blocked,tabs:blocked});
  check(go(render,'card'),w.latest_achievement,...(blocked?[w.needs_achievements]:[]));
  check(go(render,'library'),w.tabs,...(blocked?[w.tabs_managed]:[]));
  const game=await mount({page:blocked?0:42});
  const lib=go(game,'library');
  assert(text(row(lib,w.installed)).includes(w.home_installed_first_detail));
  assert(text(row(lib,w.sfw_mode)).includes(w.sfw_mode_detail));
  if (!blocked) assert(text(row(lib,w.sfw_hide_game)).includes(w.sfw_hide_game_detail));
  const connections=go(game,'connections');
  assert.equal(text(connections).includes(w.art_needs_game),blocked);
  assert.equal(nodes(connections).find(n=>text(n)===w.art_picker && n.props.onClick).props.disabled,blocked);
}
""")


def test_windows_installer_ast():
    ps = shutil.which("powershell.exe")
    if not ps:
        pytest.skip("Windows PowerShell 5.1 unavailable")
    run(ps, "-NoProfile", "-NonInteractive", "-Command", """
        if ($PSVersionTable.PSVersion.ToString(2) -ne '5.1') { exit 1 }
        $tokens = $errors = $null
        [void][System.Management.Automation.Language.Parser]::ParseFile(
            (Resolve-Path pc/install.ps1).Path, [ref]$tokens, [ref]$errors)
        if ($errors) { $errors | Out-String | Write-Error; exit 1 }
    """)


@pytest.mark.parametrize("script", ["pc/install.ps1", "pc/install_linux.sh", "deck/install_deck.sh"])
def test_next_steps(script):
    source = (ROOT / script).read_text(encoding="utf-8-sig")
    summary = source.split("Next steps", 1)[1]
    assert re.findall(r"""['"](\d)\. """, summary) == ["1", "2", "3"]
    for feature in ("Smooth start of a game", "Automatic music", "Community readers", "Profile sync"):
        assert feature in summary
    assert re.search(r"Profile sync .*only when .*file .*temporary Wi-Fi", summary)
    if script.endswith(".ps1"):
        assert "status.ps1" in summary and "uninstall.ps1" in summary


def run_summary(script, **env):
    """Execute only the post-install summary, without touching files or services."""
    source = (ROOT / script).read_text(encoding="utf-8")
    deck = script.startswith("deck/")
    start = source.index('    import sys as _sys' if deck else "    print('Installed and healthy.")
    end = source.index("    return 0" if deck else "\nfinally:", start)
    setup = dedent("""\
        import os, shlex
        from pathlib import Path
        root = Path('continue-bp')
        installed_ver = '1.0.0'
        target = Path('plugins/Continue')
    """)
    result = subprocess.run(
        [sys.executable, "-c", setup + dedent(source[start:end])], capture_output=True, timeout=10,
        env={**os.environ, **env, "LC_ALL": "C", "PYTHONIOENCODING": "ascii:strict"},
    )
    assert result.returncode == 0, result.stderr.decode("ascii", "replace")
    return result.stdout.decode("ascii")


def test_linux_summary_ascii_stdout():
    output = run_summary("pc/install_linux.sh")
    assert "use ... on a game page" in output
    assert "bash pc/install_linux.sh status" in output
    assert "bash pc/install_linux.sh uninstall" in output


@pytest.mark.parametrize("invoked,custom", [
    ("", None),
    ("install_deck.sh", None),
    ("deck/install_deck.sh", None),
    ("Downloads/O'Brien $test/setup script.sh", "/tmp/O'Brien $test/plugins & more"),
])
def test_deck_summary_ascii_stdout_and_commands(invoked, custom):
    script = "deck/install_deck.sh"
    assert 'export CONTINUE_DECK_SCRIPT="$0"' in (ROOT / script).read_text(encoding="utf-8")
    home = "/home/deck"
    output = run_summary(script, CONTINUE_DECK_SCRIPT=invoked, CONTINUE_DECK_HOME=home,
                         CONTINUE_DECK_PLUGINS_DIR=custom or home + "/homebrew/plugins")
    assert "Press ... for Quick Access" in output
    hints = [shlex.split(line.split(" with ", 1)[1]) for line in output.splitlines() if " with bash " in line]
    options = ["--plugins-dir", custom] if custom else []
    assert hints == [["bash", invoked or "install_deck.sh", action, *options] for action in ("status", "uninstall")]


def test_deck_summary_cyrillic_path_under_ascii_stdout():
    home = "/home/deck"
    output = run_summary(
        "deck/install_deck.sh",
        CONTINUE_DECK_SCRIPT="/home/deck/Загрузки/install_deck.sh",
        CONTINUE_DECK_HOME=home,
        CONTINUE_DECK_PLUGINS_DIR=home + "/homebrew/plugins",
    )
    assert "Installed Continue?" in output
    assert "Check status with bash " in output
    assert "Remove Continue? with bash " in output


@pytest.mark.parametrize("script", ["pc/install_linux.sh", "deck/install_deck.sh"])
def test_embedded_python_syntax(script):
    source = (ROOT / script).read_text(encoding="utf-8")
    blocks = re.findall(r"<<'(PY\w*)'\n(.*?)\n\1\n", source, re.S)
    assert blocks
    for _, body in blocks:
        ast.parse(body, filename=script)


@pytest.mark.parametrize("script", ["pc/install_linux.sh", "deck/install_deck.sh"])
def test_bash_syntax(script):
    bash = shutil.which("bash")
    if not bash or subprocess.run([bash, "--version"], input=b"", capture_output=True, timeout=10).returncode:
        pytest.skip("No working Bash available")
    run(bash, "-n", script)
