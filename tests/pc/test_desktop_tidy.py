"""Opt-in desktop tidy, isolated Chromium fixtures. Every browser request is fulfilled locally."""
from __future__ import annotations

import base64
import os
from pathlib import Path

import pytest

from test_desktop_page import ROOT, bundle, browser  # noqa: F401
import steam_vite
from test_pc_bundle_playwright_e2e import _mini_react_harness_js


def achievements(got=18, total=60):
    icon = 'data:image/svg+xml;base64,' + base64.b64encode(
        b'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="#956b34"/><path d="M16 16h32v20L32 52 16 36z" fill="#efda93"/></svg>'
    ).decode()
    return [dict(strID=str(i), strName=f'Achievement {i}', strDescription=f'Description {i}',
                 strImage=icon, bAchieved=i < got, bHidden=i >= total - 12,
                 rtUnlocked=1700000000 + i * 86400 if i < got else 0,
                 flAchieved=4.5 if i % 2 else 35.2) for i in range(total)]


def mount(browser, on=True, **options):
    include_tidy = options.pop('include_tidy', True)
    page = browser.new_page(viewport={'width': 1440, 'height': 1050})
    page.set_default_timeout(3500)
    errors = []
    requests = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    def respond(route):
        requests.append(route.request.url)
        route.fulfill(status=200, content_type='text/html', body='<html></html>')
    page.route('**/*', respond)
    page.goto('https://fixture.invalid/library/app/2124490')
    page.set_content((ROOT / 'tests/pc/desktop_tidy_fixture.html').read_text(encoding='utf-8'))
    page.evaluate(_mini_react_harness_js())
    settings = {'desktop_page': True, 'desktop_video': False, 'desktop_drive_filter': False,
                'desktop_tidy': on, **options.pop('settings', {})}
    cfg = {'settings': settings, 'desktop': True, 'gamepad': False,
           'card': {}, 'power': {'ac': False}, 'achievements': achievements(), **options}
    # The common bridge fixture needs a native play control. Tidy never edits it.
    page.evaluate("() => {const b=document.createElement('button');b.id='play';document.querySelector('#bar').append(b);}")
    page.evaluate((ROOT / 'tests/pc/desktop_page_fixture.cjs').read_text(encoding='utf-8'), cfg)
    page.evaluate((ROOT / 'tests/pc/desktop_tidy_fixture.cjs').read_text(encoding='utf-8'), cfg)
    page._native = page.evaluate('document.documentElement.outerHTML')
    page._native_ach = page.locator('#native-ach').evaluate('n=>n.outerHTML')
    source, _ = bundle()
    source = source.rsplit('})();', 1)[0] + 'window.__tidyReinstall=()=>{window.__continueDesktopTidy?.dispose?.();window.__continueDesktopTidy=installDesktopTidy();};})();'
    if not include_tidy:
        source = source.replace((ROOT / 'pc/desktop_tidy.js').read_text(encoding='utf-8'), '')
    page.add_script_tag(content=source)
    page.wait_for_function('window.__dt && window.__ghPC')
    page.evaluate("window.__dt.language('en')")
    page._tidy_errors = errors
    page._tidy_requests = requests
    return page


def publish(page, **values):
    page.evaluate('v => {Object.assign(window.__tidyConfig.settings,v);Object.assign(window.__fixture.settings,v);return window.__dt.publish({...window.__tidyConfig.settings});}', values)


def native_dom(page):
    # add_script_tag is the test injector; exclude it from the native document comparison.
    return page.evaluate("() => {const n=document.documentElement.cloneNode(true);n.querySelectorAll('script').forEach(x=>x.remove());return n.outerHTML;}")


def test_default_off_native_byte_identical(browser):
    page = mount(browser, on=False)
    page.wait_for_timeout(150)
    assert native_dom(page) == page._native
    assert page.evaluate('window.__achRequests') == []
    assert page._tidy_errors == []
    page.close()


def test_no_page_passes_behind_a_running_game(browser):
    page = mount(browser)
    page.wait_for_selector('[data-continue-tidy-replaced]', state='attached')
    page.evaluate("""() => { document.hasFocus=()=>!window.__game;
      Object.defineProperty(window.SteamUIStore,'MainRunningApp',{configurable:true,get:()=>window.__game?{appid:1}:null});
      window.__passes=0; window.__game=true;
      new MutationObserver(list=>{window.__passes+=list.length;}).observe(document.body,{subtree:true,attributes:true,childList:true}); }""")
    page.wait_for_timeout(1800)
    assert page.evaluate('window.__passes') == 0
    page.evaluate('window.__game=false')
    page.wait_for_function('window.__passes > 0')
    assert page._tidy_errors == []
    page.close()


def test_card_rows_latest_tooltip_and_navigation(browser):
    page = mount(browser)
    card = page.locator('.continue-tidy-ach')
    card.wait_for()
    assert '18 of 60 (30%)' in card.inner_text()
    assert page.locator('.continue-tidy-latest').inner_text().startswith('Achievement 17')
    assert 'Description 17' in page.locator('.continue-tidy-latest').inner_text()
    assert page.locator('.continue-tidy-locked .is-hidden').count() == 3
    assert page.locator('.continue-tidy-locked .is-more').count() == 1
    assert page.locator('.continue-tidy-locked').evaluate('n => new Set([...n.children].map(x=>x.offsetTop)).size') == 1
    assert page.locator('.continue-tidy-got').evaluate('n => new Set([...n.children].map(x=>x.offsetTop)).size') <= 2
    assert page.locator('.continue-tidy-rare').count() > 0
    tile = page.locator('.continue-tidy-locked .continue-tidy-tile').first
    before = card.bounding_box()
    tile.hover()
    page.locator('.continue-tidy-tip').wait_for(state='visible')
    assert 'Achievement' in page.locator('.continue-tidy-tip').inner_text()
    assert card.bounding_box() == before
    tip = page.locator('.continue-tidy-tip').bounding_box()
    assert tip['x'] >= 0 and tip['x'] + tip['width'] <= 1440
    assert tip['y'] >= 0 and tip['y'] + tip['height'] <= 1050
    card.click(position={'x': 10, 'y': 10})
    assert page.evaluate('window.__navigations') == ['/library/app/2124490/achievements/my/individual']
    assert page._tidy_errors == []
    page.close()


def test_perfect_and_no_achievements(browser):
    page = mount(browser, achievements=achievements(8, 8))
    assert page.locator('.continue-tidy-perfect').inner_text() == 'All unlocked'
    assert page.locator('.continue-tidy-locked').count() == 0
    page.close()
    page = mount(browser, achievements=[])
    native = page.locator('#native-ach').evaluate('n=>n.outerHTML')
    page.wait_for_timeout(150)
    assert page.locator('.continue-tidy-ach').count() == 0
    assert page.locator('#native-ach').is_visible()
    assert page.locator('#native-ach').evaluate('n=>n.outerHTML') == native
    page.close()


@pytest.mark.parametrize('got,total', [(199, 200), (999, 1000), (200, 200)])
def test_only_complete_achievements_display_one_hundred_percent(browser, got, total):
    page = mount(browser, achievements=achievements(got, total))
    page.locator('.continue-tidy-ach').wait_for()
    for language in ('en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'):
        page.evaluate('l=>window.__dt.language(l)', language)
        text = page.locator('.continue-tidy-count').inner_text()
        assert ('100' in text.rsplit('(', 1)[-1]) is (got == total)
        width = page.locator('.continue-tidy-bar>i').evaluate('n=>parseFloat(n.style.width)')
        assert width == pytest.approx(got / total * 100)
        assert (width == 100) is (got == total)
    assert page._tidy_errors == []
    page.close()


