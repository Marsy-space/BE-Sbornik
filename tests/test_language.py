import pytest
from fastapi import HTTPException, Response
from starlette.requests import Request

from app.api.language import get_current_language, reset_language, set_current_language
from app.core.language import LanguageCookieManager
from app.schemas.language import LanguageUpdate


def make_request(cookies=None, headers=None) -> Request:
    raw_headers = []
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items())
        raw_headers.append((b"cookie", cookie_str.encode()))
    if headers:
        for k, v in headers.items():
            raw_headers.append((k.lower().encode(), v.encode()))
    scope = {"type": "http", "method": "GET", "path": "/language", "headers": raw_headers}
    return Request(scope)


def test_default_language_is_ru():
    manager = LanguageCookieManager()
    req = make_request()
    assert manager.get_language(req) == "ru"


def test_cookie_has_priority_over_accept_language():
    manager = LanguageCookieManager()
    req = make_request(
        cookies={"lang": "be"},
        headers={"Accept-Language": "en-US,en;q=0.9"},
    )
    assert manager.get_language(req) == "be"


def test_accept_language_fallback():
    manager = LanguageCookieManager()
    req = make_request(headers={"Accept-Language": "fr-FR,be-BY;q=0.8,ru;q=0.5"})
    assert manager.get_language(req) == "be"


def test_set_and_clear_language_cookie():
    manager = LanguageCookieManager()
    res = Response()
    saved = manager.set_language_cookie(res, "en")
    assert saved == "en"
    set_cookie_header = res.headers.get("set-cookie", "")
    assert "lang=en" in set_cookie_header

    clear_res = Response()
    manager.clear_language_cookie(clear_res)
    assert "lang=" in clear_res.headers.get("set-cookie", "")


def test_invalid_language_raises_400():
    manager = LanguageCookieManager()
    res = Response()
    with pytest.raises(HTTPException) as exc:
        manager.set_language_cookie(res, "de")
    assert exc.value.status_code == 400


def test_language_endpoints():
    res = Response()
    out = set_current_language(LanguageUpdate(lang="be"), res)
    assert out.lang == "be"
    assert "lang=be" in res.headers.get("set-cookie", "")

    req = make_request(cookies={"lang": "be"})
    current = get_current_language(req)
    assert current.lang == "be"

    reset_res = Response()
    reset_out = reset_language(reset_res)
    assert reset_out.lang == "ru"