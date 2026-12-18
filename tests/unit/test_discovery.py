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