@pytest.mark.parametrize('width', [900, 1440, 2560])
@pytest.mark.parametrize('result', ['success', 'empty', 'error'])
def test_achievement_loading_reserves_downstream_geometry(browser, width, result):
    page = mount(browser, delayed=True)
    page.set_viewport_size({'width': width, 'height': 1050})
    page.wait_for_function('window.__achRequests.length===1')
    page.wait_for_timeout(100)
    before = page.locator('#cards').bounding_box()
    page.evaluate("result=>{if(result==='empty')window.__tidyConfig.achievements.length=0;"
                  "if(result==='error')window.__tidyConfig.reject=true;window.__resolveAchievements();}", result)
    if result == 'success':
        page.locator('.continue-tidy-ach').wait_for()
    else:
        page.wait_for_function('window.__continueDesktopTidy.achievementRequests.inflight.size===0')
    page.wait_for_timeout(100)
    after = page.locator('#cards').bounding_box()
    assert after == before
    assert page._tidy_errors == []
    page.close()


@pytest.mark.parametrize('width', [900, 1440, 2560])
def test_width_fit_remainders_and_locale(browser, width):
    page = mount(browser, achievements=achievements(50, 100))
    page.set_viewport_size({'width': width, 'height': 1050})
    page.locator('.continue-tidy-ach').wait_for()
    page.wait_for_timeout(80)
    for kind, expected in [('got', 49), ('locked', 50)]:
        row = page.locator('.continue-tidy-' + kind)
        assert row.evaluate('n=>n.scrollWidth<=n.clientWidth')
        values = row.locator(':scope > *').all_text_contents()
        represented = sum(int(text[1:]) if text.startswith('+') else 1 for text in values)
        assert represented == expected
        rows = row.evaluate('n=>Object.values([...n.children].reduce((a,c)=>(a[c.offsetTop]=(a[c.offsetTop]||0)+1,a),{}))')
        assert len(rows) <= (2 if kind == 'got' else 1)
        assert len(rows) <= 1 or min(rows) > 1
    assert page.locator('.continue-tidy-locked .is-hidden').count() <= 3
    page.evaluate("window.__dt.language('de')")
    assert page.locator('.continue-tidy-count').inner_text() == '50 von 100 (50 %)'
    assert '4,5' in page.locator('.continue-tidy-latest .continue-tidy-meta').inner_text()
    page.close()


def test_no_anchors_and_reused_sections(browser):
    page = mount(browser)
    page.locator('.continue-tidy-ach').wait_for()
    page.evaluate("document.querySelector('#dlc .fixture-dlc-DLCSection').className='unknown-content'")
    # Art descendants alone do not identify a DLC section: unknown must be restored.
    page.wait_for_function("!document.querySelector('#dlc').hasAttribute('data-continue-tidy-hidden')")
    assert page.locator('[data-continue-tidy-pill=dlc]').count() == 0
    assert page.locator('#dlc').is_visible()
    page.evaluate("document.querySelector('#links').className='missing-links-anchor'")
    page.wait_for_function("document.querySelector('.continue-tidy-ach')===null")
    assert page.locator('[data-continue-tidy]').count() == 0
    assert page._tidy_errors == []
    page.close()


def test_cache_expiry_and_no_duplicate_inflight(browser):
    page = mount(browser, delayed=True)
    page.wait_for_function('window.__achRequests.length===1')
    for _ in range(4):
        publish(page, desktop_show_review=False)
    assert len(page.evaluate('window.__achRequests')) == 1
    page.evaluate('window.__tidyConfig.delayed=false;window.__resolveAchievements()')
    page.locator('.continue-tidy-ach').wait_for()
    page.evaluate('Date.now=(()=>{const original=Date.now;return ()=>original()+61000;})()')
    publish(page, desktop_show_review=False)
    page.wait_for_function('window.__achRequests.length===2')
    page.close()


@pytest.mark.parametrize('route', ['/index.html', '/library'])
def test_desktop_selection_when_window_has_no_app_history(browser, route):
    page = mount(browser, route=route)
    page.locator('.continue-tidy-ach[data-appid="2124490"]').wait_for()
    page.evaluate("() => {window.__tidyConfig.delayed=true;window.uiStore.currentGameListSelection={nAppId:999};document.body.append(document.createComment('selection changed'));}")
    page.wait_for_function('window.__achRequests.length===2')
    assert page.locator('.continue-tidy-ach').count() == 0
    assert page._tidy_errors == []
    page.close()


def test_news_lazy_loading_and_persistence(browser):
    page = mount(browser)
    news = page.locator('[data-continue-tidy-pill="news"]')
    assert news.inner_text() == 'News: hidden (3)'
    assert not page.locator('#news-day').is_visible()
    assert page.locator('#player-event').is_visible()
    page.evaluate('window.__appendNews()')
    page.wait_for_function("document.querySelector('[data-continue-tidy-pill=news]').textContent.includes('(4)')")
    assert not page.locator('#lazy-news').is_visible()
    news.click()
    page.wait_for_function('window.__tidyCalls.length === 1')
    assert page.evaluate('window.__tidyCalls[0]') == ['desktop_show_news', True]
    assert page.locator('#news-day').is_visible()
    assert news.inner_text() == 'News: shown (4)'
    # A backend acknowledgement re-syncs the page; it must not cancel the reveal pulse.
    page.wait_for_timeout(100)
    assert page.locator('#news-one').get_attribute('data-continue-tidy-pulse') == '1'
    publish(page, desktop_tidy=False)
    assert page.locator('[data-continue-tidy-pulse]').count() == 0
    assert page.locator('#lazy-news').is_visible()
    page.close()


def test_news_days_hidden_with_live_steam_wrappers(browser):
    # Desktop Steam (Dec 2026) wraps a day's events in unclassed <div>/Panel layers and puts an
    # empty <div> inside the date header; a day of only collapsed news must not leave its date behind.
    page = mount(browser)
    page.locator('[data-continue-tidy-pill="news"]').wait_for()
    page.evaluate("""() => {
      const day = (id, body) => `<div id="${id}" class="fixture-ev-AppActivityDay"><h4 class="fixture-ev-AppActivityDate">24 Sep<div></div></h4>`
        + `<div><div class="Panel">${body}</div></div></div>`;
      document.querySelector('#mixed-day').insertAdjacentHTML('afterend',
        day('live-news-day', '<div id="live-news" class="fixture-ev-Event Panel"><div class="Panel"><div class="fixture-ev-PartnerEventFeatured">Patch notes</div></div></div>')
        + day('live-friend-day', '<div id="live-friend" class="fixture-ev-Event Panel"><span>A friend added this game to the wishlist</span></div>'));
    }""")
    page.wait_for_function("document.querySelector('#live-news-day')?.getAttribute('data-continue-tidy-empty')==='1'")
    assert not page.locator('#live-news-day').is_visible()
    assert page.locator('#live-friend-day').is_visible() and page.locator('#live-friend').is_visible()
    assert page.locator('#live-friend-day').get_attribute('data-continue-tidy-empty') == '0'
    page.locator('[data-continue-tidy-pill="news"]').click()
    page.wait_for_function("document.querySelector('#live-news-day').getAttribute('data-continue-tidy-empty')==='0'")
    assert page.locator('#live-news').is_visible()
    assert page._tidy_errors == []
    page.close()


