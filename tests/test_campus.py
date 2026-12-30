"""Test the campus adapters without publishing or downloading admission notices."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest

from crawler import campus
from crawler.cognition import Semantic, decide, describe
from crawler.nexus import classify

NOW = datetime(2026, 12, 30, 17, tzinfo=UTC)


def capture(url, when=NOW):
    return dict(
        url=url,
        rows=[campus.fields(campus.NOTICES[url])],
        observed=when.isoformat(),
        sha256="b" * 64,
    )


def scoped(url):
    key = campus.DMU if url == campus.DMU_URL else campus.DUT
    row = campus.record(key, capture(url))
    semantic = describe(row)
    flags = set(semantic["flags"])
    semantic["required"] = campus.conditions(row, flags, set())
    semantic["flags"] = sorted(flags)
    Semantic.model_validate(semantic)
    return row, semantic


@pytest.mark.parametrize("key", campus.URLS)
def test_article_binding_and_limit_to_nonpersonal_projection(key, monkeypatch):
    for url in campus.URLS[key]:
        edition = campus.NOTICES[url]
        text = "招生 申请费用 ３００ 元"
        digest = sha256(campus.compact(text).encode()).hexdigest()
        edition = replace(edition, digest=digest)
        monkeypatch.setitem(campus.NOTICES, url, edition)
        stamp = "发布时间：" if key == campus.DMU else "时间："
        html = (
            f"<title>{edition.heading}-{campus.ISSUER[key]}</title>"
            f"<h1>{edition.heading}</h1>{stamp}{edition.issued}"
            f'<div class="v_news_content">{text}</div>'
            "<aside>Contact an individual, 172 views</aside>"
        )
        expected = [campus.fields(edition)]
        assert campus.page(key, html) == expected
        assert campus.page(key, html.replace("３００ ", "300")) == expected
        assert campus.page(key, html.replace("172", "173")) == expected
        assert set(expected[0]) == {"id", "posted", "article_sha256"}
        for change in (
            html.replace("３００", "５００"),
            html.replace(edition.issued, "2025-01-01"),
            html.replace(edition.heading, "上届通知", 1),
            html + '<div class="v_news_content">报名已结束</div>',
            html.replace("招生", "停止招生"),
        ):
            with pytest.raises(ValueError):
                campus.page(key, change)


def test_evidence_cannot_move_between_notices():
    pages = [
        capture(url, NOW + timedelta(seconds=i * 2))
        for i, url in enumerate(campus.URLS[campus.DUT])
    ]
    rows = campus.records(campus.DUT, pages)
    assert [r.observed for r in rows] == [p["observed"] for p in pages]
    assert [r.evidence["detail"]["url"] for r in rows] == [p["url"] for p in pages]
    for bad in (pages[:-1], pages[::-1], pages + pages[:1]):
        with pytest.raises(ValueError):
            campus.records(campus.DUT, bad)
    with pytest.raises(ValueError):
        campus.record(campus.DMU, pages[0])
    with pytest.raises(ValueError):
        campus.record(campus.DUT, pages[1] | {"rows": pages[0]["rows"]})


@pytest.mark.parametrize("url", campus.NOTICES)
def test_campus_or_ambiguous_window_is_never_a_direct_application(url):
    row, semantic = scoped(url)
    assert classify(row, NOW) == "radar"
    assert not semantic["funding"]
    assert "individual" not in semantic["flags"]
    assert "apply_url" not in {f["field"] for f in semantic["facts"]}
    profile = dict(
        degree="bachelor",
        enrollment="enrolled",
        ielts=7,
        institution_type="university",
        approval="yes",
        nomination="yes",
        study_country="CN",
    )
    assert decide(row, semantic, profile, NOW)["overall"] in {"partial", "conflict", "unknown"}
    later = NOW + timedelta(hours=36)
    assert decide(row, semantic, profile, later)["overall"] in {"unknown", "conflict"}
    after_deadlines = datetime(2027, 5, 8, tzinfo=UTC)
    latest = campus.record(row.source, capture(url, after_deadlines))
    assert classify(latest, after_deadlines) == "archive"


def test_do_not_charge_the_package_and_discount_twice_or_mistake_fees_for_funding():
    worcester, summary = scoped(campus.WORCESTER)
    assert len(summary["costs"]) == 1
    assert "4,430" in summary["costs"][0] and "3,930" in summary["costs"][0]
    assert decide(worcester, summary, {"enrollment": "graduate"}, NOW)["overall"] == "ineligible"
    dmu, summary = scoped(campus.DMU_URL)
    assert len(summary["costs"]) == 4
    assert {m["kind"]: m["min"] for m in dmu.evidence["detail"]["money"]} == {
        "registration_fee": 200,
        "tuition": 115000,
        "accommodation": 2400,
        "fee": 5000,
    }
    assert {"required", "conditional", "later"} == {
        m["status"] for m in dmu.evidence["detail"]["materials"]
    }
    # Low scores in two tests do not exclude ITP or Duolingo. A maritime
    # qualification can substitute for a conventional bachelor's degree.
    other = dict(degree="associate", ielts=5, toefl=60)
    assert decide(dmu, summary, other, NOW)["overall"] == "unknown"


def test_dut_separates_admission_and_early_application_and_preserves_conflict():
    exchange, summary = scoped(campus.EXCHANGE)
    assert exchange.conflicts == ["nomination_deadline"]
    assert "2026-01-18" in exchange.evidence["detail"]["facts"]["timeline_conflict"]
    assert decide(exchange, summary, {"nomination": "yes"}, NOW)["overall"] == "conflict"
    early, summary = scoped(campus.AACHEN)
    assert early.deadline == "2026-12-31"
    assert classify(early, NOW + timedelta(days=3)) == "archive"
    assert decide(early, summary, {"degree": "master"}, NOW)["overall"] == "ineligible"
    for score in (67, 73):
        candidate = dict(degree="bachelor", enrollment="enrolled", ielts=5, toefl=score)
        result = decide(early, summary, candidate, NOW)
        assert result["overall"] == "partial"
        assert next(t["state"] for t in result["trace"] if t["field"] == "toefl") == (
            "TRUE" if score >= 72 else "FALSE"
        )
    assert [(m["currency"], m["min"]) for m in early.evidence["detail"]["money"]] == [
        ("EUR", 9500),
        ("EUR", 24000),
        ("CNY", 38000),
    ]
