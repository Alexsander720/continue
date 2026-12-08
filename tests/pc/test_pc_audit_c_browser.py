"""Actual bundle failure/retry in an offline Chromium fixture, never Steam."""
from test_desktop_page import browser, bundle, mount


def test_late_desktop_exception_leaves_no_version_then_real_bundle_retries(browser):
    page = mount(browser)
    try:
        page.wait_for_selector('.continue-desktop-overlay')
        source, version = bundle()
        anchor = 'window.__continueDesktopTidy=installDesktopTidy();'
        assert source.count(anchor) == 1
        failed = source.replace(anchor, "throw new Error('fixture late desktop failure');\n" + anchor)
        error = page.evaluate("source => {try{eval(source);return null}catch(e){return e.message}}", failed)
        assert error == 'fixture late desktop failure'
        assert page.evaluate('window.__ghPC.ver') is None
        page.add_script_tag(content=source)
        assert page.evaluate('window.__ghPC.ver') == version
        page.wait_for_selector('.continue-desktop-overlay')
        assert page._desktop_errors == []
    finally:
        page.close()