def test_sections_and_master_off_restore(browser):
    page = mount(browser)
    page.locator('.continue-tidy-ach').wait_for()
    assert page.locator('#media').is_visible() and page.locator('#cards').is_visible()
    assert page.locator('#unknown').get_attribute('data-continue-tidy-section') is None
    assert not page.locator('#dlc').is_visible() and not page.locator('#review').is_visible()
    assert not page.locator('#community-wrap').is_visible()
    assert page.locator('[data-continue-tidy-pill=dlc]').inner_text() == 'DLC (2) ▾'
    for kind in ('dlc', 'review', 'community'):
        page.locator(f'.continue-tidy-pills [data-continue-tidy-pill={kind}], .continue-tidy-actbar [data-continue-tidy-pill={kind}]').click()
        target = page.locator('#community-wrap' if kind == 'community' else '#' + kind)
        assert target.is_visible()
        assert target.get_attribute('data-continue-tidy-pulse') == '1'
        assert page.locator('[data-continue-tidy-pulse]').count() == 1
    assert page.locator('.fixture-cards-CardsSection').evaluate('n => new Set([...n.children].map(x=>x.offsetTop)).size') == 1
    publish(page, desktop_tidy=False)
    assert native_dom(page) == page._native
    assert page.evaluate('window.__continueDesktopTidy.active') is False
    assert page._tidy_errors == []
    page.close()


def test_review_spotlight_variant_from_sm2_dump(browser):
    page = mount(browser, spotlightReview=True)
    page.locator('.continue-tidy-ach').wait_for()
    review = page.locator('#spotlight-review')
    assert not review.is_visible()
    page.locator('[data-continue-tidy-pill=review]').click()
    assert review.is_visible()
    page.wait_for_function("window.__tidyCalls.some(a=>a[0]==='desktop_show_review'&&a[1]===true)")
    publish(page, desktop_tidy=False)
    assert native_dom(page) == page._native
    assert page._tidy_errors == []
    page.close()


@pytest.mark.parametrize('options', [{'gamepad': True}, {'missing': True}, {'desktop': False}])
def test_bp_and_missing_modules_noop(browser, options):
    page = mount(browser, **options)
    page.wait_for_timeout(150)
    if options.get('gamepad'):
        # The pre-existing BP adapter adds its own stylesheet. Compare with that same bundle
        # minus tidy, so this checks tidy's effect without pretending BP has no adapter.
        baseline = mount(browser, include_tidy=False, **options)
        baseline.wait_for_timeout(150)
        assert native_dom(page) == native_dom(baseline)
        baseline.close()
    else:
        assert native_dom(page) == page._native
    assert page.locator('[data-continue-tidy]').count() == 0
    assert page.evaluate('window.__achRequests') == []
    assert page._tidy_errors == []
    page.close()


@pytest.mark.parametrize('raw', ['{bad json', {'result': 2}, None, {'result': 1, 'data': {'rgAchievements': [{}]}}])
def test_guarded_api_fallback(browser, raw):
    got = achievements(3, 3)
    fallback = {'nTotal': 20, 'nAchieved': 3, 'vecHighlight': got,
                'vecAchievedHidden': [got[0]], 'vecUnachieved': achievements(0, 8)}
    page = mount(browser, raw=raw, fallback=fallback)
    page.locator('.continue-tidy-ach').wait_for()
    assert '3 of 20 (15%)' in page.locator('.continue-tidy-count').inner_text()
    assert page.locator('.continue-tidy-latest .continue-tidy-name').inner_text() == 'Achievement 2'
    assert page._tidy_errors == []
    page.close()


