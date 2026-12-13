"""URL handling: nothing unsafe becomes a link, nothing odd survives normalization."""

from __future__ import annotations

import pytest

from crawler.security.urls import (
    UnsafeURL,
    is_clickable,
    normalize_url,
    parse_url,
    resolve_href,
    unsafe_reason,
    validate_public_url,
)


@pytest.mark.parametrize(
    "bad",
    [
        "http://example.org/x",
        "ftp://example.org/x",
        "file:///etc/passwd",
        "data:text/html,<script>alert(1)</script>",
        "gopher://example.org:70/",
        "https://example.org:8443/x",
        "https://user:pass@example.org/",
        "https://127.0.0.1/",
        "https://10.0.0.5/",
        "https://169.254.169.254/latest/meta-data/",
        "https://[::1]/",
        "https://[::ffff:127.0.0.1]/",
        "https://localhost/",
        "https://intranet.local/x",
        "https://EXAMPLE.org/\x00x",
        "not a url at all",
        "",
    ],
)
def test_unsafe_urls_are_rejected(bad: str) -> None:
    with pytest.raises((UnsafeURL, ValueError)):
        parse_url(bad)


def test_fragments_never_reach_the_stored_url() -> None:
    # A fragment is inert text, but it is still dropped so nothing downstream can
    # be surprised by what it contains.
    assert (
        validate_public_url("https://example.org/x#javascript:alert(1)") == "https://example.org/x"
    )


def test_https_origin_parses_cleanly() -> None:
    parts = parse_url("https://www.mlh.com/seasons/2026/events.md?x=1#a")
    assert parts.scheme == "https"
    assert parts.host == "www.mlh.com"
    assert parts.port == 443
    assert parts.path == "/seasons/2026/events.md"
    assert parts.query == "x=1"
    assert parts.fragment == "a"


def test_overlong_url_is_refused() -> None:
    with pytest.raises(UnsafeURL):
        parse_url("https://example.org/" + "a" * 3000)


def test_validate_returns_the_normalized_form() -> None:
    assert validate_public_url("https://Example.ORG/Path") == "https://example.org/Path"


def test_tracking_parameters_are_dropped() -> None:
    out = normalize_url("https://a.example.org/x?utm_source=news&utm_medium=email&id=9")
    assert "utm_" not in out
    assert "id=9" in out


def test_root_path_and_fragment_normalization() -> None:
    assert normalize_url("https://a.example.org/#frag") == "https://a.example.org/"
    assert normalize_url("https://a.example.org") == "https://a.example.org/"


def test_relative_links_resolve_against_the_origin() -> None:
    base = "https://www.chinawriter.com.cn/news/2026/notice.html"
    assert (
        resolve_href(base, "../upload/a.pdf") == "https://www.chinawriter.com.cn/news/upload/a.pdf"
    )
    assert resolve_href(base, "/list_43/1.html") == "https://www.chinawriter.com.cn/list_43/1.html"
    assert resolve_href(base, "./b.html") == "https://www.chinawriter.com.cn/news/2026/b.html"
    assert resolve_href(base, "deep/../../c.html") == "https://www.chinawriter.com.cn/news/c.html"


def test_dot_segments_cannot_escape_the_site() -> None:
    base = "https://www.chinawriter.com.cn/news/a.html"
    assert (
        resolve_href(base, "../../../../etc/passwd") == "https://www.chinawriter.com.cn/etc/passwd"
    )


def test_relative_links_never_escape_to_another_host() -> None:
    base = "https://www.chinawriter.com.cn/news/a.html"
    assert resolve_href(base, "https://evil.example.net/x") is None


def test_javascript_and_data_targets_are_inert_text() -> None:
    base = "https://www.chinawriter.com.cn/news/a.html"
    assert resolve_href(base, "javascript:alert(1)") is None
    assert resolve_href(base, "data:text/html,x") is None
    assert is_clickable("javascript:alert(1)") is False
    assert is_clickable("http://plain.example.org/x") is False
    assert is_clickable("https://plain.example.org/x") is True


def test_unsafe_reason_explains_the_block() -> None:
    assert unsafe_reason("http://example.org/") is not None
    assert unsafe_reason("https://example.org/") is None


def test_protocol_relative_link_inherits_https() -> None:
    href = resolve_href("https://a.example.org/x/y.html", "//cdn.a.example.org/i.png")
    assert href == "https://cdn.a.example.org/i.png"
