"""Extraction only reports what the text says, with the quote that proves it."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from crawler.extraction.fields import (
    classify_categories,
    extract_copyright,
    extract_eligibility,
    extract_fee,
    extract_organizations,
    extract_prize,
    extract_summary,
    money,
)
from crawler.extraction.textnorm import has_cjk

NOW = datetime(2026, 12, 13, 8, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("text", "status", "amount", "currency"),
    [
        ("报名费：200元/人", "paid", 200.0, "CNY"),
        ("Registration fee of $50 applies after Oct 1.", "paid", 50.0, "USD"),
        ("参赛费为 0 元。", "free", None, None),
        ("本次大赛不收取任何报名费用。", "free", None, None),
        ("There is no registration fee.", "free", None, None),
        ("Entry is free to enter.", "free", None, None),
        ("交通费、住宿费自理，押金 500 元", "unknown", None, None),
        ("费用详见参赛手册附件。", "unknown", None, None),
    ],
)
def test_fee_status(text: str, status: str, amount: float | None, currency: str | None) -> None:
    hit = extract_fee(text)
    assert hit.value.status == status
    assert hit.value.amount == amount
    assert hit.value.currency == currency


def test_a_deposit_is_not_an_entry_fee() -> None:
    hit = extract_fee("保证金 5000 元，赛后可退还。")
    assert hit.value.status == "unknown"
    assert any(code == "fee_not_stated" for code, _ in hit.warnings)


def test_undecided_fee_stays_unknown_and_flagged() -> None:
    hit = extract_fee("报名费待定，另行通知。")
    assert hit.value.status == "unknown"
    assert hit.state == "needs_review"
    assert any(code == "fee_undecided" for code, _ in hit.warnings)


def test_silence_is_not_free() -> None:
    hit = extract_fee("欢迎各校同学踊跃参加。")
    assert hit.value.status == "unknown"
    assert hit.state == "absent"


@pytest.mark.parametrize(
    ("expr", "amount", "code"),
    [
        ("$10,000", 10_000.0, "USD"),
        ("50元", 50.0, "CNY"),
        ("50万元", 500_000.0, "CNY"),
        ("1,200 USD", 1_200.0, "USD"),
        ("¥3000", 3_000.0, "CNY"),
        ("3万", 30_000.0, "CNY"),
    ],
)
def test_money(expr: str, amount: float, code: str) -> None:
    assert money(expr) == (amount, code)


def test_a_bare_number_is_not_money() -> None:
    assert money("2026") is None


def test_prize_amount_carries_its_basis() -> None:
    award = extract_prize("Grand prize $10,000 for the winner")
    assert award.value.amount == 10_000.0
    assert award.value.amount_basis == "single_award"

    pool = extract_prize("总奖金池 50万元")
    assert pool.value.amount == 500_000.0
    assert pool.value.amount_basis == "total_pool"
    assert any(code == "prize_is_pool" for code, _ in pool.warnings)


def test_a_vague_prize_records_no_figure() -> None:
    hit = extract_prize("丰厚奖金等你来,获奖选手将获得万元奖励。")
    assert hit.value.amount is None
    assert hit.value.amount_basis == "unknown"


def test_listing_attribute_wins_over_prose() -> None:
    hit = extract_prize("奖金情况详见官网", total_hint=15_000, currency_hint="USD")
    assert hit.value.amount == 15_000.0
    assert hit.value.amount_basis == "total_pool"
    assert hit.value.currency == "USD"


def test_a_zero_purse_is_not_a_prize() -> None:
    hit = extract_prize("whatever", total_hint=0)
    assert hit.value.amount is None
    assert hit.value.amount_basis == "unknown"


def test_organizations_follow_labels_not_titles() -> None:
    text = (
        "关于举办2026年全国大学生设计大赛的通知\n"
        "主办单位:中国作家协会、《人民文学》杂志社\n"
        "承办单位:某学院\n"
        "报名费:200元"
    )
    primary, others, hit = extract_organizations(text)
    assert [o.name for o in primary] == ["中国作家协会", "人民文学杂志社"]
    assert [o.name for o in others] == ["某学院"]
    assert all(o.role == "organizer" for o in primary)
    assert all(o.role == "co_organizer" for o in others)
    assert "主办单位" in hit.excerpt


def test_english_labels_map_to_roles() -> None:
    primary, others, _ = extract_organizations(
        "Organized by MLH. Hosted by ByteDance. Sponsored by Acme."
    )
    assert [o.name for o in primary] == ["MLH"]
    assert {o.name for o in others} >= {"ByteDance", "Acme"}


def test_organizer_is_not_guessed_from_the_title() -> None:
    primary, _, hit = extract_organizations("北京邮电大学承办通知:各二级学院、各部门：")
    assert primary == []
    assert any(code == "organizer_not_stated" for code, _ in hit.warnings)


def test_eligibility_reads_worldwide_before_listing_regions() -> None:
    hit = extract_eligibility("面向全球高校在校学生，个人可报名，也可组队参赛，每队2-5人。")
    elig = hit.value
    assert (elig.student_only, elig.individual_allowed, elig.team_allowed) == ("yes", "yes", "yes")
    assert elig.regions == ["worldwide"]


def test_team_only_contests_close_the_individual_slot() -> None:
    hit = extract_eligibility("仅限北京市中小学生报名，须以团队形式参赛。")
    elig = hit.value
    assert elig.individual_allowed == "no"
    assert elig.team_allowed == "yes"
    assert elig.regions == ["北京市"]


def test_unstated_eligibility_stays_unknown() -> None:
    hit = extract_eligibility("大赛设一二三等奖。")
    elig = hit.value
    assert elig.student_only == "unknown"
    assert elig.individual_allowed == "unknown"
    assert elig.regions == []


def test_copyright_keeps_the_source_wording() -> None:
    hit = extract_copyright("参赛作品版权归作者所有。主办方拥有展览权。所有权利保留。")
    assert hit.value is not None
    assert "版权" in hit.value
    assert len(hit.value) <= 280


def test_absent_copyright_is_not_assumed() -> None:
    hit = extract_copyright("大赛将于三月举行。")
    assert hit.value is None
    assert hit.state == "absent"
    assert any(code == "copyright_not_stated" for code, _ in hit.warnings)


@pytest.mark.parametrize(
    ("title", "body", "expected"),
    [
        ("2026全国大学生数学建模竞赛", "竞赛时间 报名费200元", "academic_competition"),
        (
            "MLH AI Hackathon Spring 2026",
            "machine learning hackers compete for prizes",
            "hackathon",
        ),
        ("春天的诗歌征文大赛", "征稿启事 面向文学作品爱好者 诗歌散文", "literature"),
        ("某某展览开幕", "无关内容", None),
    ],
)
def test_categories(title: str, body: str, expected: str | None) -> None:
    hit = classify_categories(title, body)
    if expected is None:
        assert hit.value == ["other"]
        assert any(code == "category_auto_other" for code, _ in hit.warnings)
    else:
        assert expected in hit.value
    assert all(isinstance(c, str) and c for c in hit.value)


def test_evidence_tags_land_inside_the_schema_vocabulary() -> None:
    hit = extract_fee("报名费 200 元")
    evidence = hit.evidence("https://www.cie.org.cn/list_43/6001.html", NOW)
    assert evidence.method == "regex"
    assert evidence.state == "observed"
    assert evidence.source_url.startswith("https://")
    assert len(evidence.excerpt or "") <= 280


def test_summary_prefers_an_explicit_description() -> None:
    hit = extract_summary("正文内容", meta="A hackathon hosted by the university in spring 2026.")
    assert hit.value.startswith("A hackathon")
    assert hit.method == "feed_field"


def test_summary_falls_back_to_the_body() -> None:
    hit = extract_summary("第一段太短。\n\n第二段足够长,可以当作摘要是可以的,内容也还完整。")
    assert "第二段" in hit.value


def test_cjk_script_blocks_are_disjoint() -> None:
    assert all(has_cjk(char) for char in ("\u3041", "\u3400", "\u4e00", "\uf900", "\ufaff"))
    assert all(not has_cjk(char) for char in ("A", "\uac00", "\ue000", "\uf8ff"))
