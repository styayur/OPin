from datetime import date

import pytest

from crawler.extraction.fields import classify_categories, extract_organizations
from crawler.pipeline import verify
from crawler.publish import build_ics, public_dict
from crawler.record import derive_status
from tests.unit.test_publish import GENERATED, TODAY, _article


def notice(text, title="诗歌征稿"):
    return _article(f"<div class='article'>{text}</div>", title)


def test_awards_and_expenses_are_not_participation():
    o = notice(
        "截稿时间：2026年12月15日。主办方解决所有参会费用。征稿截止后，评审。颁奖时间：2027年上半年。"
    )
    assert o.status == "open" and o.submission_deadline == date(2026, 12, 15)
    assert not o.organizers
    assert not extract_organizations("主办方解释为准。主办方享有版权。")[0]
    assert not notice("开票申请截止日期为2026年12月25日").registration_deadline
    assert (
        "ai_competition" not in classify_categories("全国优质科普作品征集", "人工智能 大模型").value
    )


@pytest.mark.parametrize("title", ["获奖名单", "评审结果", "颁奖典礼", "活动回顾"])
def test_grade_cannot_override_semantics(title):
    assert not verify(
        notice("报名截止：2027年3月1日", title), spec_grade="A", today=TODAY, detail_fetched=True
    )[2]


@pytest.mark.parametrize("coarse", ["2027年", "2027年1月"])
def test_coarse(coarse):
    o = notice("投稿截止：" + coarse)
    assert o.status == "unknown" and public_dict(o)["submission_deadline"] is None
    assert "VEVENT" not in build_ics([o], generated_at=GENERATED)


def test_future_event_is_not_open():
    assert (
        derive_status(
            TODAY,
            published=None,
            event_end=date(2027, 2, 3),
            registration_deadline=None,
            submission_deadline=None,
        )
        == "unknown"
    )


def test_conflict_and_extension():
    o = notice("报名截止：2027年1月3日。报名截止：2027年2月3日。")
    assert "conflicting_deadlines" in verify(o, spec_grade="A", today=TODAY, detail_fetched=True)[3]
    extended = notice("报名截止：2027年1月3日。报名截止延期至2027年2月3日。")
    assert extended.registration_deadline == date(2027, 2, 3)


def test_short_cross_year_and_extension():
    assert notice("征稿时间：2026年12月1日至次年1月20日。").submission_deadline == date(2027, 1, 20)
    o = notice("报名时间：2026年12月15日至1月20日")
    assert o.registration_opens_at == date(2026, 12, 15)
    assert o.registration_deadline == date(2027, 1, 20)
    assert notice("投稿截止：2026年12月31日，延期至2027年1月20日").submission_deadline == date(
        2027, 1, 20
    )


def test_ics_update_and_cancellation():
    o = notice("活动已取消，报名截止：2027年1月3日")
    assert o.status == "cancelled"
    original = build_ics([o], generated_at=GENERATED)
    assert "STATUS:CANCELLED" in original
    changed = notice("报名截止：2027年1月5日。投稿截止：2027年2月8日")
    text = build_ics([changed], generated_at=GENERATED)
    assert next(line for line in original.splitlines() if line.startswith("UID:")) in text
    assert "20270105" in text
    assert all(len(line.encode()) <= 75 for line in text.splitlines())


def test_timed_cutoff():
    from crawler.adapters.base import Entry, Parsed
    from crawler.record import build_record
    from tests.unit.test_pipeline import NOW, spec

    entry = Entry("https://demo.example.org/list/9.html", "报名活动")
    parsed = Parsed(url=entry.url, body="报名截止：2026年12月13日09:00")
    o = build_record(spec(timezone="Asia/Shanghai"), entry, parsed, fetched_at=NOW)
    assert o.status == "closed"
    assert "DTSTART:20261213T010000Z" in build_ics([o], generated_at=GENERATED)


def test_multiline_eligibility():
    o = notice("征集对象\n成人组\n年满18周岁。\n校园组\n在校学生。\n二、报名")
    assert "18" in o.eligibility.note and o.eligibility.student_only == "no"
    names, _, _ = extract_organizations("主 办：中国校园文学杂志社\n温州大学人文学院\n二、征稿对象")
    assert [i.name for i in names] == ["中国校园文学杂志社", "温州大学人文学院"]


def test_empty_rebuild_retains_site(tmp_path):
    from crawler.site import build
    from crawler.storage.db import Database

    db = Database(tmp_path / "test.db")
    page = tmp_path / "index.html"
    page.write_text("previous")
    with pytest.raises(ValueError, match="empty"):
        build(db, tmp_path)
    assert page.read_text() == "previous"
    db.close()


def test_alternate_cannot_promote_quarantine(tmp_path):
    from crawler.pipeline import SourceOutcome, _write
    from crawler.storage.db import Database

    db = Database(tmp_path / "test.db")
    bad = notice("投稿截止：2027年2月1日")
    db.upsert_opportunity(bad, publishable=False, source_id="demo")
    db.quarantine(bad.id, "conflict")
    good = bad.model_copy(update={"id": "demo-second"})
    _write(db, good, "demo", True, [], SourceOutcome("demo"))
    assert not db.is_publishable(bad.id)
    db.close()


def test_source_zone_and_next_year():
    from crawler.adapters.base import Entry, Parsed
    from crawler.record import build_record
    from tests.unit.test_pipeline import NOW, spec

    entry = Entry("https://demo.example.org/list/9.html", "活动")
    body = Parsed(url=entry.url, body="报名截止：2026年12月13日")
    o = build_record(
        spec(timezone="Asia/Shanghai"), entry, body, fetched_at=NOW.replace(hour=17, minute=30)
    )
    assert o.status == "closed"
    extended = notice("报名截止：2026年12月13日，延期至次年1月20日")
    assert extended.registration_deadline == date(2027, 1, 20)
    invalid = notice("报名截止：2027年2月30日")
    assert not verify(invalid, spec_grade="A", today=TODAY, detail_fetched=True)[2]