def test_cache_hidden_window_and_disabled_parent(browser):
    page = mount(browser)
    page.locator('.continue-tidy-ach').wait_for()
    for _ in range(3):
        publish(page, desktop_show_news=False)
    assert len(page.evaluate('window.__achRequests')) == 1
    page.evaluate("window.__hidden=true;document.dispatchEvent(new Event('visibilitychange'));window.__appendNews()")
    page.wait_for_timeout(100)
    assert page.locator('#lazy-news').get_attribute('data-continue-tidy-news') is None
    page.evaluate("window.__hidden=false;document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_function("document.querySelector('#lazy-news').getAttribute('data-continue-tidy-news')==='1'")
    publish(page, desktop_page=False)
    assert page.locator('[data-continue-tidy]').count() == 0
    assert page.evaluate('window.__continueDesktopTidy.active') is False
    page.close()


def test_opt_in_setting_in_all_languages_and_parent_disabled(browser):
    page = mount(browser, on=False)
    for language in ('en','ru','uk','de','es','pt-br','zh-cn'):
        page.evaluate('l=>window.__dt.language(l)', language)
        page.evaluate('window.__dt.settings()')
        label = page.evaluate("window.__dt.text('desktop_tidy')")
        assert label and label != 'desktop_tidy'
        page.wait_for_function("s=>document.querySelector('#bp').textContent.includes(s)", arg=label)
        assert page.locator('.cps-label').filter(has_text=label).count() == 1
    publish(page, desktop_page=False)
    page.evaluate("window.__dt.language('en')")
    page.evaluate('window.__dt.settings()')
    label = 'Tidy game page'
    page.wait_for_function("s=>document.querySelector('#bp').textContent.includes(s)", arg=label)
    row = page.locator('.cps-label').filter(has_text=label).locator('..')
    assert row.get_by_role('button').is_disabled()
    page.close()


def test_tidy_settings_backend_defaults_validation_and_persistence(tmp_path, monkeypatch):
    from test_pc_bundle_playwright_e2e import _load_gamehub
    mod = _load_gamehub()
    app = tmp_path / 'app'
    app.mkdir()
    (app / 'RELEASE.json').write_text('{"channel":"public","version":"0.2.0"}', encoding='utf-8', newline='\n')
    cfg = mod.Config(app, root=tmp_path / 'data', steam=tmp_path / 'steam')
    cfg.plugin = ROOT / 'plugin'
    import sys
    sys.path.insert(0, str(ROOT / 'plugin/py_modules'))
    from ddsaves import _common
    monkeypatch.setattr(_common, 'steam_libraries', lambda: [])
    cfg.root.mkdir(parents=True)
    (cfg.root / 'settings.json').write_text('{"trophy_toast_enabled":false,"trophy_sound_enabled":false}', encoding='utf-8', newline='\n')
    backend = mod.Backend(cfg)
    keys = ('desktop_tidy','desktop_show_news','desktop_show_dlc','desktop_show_review','desktop_show_community')
    try:
        assert backend.call('get_settings', [])['desktop_activity'] == 'all'
        assert backend.call('set_setting', ['desktop_activity', 'mine'])['desktop_activity'] == 'mine'
        for bad in ('MINE', 'everyone', 1, None, True):
            assert backend.call('set_setting', ['desktop_activity', bad])['desktop_activity'] == 'mine'
        assert backend.call('set_setting', ['desktop_activity', 'all'])['desktop_activity'] == 'all'
        assert all(backend.call('get_settings', [])[key] is False for key in keys)
        for key in keys:
            assert backend.call('set_setting', [key, True])[key] is True
            for bad in ('true', 1, None):
                assert backend.call('set_setting', [key, bad])[key] is True
            assert backend.call('set_setting', [key, False])[key] is False
        import json
        persisted = json.loads((cfg.root / 'settings.json').read_text(encoding='utf-8'))
        assert all(persisted[key] is False for key in keys)
    finally:
        backend.close()


def test_reinjection_and_stale_requests(browser):
    a, b = achievements(), achievements(4, 10)
    a[17]['strName'] = 'Game A latest'
    b[3]['strName'] = 'Game B latest'
    page = mount(browser, delayed=True, achievementsByApp={'2124490': a, '999': b})
    page.wait_for_function('window.__achRequests.length === 1')
    page.evaluate("window.__tidyRoute('/library/app/999')")
    assert page.locator('.continue-tidy-ach').count() == 0
    page.wait_for_function('window.__achRequests.length===2')
    page.evaluate("window.__resolveAchievementFor('999')")
    page.locator('.continue-tidy-ach').wait_for()
    assert page.locator('.continue-tidy-latest .continue-tidy-name').inner_text() == 'Game B latest'
    page.evaluate("window.__resolveAchievementFor('2124490')")
    page.wait_for_timeout(100)
    assert page.locator('.continue-tidy-ach[data-appid="2124490"]').count() == 0
    assert page.locator('.continue-tidy-latest .continue-tidy-name').inner_text() == 'Game B latest'
    page.locator('.continue-tidy-ach').click(position={'x': 10, 'y': 10})
    assert page.evaluate('window.__navigations') == ['/library/app/999/achievements/my/individual']
    page.evaluate('window.__tidyConfig.delayed=false')
    page.add_script_tag(content=bundle()[0])
    page.locator('.continue-tidy-ach').wait_for()
    assert page.locator('.continue-tidy-ach').count() == 1
    assert page.locator('.continue-tidy-pills').count() == 1
    assert page.locator('.continue-tidy-latest .continue-tidy-name').inner_text() == 'Game B latest'
    assert page._tidy_errors == []
    page.close()


@pytest.mark.parametrize('failure', ['failSettings', 'refuseSettings'])
def test_only_confirmed_pill_settings_are_published(browser, failure):
    page = mount(browser, delayedSettings=True, **{failure: ['desktop_show_dlc']})
    page.locator('[data-continue-tidy-pill=news]').click()
    page.locator('[data-continue-tidy-pill=dlc]').click()
    page.wait_for_function('window.__settingResolvers.length===1')
    assert page.locator('#dlc').is_visible()
    page.evaluate('window.__settingResolvers[0].resolve()')
    page.wait_for_function('window.__settingResolvers.length===2')
    page.evaluate('window.__settingResolvers[1].resolve()')
    page.wait_for_timeout(100)
    assert not page.locator('#dlc').is_visible()
    assert page.locator('#news-day').is_visible()
    saved = page.evaluate('window.__tidyConfig.settings')
    assert saved['desktop_show_news'] is True and saved.get('desktop_show_dlc', False) is False
    feedback = page.locator('.continue-tidy-save-status')
    assert feedback.get_attribute('role') == 'status'
    assert 'Not saved' in feedback.inner_text()
    page.evaluate('window.__tidyConfig.failSettings=[];window.__tidyConfig.refuseSettings=[]')
    feedback.get_by_role('button', name='Not saved — Retry').click()
    page.wait_for_function('window.__settingResolvers.length===3')
    assert feedback.is_visible() and feedback.get_by_role('button').is_disabled()
    page.evaluate('window.__settingResolvers[2].resolve()')
    feedback.wait_for(state='detached')
    assert page.locator('#dlc').is_visible()
    assert page.evaluate('window.__tidyConfig.settings.desktop_show_dlc') is True
    assert page.evaluate('window.__tidyCalls')[-1] == ['desktop_show_dlc', True]
    page.close()
    page = mount(browser, settings=saved)
    assert page.locator('[data-continue-tidy-pill=news]').get_attribute('aria-expanded') == 'true'
    assert not page.locator('#dlc').is_visible()
    page.close()


def test_successful_empty_api_is_authoritative(browser):
    page = mount(browser, achievements=[], fallback={'nTotal': 20, 'nAchieved': 3, 'vecHighlight': achievements(3, 3)})
    page.wait_for_timeout(150)
    assert page.locator('.continue-tidy-ach').count() == 0
    assert page.locator('#native-ach').evaluate('n=>n.outerHTML') == page._native_ach
    assert page.evaluate('window.__storeRequests') == []
    page.close()


def test_unknown_fallback_remainder_is_not_secret(browser):
    locked = achievements(0, 1)[0]
    locked.update(strID='visible-locked', bHidden=False)
    page = mount(browser, raw=None, fallback={'nTotal': 20, 'nAchieved': 3, 'vecHighlight': achievements(3, 3), 'vecUnachieved': [locked]})
    page.locator('.continue-tidy-ach').wait_for()
    assert page.locator('.continue-tidy-locked .is-hidden').count() == 0
    assert page.locator('.continue-tidy-locked .is-more').inner_text() == '+16'
    page.close()


def test_https_icons_use_only_the_existing_bridge(browser):
    icon = achievements(1, 1)[0]['strImage']
    items = achievements()
    url = 'https://community.fastly.steamstatic.com/steamcommunity/public/images/apps/2124490/' + 'a' * 40 + '.jpg'
    for item in items:
        item['strImage'] = url
    page = mount(browser, achievements=items, proxyImage=icon)
    page.locator('.continue-tidy-ach').wait_for()
    page.wait_for_timeout(150)
    assert not any('steamstatic.com' in request for request in page._tidy_requests)
    assert page.evaluate('window.__iconProxyCalls.length') > 0
    assert page.locator('.continue-tidy-latest img').get_attribute('src') == icon
    page.close()


@pytest.mark.parametrize('missing', ['route', 'links'])
def test_click_on_stale_pill_is_ignored(browser, missing):
    page = mount(browser)
    page.locator('.continue-tidy-ach').wait_for()
    page.evaluate("kind=>{const button=document.querySelector('[data-continue-tidy-pill=news]');if(kind==='route')window.SteamUIStore.WindowStore.SteamUIWindows[0].m_history.location.pathname='/library/home';else document.querySelector('#links').className='missing';button.click();}", missing)
    page.wait_for_timeout(100)
    assert page._tidy_errors == []
    assert page.evaluate('window.__tidyCalls') == []
    page.close()


def test_two_column_achievement_row_has_no_orphan(browser):
    page = mount(browser, achievements=achievements(4, 10))
    page.locator('.continue-tidy-ach').wait_for()
    # The tidy grid sizes the columns; narrow the right track itself.
    page.evaluate("document.querySelector('#columns').style.setProperty('grid-template-columns','minmax(0,1fr) 140px','important');window.dispatchEvent(new Event('resize'))")
    page.wait_for_timeout(100)
    row = page.locator('.continue-tidy-got')
    rows = row.evaluate('n=>Object.values([...n.children].reduce((a,c)=>(a[c.offsetTop]=(a[c.offsetTop]||0)+1,a),{}))')
    assert len(rows) == 1 or min(rows) > 1
    assert row.locator('.is-more').inner_text() == '+2'
    page.close()


def test_tooltip_closes_when_native_achievement_anchor_disappears(browser):
    page = mount(browser)
    tile = page.locator('.continue-tidy-locked .continue-tidy-tile').first
    tile.dispatch_event('pointerover')
    assert page.locator('.continue-tidy-tip').is_visible()
    page.evaluate("document.querySelectorAll('.fixture-ach-RightAchievementSection,.fixture-ach-UnachievedSection').forEach(n=>n.className='unknown')")
    page.wait_for_function('!document.querySelector(".continue-tidy-ach")')
    assert not page.locator('.continue-tidy-tip').is_visible()
    page.close()


@pytest.mark.parametrize('kind', ['unknownDay', 'unknownDayText', 'sharedCommunity', 'sharedCommunityText', 'emptyCommunity'])
def test_unknown_neighbors_and_empty_community_remain_native(browser, kind):
    page = mount(browser, **{kind: True})
    page.locator('.continue-tidy-ach').wait_for()
    if kind == 'unknownDay':
        assert page.locator('#unknown-day').is_visible()
    elif kind == 'unknownDayText':
        assert page.locator('#news-day').is_visible()
        assert 'Native unknown text event' in page.locator('#news-day').inner_text()
    elif kind == 'sharedCommunity':
        assert page.locator('#community-neighbor').is_visible()
        assert not page.locator('#community').is_visible()
    elif kind == 'sharedCommunityText':
        assert page.locator('#community-wrap').is_visible()
        assert 'Native neighboring text' in page.locator('#community-wrap').inner_text()
    else:
        assert page.locator('[data-continue-tidy-pill=community]').count() == 0
        assert page.locator('#empty-community').is_visible()
    publish(page, desktop_tidy=False)
    assert native_dom(page) == page._native
    page.close()


def test_icons_from_steams_own_cache_load_without_the_bridge(browser):
    """The Vite client gives icons as local URLs of the page's own origin; anything else there stays a placeholder."""
    items = achievements(6, 3)
    digest = 'a4' * 20
    local = [f'https://steamloopback.host/clientassets/achievements/2651280/{digest}.{ext}' for ext in ('jpg', 'png')]
    wrong = ['https://steamloopback.host/clientassets/achievements/2651280/../../index.html',
             f'https://steamloopback.host.example/clientassets/achievements/2651280/{digest}.jpg',
             f'https://steamloopback.host/clientassets/achievements/2651280/{digest}.svg',
             f'https://steamloopback.host/routes/{digest}.jpg']
    for item, url in zip(items, local + wrong):
        item['strImage'] = url
    page = mount(browser, achievements=items)
    sources = page.evaluate("[...document.querySelectorAll('.continue-tidy-ach img,.continue-tidy-row img,"
                            ".continue-tidy-latest img')].map(n=>n.getAttribute('src'))")
    assert sources and set(local) & set(sources)
    assert not set(wrong) & set(sources)
    asked = {url for call in page.evaluate('window.__iconProxyCalls') for url in call[1]}
    assert not set(local) & asked
    page.close()


def icon_backend():
    import threading
    from test_pc_bundle_playwright_e2e import _load_gamehub
    mod = _load_gamehub()
    backend = mod.Backend.__new__(mod.Backend)
    backend._tidy_icon_gate = threading.Lock()
    backend._tidy_icon_slots = threading.BoundedSemaphore(4)
    backend._tidy_icon_cache = {}
    backend.is_sfw_hidden = lambda appid: False
    return mod, backend


def test_card_fills_native_right_column_as_in_both_owner_references(browser):
    page = mount(browser)
    page.locator('.continue-tidy-ach').wait_for()
    card, right, activity = [page.locator(selector).bounding_box() for selector in ('.continue-tidy-ach', '#right', '#left')]
    assert abs(card['x']-right['x']) <= 1
    assert abs(card['width']-right['width']) <= 1
    assert card['x'] > activity['x'] + activity['width']
    assert card['y'] < page.locator('#media').bounding_box()['y']
    page.close()


@pytest.mark.parametrize('kind', ['native-ach', 'dlc', 'review'])
def test_unknown_right_column_sibling_stays_visible(browser, kind):
    page = mount(browser)
    page.locator('.continue-tidy-ach').wait_for()
    page.evaluate("id=>document.getElementById(id).append(Object.assign(document.createElement('div'),{id:'right-neighbor',textContent:'Unrelated native section'}))", kind)
    page.wait_for_timeout(100)
    assert page.locator('#right-neighbor').is_visible()
    if kind == 'native-ach':
        assert page.locator('.continue-tidy-ach').is_visible()
    publish(page, desktop_tidy=False)
    assert page.locator('#right-neighbor').is_visible()
    assert page._tidy_errors == []
    page.close()


def test_setting_queue_orders_writes_across_module_reinjection(browser):
    page = mount(browser, delayedSettings=True)
    page.locator('[data-continue-tidy-pill=news]').click()
    page.locator('[data-continue-tidy-pill=dlc]').click()
    page.wait_for_function('window.__settingResolvers.length===1')
    page.evaluate('window.__tidyReinstall()')
    page.locator('[data-continue-tidy-pill=dlc]').click()
    page.locator('[data-continue-tidy-pill=dlc]').click()
    page.wait_for_timeout(100)
    assert page.evaluate('window.__tidyCalls.length') == 1
    page.evaluate('window.__settingResolvers[0].resolve()')
    page.wait_for_function('window.__settingResolvers.length===2')
    page.evaluate('window.__settingResolvers[1].resolve()')
    page.wait_for_function('window.__settingResolvers.length===3')
    page.evaluate('window.__settingResolvers[2].resolve()')
    page.wait_for_function('window.__settingResolvers.length===4')
    page.evaluate('window.__settingResolvers[3].resolve()')
    page.wait_for_timeout(100)
    assert page.evaluate('window.__tidyConfig.settings.desktop_show_dlc') is False
    assert page.evaluate('window.__tidyConfig.settings.desktop_show_news') is True
    assert not page.locator('#dlc').is_visible()
    assert page.locator('#news-day').is_visible()
    assert page._tidy_errors == []
    page.close()


@pytest.mark.parametrize('kind', ['native-ach', 'dlc', 'review'])
def test_missing_section_class_does_not_hide_unknown_neighbor(browser, kind):
    page = mount(browser)
    page.locator('.continue-tidy-ach').wait_for()
    page.evaluate("id=>{const wrapper=document.getElementById(id);wrapper.querySelector('.fixture-sec-AppDetailsSection').classList.remove('fixture-sec-AppDetailsSection');wrapper.append(Object.assign(document.createElement('div'),{id:'fallback-neighbor',textContent:'Unrelated native content'}));}", kind)
    page.wait_for_timeout(100)
    assert page.locator('#fallback-neighbor').is_visible()
    if kind == 'native-ach':
        assert page.locator('.continue-tidy-ach').count() == 0
        assert page.locator('.fixture-ach-RightAchievementSection').is_visible()
    assert page._tidy_errors == []
    page.close()


def test_unfinished_achievement_request_is_shared_across_reinjection(browser):
    page = mount(browser, delayed=True)
    page.wait_for_function('window.__achRequests.length===1')
    page.evaluate('window.__tidyReinstall();window.__tidyReinstall()')
    page.wait_for_timeout(100)
    assert len(page.evaluate('window.__achRequests')) == 1
    assert page.evaluate('window.__continueDesktopTidy.achievementRequests.listeners.size') == 1
    page.evaluate("window.__resolveAchievementFor('2124490')")
    page.locator('.continue-tidy-ach').wait_for()
    assert page.locator('.continue-tidy-latest .continue-tidy-name').inner_text() == 'Achievement 17'
    assert page.locator('.continue-tidy-ach').count() == 1
    assert page._tidy_errors == []
    page.close()


def test_hidden_route_change_defers_dom_work_until_visible(browser):
    page = mount(browser)
    page.locator('.continue-tidy-ach').wait_for()
    page.evaluate("window.__hidden=true;document.dispatchEvent(new Event('visibilitychange'));window.__tidyConfig.delayed=true;window.__tidyRoute('/library/app/999')")
    page.wait_for_timeout(100)
    assert page.locator('.continue-tidy-ach[data-appid=\"2124490\"]').count() == 1
    assert len(page.evaluate('window.__achRequests')) == 1
    page.evaluate("window.__hidden=false;document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_function('window.__achRequests.length===2')
    assert page.locator('.continue-tidy-ach[data-appid=\"2124490\"]').count() == 0
    page.evaluate("window.__resolveAchievementFor('999')")
    page.locator('.continue-tidy-ach[data-appid=\"999\"]').wait_for()
    assert page._tidy_errors == []
    page.close()


def test_zero_unlocked_uses_unachieved_section_anchor(browser):
    page = mount(browser, achievements=achievements(0, 43), noFeatured=True)
    page.locator('.continue-tidy-ach').wait_for()
    assert page.locator('.continue-tidy-count').inner_text() == '0 of 43 (0%)'
    assert page.locator('.continue-tidy-latest').count() == 0
    assert page.locator('.continue-tidy-locked .is-hidden').count() <= 3
    publish(page, desktop_tidy=False)
    assert native_dom(page) == page._native
    page.close()


def test_failed_pending_api_defers_fallback_until_visible(browser):
    page = mount(browser, delayed=True, reject=True, fallback={'nTotal': 20, 'nAchieved': 3, 'vecHighlight': achievements(3, 3)})
    page.wait_for_function('window.__achRequests.length===1')
    page.evaluate("window.__hidden=true;document.dispatchEvent(new Event('visibilitychange'));window.__resolveAchievementFor('2124490')")
    page.wait_for_timeout(100)
    assert page.evaluate('window.__storeRequests') == []
    page.evaluate("window.__hidden=false;document.dispatchEvent(new Event('visibilitychange'))")
    page.locator('.continue-tidy-ach').wait_for()
    assert page.locator('.continue-tidy-count').inner_text() == '3 of 20 (15%)'
    assert len(page.evaluate('window.__achRequests')) == 1
    assert len(page.evaluate('window.__storeRequests')) == 1
    page.close()


def test_queued_pill_choice_survives_reinjection_without_another_click(browser):
    page = mount(browser, delayedSettings=True)
    page.locator('[data-continue-tidy-pill=news]').click()
    page.locator('[data-continue-tidy-pill=dlc]').click()
    page.wait_for_function('window.__settingResolvers.length===1')
    page.evaluate('window.__tidyReinstall()')
    page.evaluate('window.__settingResolvers[0].resolve()')
    page.wait_for_function('window.__settingResolvers.length===2')
    page.evaluate('window.__settingResolvers[1].resolve()')
    page.wait_for_timeout(100)
    assert page.evaluate('window.__tidyConfig.settings.desktop_show_dlc') is True
    assert page.locator('#dlc').is_visible()
    assert page.locator('#news-day').is_visible()
    assert page._tidy_errors == []
    page.close()


@pytest.mark.parametrize('got', [0, 4])
def test_public_achievements_without_images_use_trophy_fallback(browser, got):
    data = achievements(got, 8)
    for item in data:
        item.pop('strImage')
        item['bHidden'] = False
    page = mount(browser, achievements=data)
    page.locator('.continue-tidy-ach').wait_for()
    assert '?' not in page.locator('.continue-tidy-ach').inner_text()
    assert page.locator('.continue-tidy-locked .is-hidden').count() == 0
    icons = page.locator('.continue-tidy-locked .continue-tidy-tile img')
    assert icons.count() == 8 - got
    assert icons.evaluate_all("nodes=>nodes.every(n=>n.src.endsWith('/icons/trophy.svg'))")
    if got:
        assert page.locator('.continue-tidy-latest img').get_attribute('src').endswith('/icons/trophy.svg')
    page.locator('.continue-tidy-locked .continue-tidy-tile').first.dispatch_event('pointerover')
    assert page.locator('.continue-tidy-tip img').get_attribute('src').endswith('/icons/trophy.svg')
    assert page._tidy_errors == []
    page.close()


def test_pills_preserve_keyboard_focus_through_toggle_and_ack(browser):
    page = mount(browser)
    page.locator('.continue-tidy-ach').wait_for()
    for kind in ('news', 'community', 'dlc', 'review'):
        button = page.locator(f'.continue-tidy-pills [data-continue-tidy-pill={kind}], .continue-tidy-actbar [data-continue-tidy-pill={kind}]')
        button.focus()
        for on in (True, False):
            button.press('Space')
            page.wait_for_function("([kind,on])=>window.__tidyConfig.settings['desktop_show_'+kind]===on", arg=[kind, on])
            assert button.get_attribute('aria-expanded') == str(on).lower()
            assert button.evaluate('n=>n===document.activeElement')
    assert page.evaluate('window.__tidyCalls.length') == 8
    assert page._tidy_errors == []
    page.close()


def test_image_download_limit_is_shared_by_overlapping_rpcs(monkeypatch):
    import concurrent.futures
    import threading
    import time
    mod, backend = icon_backend()
    release, four_started = threading.Event(), threading.Event()
    counts, lock = {'active': 0, 'peak': 0}, threading.Lock()
    class Response:
        status = 200
        headers = {'Content-Type': 'image/png'}
        def __init__(self, url): self.url = url
        def __enter__(self): return self
        def __exit__(self, *args):
            with lock: counts['active'] -= 1
        def geturl(self): return self.url
        def read(self, limit): return b'\x89PNG\r\n\x1a\nfixture'
    class Opener:
        def open(self, request, timeout):
            with lock:
                counts['active'] += 1
                counts['peak'] = max(counts['peak'], counts['active'])
                if counts['active'] >= 4: four_started.set()
            release.wait(5)
            return Response(request.full_url)
    monkeypatch.setattr(mod.urllib.request, 'build_opener', lambda handler: Opener())
    urls = ['https://community.fastly.steamstatic.com/steamcommunity/public/images/apps/2124490/' + f'{i:040x}' + '.jpg' for i in range(8)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(backend.call, 'get_desktop_achievement_icons', [2124490, group]) for group in (urls[:4], urls[4:])]
        try:
            assert four_started.wait(3)
            deadline = time.monotonic()+.5
            while counts['peak'] <= 4 and time.monotonic() < deadline: time.sleep(.01)
            peak = counts['peak']
        finally:
            release.set()
        assert all(len(job.result(timeout=5)) == 4 for job in jobs)
    assert peak <= 4


def test_icon_bridge_is_bounded_cached_and_never_proxies_arbitrary_urls(monkeypatch):
    mod, backend = icon_backend()
    url = 'https://community.fastly.steamstatic.com/steamcommunity/public/images/apps/2124490/' + 'a' * 40 + '.jpg'
    opened = []
    class Response:
        status = 200
        headers = {'Content-Type': 'image/png'}
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def geturl(self): return url
        def read(self, limit):
            assert limit == 65537
            return b'\x89PNG\r\n\x1a\nfixture'
    class Opener:
        def open(self, request, timeout):
            opened.append(request.full_url)
            assert timeout == 3
            return Response()
    def opener(handler):
        assert handler.redirect_request(None, None, 302, '', {}, 'https://untrusted.invalid/') is None
        return Opener()
    monkeypatch.setattr(mod.urllib.request, 'build_opener', opener)
    invalid = ['https://untrusted.invalid/icon.png', url.replace('/2124490/', '/999/'),
               url + '?redirect=1', url.replace('https:', 'http:'), url.replace('steamstatic.com', 'steamstatic.com.untrusted.invalid')]
    result = backend.call('get_desktop_achievement_icons', [2124490, [url, url, *invalid]])
    assert list(result) == [url] and result[url].startswith('data:image/png;base64,')
    assert opened == [url]
    assert backend.call('get_desktop_achievement_icons', [2124490, [url]]) == result
    assert opened == [url]
    backend.is_sfw_hidden = lambda appid: True
    assert backend.call('get_desktop_achievement_icons', [2124490, [url]]) == {}
    assert opened == [url]
    for args in ([True, [url]], [2124490, [url] * 17], [2124490, 'bad'], [2124490], [2124490, [None]]):
        with pytest.raises(ValueError):
            backend.call('get_desktop_achievement_icons', args)


@pytest.mark.parametrize('url', [
    # Shape returned by SteamClient.Apps.GetMyAchievementsForApp in desktop Steam (Dec 2026).
    'https://shared.steamstatic.com/community_assets/images/apps/2124490/' + 'c' * 40 + '.jpg',
    'https://shared.fastly.steamstatic.com/community_assets/images/apps/2124490/' + 'c' * 40 + '.jpg',
    'https://community.fastly.steamstatic.com/steamcommunity/public/images/apps/2124490/' + 'c' * 40 + '.jpg',
])
def test_icon_bridge_accepts_live_steam_icon_paths(monkeypatch, url):
    mod, backend = icon_backend()
    class Response:
        status = 200
        headers = {'Content-Type': 'image/jpeg'}
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def geturl(self): return url
        def read(self, limit): return b'\xff\xd8\xfffixture'
    class Opener:
        def open(self, request, timeout): return Response()
    monkeypatch.setattr(mod.urllib.request, 'build_opener', lambda handler: Opener())
    result = backend.call('get_desktop_achievement_icons', [2124490, [url, url.replace('/2124490/', '/999/'),
                                                              url.replace('/images/apps/', '/images/other/')]])
    assert list(result) == [url] and result[url].startswith('data:image/jpeg;base64,')


def test_icon_bridge_rejects_redirects_html_and_oversized_images(monkeypatch):
    mod, backend = icon_backend()
    url = 'https://community.fastly.steamstatic.com/steamcommunity/public/images/apps/2124490/' + 'b' * 40 + '.jpg'
    class Response:
        status = 200
        headers = {'Content-Type': 'image/png'}
        body = b'\x89PNG\r\n\x1a\nfixture'
        final_url = url
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def geturl(self): return self.final_url
        def read(self, limit): return self.body[:limit]
    class Opener:
        def open(self, request, timeout): return Response()
    monkeypatch.setattr(mod.urllib.request, 'build_opener', lambda handler: Opener())
    for headers, body, final in [({'Content-Type': 'text/html'}, b'<html>no image</html>', url),
                                 ({'Content-Type': 'image/png'}, b'\x89PNG\r\n\x1a\n' + b'x' * 65536, url),
                                 ({'Content-Type': 'image/png'}, b'\x89PNG\r\n\x1a\nfixture', 'https://untrusted.invalid/')]:
        backend._tidy_icon_cache.clear()
        Response.headers, Response.body, Response.final_url = headers, body, final
        assert backend.call('get_desktop_achievement_icons', [2124490, [url]]) == {}


def test_fixture_screenshots(browser, tmp_path):
    shots = Path(os.environ.get('CONTINUE_TIDY_SHOTS', str(tmp_path / 'shots')))
    shots.mkdir(parents=True, exist_ok=True)
    page = mount(browser, on=False)
    page.screenshot(path=str(shots / 'tidy_off.png'), full_page=True)
    publish(page, desktop_tidy=True)
    page.locator('.continue-tidy-ach').wait_for()
    page.screenshot(path=str(shots / 'tidy_on.png'), full_page=True)
    page.locator('[data-continue-tidy-pill=news]').click()
    page.screenshot(path=str(shots / 'news_revealed.png'), full_page=True)
    page.close()


def test_owner_layout_toolbar_inline_pills_and_controller_hidden(browser):
    page = mount(browser)
    bar = page.locator('.continue-tidy-actbar')
    bar.wait_for()
    # The toolbar replaces Steam's own heading at the top of the feed.
    assert page.evaluate("document.querySelector('.fixture-act-ActivityFeedContainer').firstElementChild.classList.contains('continue-tidy-actbar')")
    assert not page.locator('.fixture-act-ActivityFeedContainer h2').is_visible()
    assert bar.locator('.continue-tidy-acttitle').inner_text().lower() == 'activity'
    assert bar.locator('[data-continue-tidy-filter]').all_inner_texts() == ['All events', 'Only mine', 'Friends']
    assert bar.locator('[data-continue-tidy-filter=all]').get_attribute('aria-pressed') == 'true'
    assert bar.locator('[data-continue-tidy-pill=news]').inner_text() == 'News: hidden (3)'
    assert page.locator('.continue-tidy-pills [data-continue-tidy-pill=news]').count() == 0
    # Pills share the row with Steam's page links instead of wrapping below them.
    links = page.locator('.fixture-links-Links').bounding_box()
    pills = page.locator('.continue-tidy-pills').bounding_box()
    assert pills['y'] < links['y'] + links['height'] and links['y'] < pills['y'] + pills['height']
    assert pills['x'] > links['x'] + links['width'] - 1
    assert page.locator('.continue-tidy-pills .continue-tidy-pill').all_inner_texts() == ['Community ▾', 'Review ▾', 'DLC (2) ▾']
    # The controller card is dropped; other sections stay.
    assert not page.locator('#ctrl').is_visible()
    assert page.locator('#media').is_visible() and page.locator('#cards').is_visible()
    left = page.locator('#left').bounding_box()
    right = page.locator('#right').bounding_box()
    assert right['width'] > left['width'] * 0.6 and right['x'] > left['x']
    # Community content collapses behind a bar at the bottom of the feed.
    comm = page.locator('.continue-tidy-comm')
    assert comm.inner_text().replace('\n', ' ') == 'Community content hidden Show ▾'
    assert not page.locator('#community').is_visible()
    comm.click()
    page.wait_for_function("window.__tidyCalls.some(c => c[0] === 'desktop_show_community' && c[1] === true)")
    assert page.locator('#community').is_visible()
    assert comm.get_attribute('aria-expanded') == 'true'
    assert comm.inner_text().replace('\n', ' ') == 'Community content shown Hide ▴'
    publish(page, desktop_tidy=False)
    assert native_dom(page) == page._native
    assert page._tidy_errors == []
    page.close()


def test_activity_filter_mine_friends_and_empty_note(browser):
    page = mount(browser)
    bar = page.locator('.continue-tidy-actbar')
    bar.locator('[data-continue-tidy-filter=mine]').click()
    page.wait_for_function("window.__tidyCalls.some(c => c[0] === 'desktop_activity' && c[1] === 'mine')")
    assert page.locator('#my-event').is_visible()
    assert not page.locator('#player-event').is_visible()
    assert bar.locator('[data-continue-tidy-filter=mine]').get_attribute('aria-pressed') == 'true'
    bar.locator('[data-continue-tidy-filter=friends]').click()
    page.wait_for_function("window.__tidyConfig.settings.desktop_activity === 'friends'")
    assert page.locator('#player-event').is_visible()
    assert not page.locator('#my-event').is_visible()
    # The choice survives a re-injection without another click.
    page.evaluate('window.__tidyReinstall()')
    page.wait_for_function("document.querySelector('[data-continue-tidy-filter=friends]')?.getAttribute('aria-pressed') === 'true'")
    assert not page.locator('#my-event').is_visible()
    # Nothing left to show: the feed says why and offers the way back.
    page.evaluate("window.friendStore.self.display_name = 'Nobody'")
    page.locator('.continue-tidy-actbar [data-continue-tidy-filter=mine]').click()
    note = page.locator('.continue-tidy-empty')
    note.wait_for()
    assert note.inner_text().startswith('None of your activity in the loaded feed yet.')
    assert not page.locator('#mixed-day').is_visible()
    note.locator('[data-continue-tidy-filter=all]').click()
    page.wait_for_function("window.__tidyConfig.settings.desktop_activity === 'all'")
    assert page.locator('#player-event').is_visible() and page.locator('#my-event').is_visible()
    assert page.locator('.continue-tidy-empty').count() == 0
    publish(page, desktop_tidy=False)
    assert native_dom(page) == page._native
    page.close()


def test_only_news_shows_empty_note_and_toolbar_without_persona(browser):
    page = mount(browser, on=False, selfName=None)
    page.evaluate("for (const id of ['player-event','my-event']) document.getElementById(id).remove()")
    page._native = native_dom(page)
    publish(page, desktop_tidy=True)
    page.locator('.continue-tidy-actbar').wait_for()
    assert page.locator('[data-continue-tidy-filter]').count() == 0
    note = page.locator('.continue-tidy-empty')
    note.wait_for()
    assert note.inner_text().startswith('Developer news hidden: 3. No player activity yet.')
    note.locator('[data-continue-tidy-pill=news]').click()
    page.wait_for_function("window.__tidyConfig.settings.desktop_show_news === true")
    assert page.locator('#news-one').is_visible()
    assert page.locator('.continue-tidy-empty').count() == 0
    assert page.locator('.continue-tidy-actbar [data-continue-tidy-pill=news]').inner_text() == 'News: shown (3)'
    publish(page, desktop_tidy=False)
    assert native_dom(page) == page._native
    page.close()


def test_trading_cards_keep_their_height(browser):
    # Live Steam cards have no in-flow content; a card sized by its content collapsed to nothing.
    page = mount(browser, on=False)
    page.evaluate("document.querySelectorAll('.fixture-cards-Card').forEach(c => {c.textContent=''; c.style.height='120px'})")
    page._native = native_dom(page)
    publish(page, desktop_tidy=True)
    page.locator('.continue-tidy-ach').wait_for()
    page.wait_for_function("document.querySelector('[data-continue-tidy-section=cards]')")
    wrapper = page.locator('.fixture-cards-CardWrapper').first.bounding_box()
    card = page.locator('.fixture-cards-Card').first.bounding_box()
    assert wrapper['height'] > 40 and card['height'] >= wrapper['height'] - 3  # fixture wrapper has a 1px border
    tops = page.locator('.fixture-cards-CardWrapper').evaluate_all('ns => new Set(ns.map(n => Math.round(n.getBoundingClientRect().top))).size')
    assert tops == 1
    publish(page, desktop_tidy=False)
    assert native_dom(page) == page._native
    page.close()


def test_title_identified_cards_follow_pills_and_empty_notes_hide(browser):
    page = mount(browser, on=False)
    page.evaluate(r"""() => {
      window.LocalizationManager = {LocalizeString: t => ({'#AppDetails_SectionTitle_GameNotes': 'Notes',
        '#AppDetails_Review_YourReview': 'Your review', '#AppDetails_SectionTitle_AdditionalContent': 'Additional content'})[t] || t};
      const sec = (id, title, body) => `<div id="${id}" class="fixture-ov-SeekTarget"><div class="fixture-sec-AppDetailsSection section">` +
        `<h2 class="fixture-head-SectionHeader"><div class="fixture-head-LabelText">${title}</div></h2>` +
        `<div class="fixture-sec-AppDetailsSectionContainer fixture-sec-RightColumnSection"><div class="fixture-sec-Body">${body}</div></div></div></div>`;
      document.querySelector('#unknown').insertAdjacentHTML('beforebegin',
        sec('notes-empty', 'Notes', '<div>New note</div>') + sec('notes-full', 'Notes', '<div>My note</div><div>New note</div>') +
        sec('your-review', 'YOUR REVIEW', '<div>You played 2 h</div>') + sec('extra', 'Additional content', '<div>Soundtrack</div>'));
    }""")
    page._native = native_dom(page)
    publish(page, desktop_tidy=True)
    page.locator('.continue-tidy-ach').wait_for()
    page.wait_for_function("document.querySelector('#extra [data-continue-tidy-hidden], #extra[data-continue-tidy-hidden]') || document.querySelector('[data-continue-tidy-hidden=\"1\"]#extra')")
    assert not page.locator('#notes-empty').is_visible()
    assert page.locator('#notes-full').is_visible()
    assert not page.locator('#your-review').is_visible()
    assert not page.locator('#extra').is_visible()
    assert page.locator('#unknown').is_visible()
    dlc = page.locator('.continue-tidy-pills [data-continue-tidy-pill=dlc]')
    assert dlc.inner_text() == 'DLC (3) ▾'
    dlc.click()
    page.wait_for_function("window.__tidyConfig.settings.desktop_show_dlc === true")
    assert page.locator('#extra').is_visible()
    page.locator('.continue-tidy-pills [data-continue-tidy-pill=review]').click()
    page.wait_for_function("window.__tidyConfig.settings.desktop_show_review === true")
    assert page.locator('#your-review').is_visible()
    publish(page, desktop_tidy=False)
    assert native_dom(page) == page._native
    page.close()


def vite_names():
    """The groups steam_vite.py can recover, so a renamed key breaks these tests and not somebody's library."""
    groups = {}
    for group, _, _, _, _, keys in steam_vite._DESKTOP:
        groups.setdefault(group, []).extend(keys.split())
    groups.pop('play')
    return groups


def test_vite_client_gets_the_same_layout(browser):
    page = mount(browser, vite=vite_names())
    page.locator('.continue-tidy-ach').wait_for()
    page.wait_for_function("document.querySelector('.continue-tidy-actbar')")
    kinds = page.evaluate("""() => Object.fromEntries([...document.querySelectorAll('#right>[data-continue-tidy-section]')]
      .map(n => [n.id, n.getAttribute('data-continue-tidy-section')]))""")
    assert kinds == {'media': 'media', 'native-ach': 'ach', 'cards': 'cards', 'dlc': 'dlc', 'review': 'review', 'ctrl': 'ctrl'}
    for hidden in ('#dlc', '#review', '#ctrl', '#news-one', '#news-two', '#news-day', '#news-three', '#community-wrap'):
        assert not page.locator(hidden).is_visible(), hidden
    for shown in ('#media', '#cards', '#player-event', '#my-event', '#unknown'):
        assert page.locator(shown).is_visible(), shown
    page.locator('[data-continue-tidy-filter=mine]').click()
    page.wait_for_function("getComputedStyle(document.querySelector('#player-event')).display==='none'")
    assert page.locator('#my-event').is_visible()
    publish(page, desktop_tidy=False)
    page.wait_for_function("!document.querySelector('[data-continue-tidy]')")
    assert page.locator('#news-one').is_visible() and page.locator('#dlc').is_visible()
    assert page._tidy_errors == []
    page.close()


@pytest.mark.parametrize('lost', ['ov', 'sec', 'links'])
def test_unrecognized_vite_build_keeps_steam_native(browser, lost):
    names = vite_names()
    names.pop(lost)
    page = mount(browser, vite=names)
    page.wait_for_timeout(150)
    assert page.locator('[data-continue-tidy]').count() == 0 and page.locator('#dlc').is_visible()
    assert page.evaluate('window.__continueDesktopTidy.available') is False
    assert page._tidy_errors == []
    page.close()


# Steam lists a running game's overlay before its own library window, and both call themselves desktop windows.
OVERLAY_FIRST = """() => {
  const store=window.SteamUIStore.WindowStore, main=store.SteamUIWindows[0], frame=document.createElement('iframe');
  document.body.append(frame);
  main.IsMainDesktopWindow=()=>true;
  const overlay={BrowserWindow:frame.contentWindow,IsDesktopUIWindow:()=>true,IsGamepadUIWindow:()=>false,IsMainDesktopWindow:()=>false};
  store.SteamUIWindows=[overlay,main];
}"""


def test_layout_stays_in_the_library_while_a_game_overlay_exists(browser):
    page = mount(browser)
    page.locator('.continue-tidy-ach').wait_for()
    page.evaluate(OVERLAY_FIRST)
    page.wait_for_timeout(1700)  # two ticks
    assert page.locator('.continue-tidy-ach').count() == 1
    assert page.evaluate("document.querySelector('iframe').contentDocument.querySelectorAll('[class*=continue-tidy]').length") == 0
    page.close()
