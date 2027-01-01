"""Release checks use saved facts or a scripted transport, never the public network."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from crawler import pipeline
from crawler.adapters.programmes import ProgrammeAdapter
from crawler.legacy import EVENTS, RETIRED
from crawler.publish import build_ics
from crawler.record import build_record
from crawler.sources import load_registry
from crawler.storage.db import Database
from tests.security.test_client import make_client
from tests.unit.test_pipeline import spec
from tools.bundle import stage
from tools.refresh import due_sources, guard, hydrate, validators
from tools.score import regressions

NOW = datetime(2026, 12, 18, tzinfo=UTC)
PROGRAMMES = {
    "gsoc": "2027 Timeline "
    "March 15 - 18:00 UTC GSoC contributor application period begins "
    "March 30 - 18:00 UTC GSoC contributor application deadline",
    "cern": "Before 03/03/2027 at 23:59 (Geneva Time)",
    "amgen": "APPLICATION DEADLINE: 1 February 2027",
    "esa": """<table><tr><th>Deadline</th></tr>
<tr><td>March</td>
<td>Space Course</td>
<td>27 December 2026, 23:55 CET</td>
<td>Training</td>
<td><a href='/apply-for-space/'>Open</a></td></tr></table>""",
    "doe": """<table><tr><td>SULI Internship Term:</td>
<td>Summer 2027</td></tr>
<tr><td>On-line Application Opens</td>
<td>October 14, 2026</td></tr>
<tr><td>Applications including recommendations Due</td>
<td>January 6, 2027 5:00 PM ET</td></tr></table>""",
}


@pytest.mark.parametrize("key", PROGRAMMES)
def test_programme(key):
    from crawler.adapters.programmes import programme_detail

    s = next(s for s in load_registry().enabled_sources() if s.id == key)
    adapter = ProgrammeAdapter()
    (row,) = adapter.entries(
        s, "<main><h1>Applications</h1>" + PROGRAMMES[key] + "</main>", s.entry_urls[0]
    )
    o = build_record(s, row, programme_detail(row), fetched_at=NOW)
    assert o.status == ("upcoming" if key == "gsoc" else "open")
    if key == "doe":
        assert o.registration_deadline.astimezone(UTC).hour == 22
    with pytest.raises(ValueError):
        adapter.entries(s, "<main>Layout changed</main>", s.entry_urls[0])


def test_cern_criteria_skip_benefits_and_keep_whole_conditions():
    s = next(s for s in load_registry().enabled_sources() if s.id == "cern")
    condition = "You must remain enrolled as a student for the entire duration."
    html = (
        "<main><h1>Summer students</h1>"
        + PROGRAMMES["cern"]
        + "<ul><li>Student insurance</li><li>Student lectures</li></ul>"
        + "<p>You are a national of "
        + "x" * 270
        + ".</p>"
        + f"<p>{condition}</p></main>"
    )
    (row,) = ProgrammeAdapter().entries(s, html, s.entry_urls[0])
    assert row.fields["criteria"] == condition


def test_cycle():
    for s in load_registry().enabled_sources():
        prior = {s.id: {"last_run_at": NOW.isoformat()}}
        due = NOW + timedelta(hours=s.crawl_interval_hours)
        assert not due_sources([s], prior, {}, due - timedelta(seconds=1))
        assert due_sources([s], prior, {}, due) == [s]
        assert not due_sources([s], prior, {"attempts": {s.id: due.isoformat()}}, due)


def test_loss_not_zero_open():
    outcome = pipeline.SourceOutcome(
        "gsoc", discovered=1, unchanged=1, requests=1, egress_mode="direct"
    )
    result = pipeline.RunReport(1, "live", NOW.isoformat(), NOW.isoformat(), "direct", [outcome])
    guard(result, {"a"}, {"a"})
    with pytest.raises(ValueError, match="missing from refresh"):
        guard(result, {"a"}, {"a"}, pending={"a"})
    outcome.egress_mode = "mixed"
    with pytest.raises(ValueError, match="direct"):
        guard(result, {"a"}, {"a"})
    outcome.egress_mode = "direct"
    with pytest.raises(ValueError):
        guard(result, {"a"}, set())
    result.outcomes[0].discovered = 0
    with pytest.raises(ValueError):
        guard(result, {"a"}, {"a"})


def test_contract():
    dataset = json.loads(Path("docs/data/opportunities.json").read_text(encoding="utf8"))
    assert not list(regressions(dataset))
    for uid in RETIRED:
        html = Path(f"docs/opportunity/{uid}/index.html").read_text(encoding="utf8")
        assert "Withdrawn from OPin" in html and uid in html
        assert "活动是否取消，请向主办方确认" in html
        assert "Check with the organiser" in html
        assert 'aria-current="page"' not in html
        assert 'href="../../index.html"' in html
    calendar = Path("docs/calendar.ics").read_text(encoding="utf8")
    for uid in EVENTS:
        assert calendar.count("UID:" + uid + "@openopportunityindex") == 1
    assert calendar.count("SUMMARY:Withdrawn deadline") == 3
    row = next(o for o in dataset["items"] if o["status"] == "open")
    row["status"] = "closed"
    row["source"]["last_verified_at"] = None
    assert len(list(regressions(dataset))) >= 2


def test_malicious_bundle(tmp_path):
    from zipfile import ZipFile

    from tools.bundle import digest

    bad = tmp_path / "bad.zip"
    with ZipFile(bad, "w") as z:
        z.writestr("../escaped.js", "bad")
    with pytest.raises(ValueError):
        stage(bad, digest(bad), tmp_path / "new")
    assert not (tmp_path / "escaped.js").exists()


@pytest.mark.parametrize(
    ("note", "status"), [("本次活动取消", "cancelled"), ("本次征集已撤回", "archived")]
)
def test_cycles_with_304_and_withdrawal(note, status, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp_path / "pages")
    s = spec()
    db = Database(tmp_path / "one.db")

    def cycle(day, text):
        now = NOW + timedelta(days=day)
        monkeypatch.setattr(pipeline, "_now", lambda: now)

        def ok(html):
            return 200, {"Content-Type": "text/html; charset=utf-8", "ETag": '"abc"'}, html.encode()

        listing = ok(
            '<ul class="news"><li><a href="/list/a">'
            '<span class="t">阅读创作征集</span></a></li></ul>'
        )
        detail = (
            ok(
                f'<div class="article"><h1>阅读创作征集</h1>'
                f"<p>主办单位：示例大学</p><p>{text}</p></div>"
            )
            if text
            else (304, {}, b"")
        )
        client = make_client([listing, detail], hosts={"demo.example.org"})
        result = pipeline.run([s], db, client=client)
        assert not result.failed, result.as_dict()
        if not text:
            assert client._client.calls[-1][1]["If-None-Match"] == '"abc"'
        return next(db.iter_opportunities(publishable_only=True))

    first = cycle(0, "投稿截止：2027年1月1日")
    cache = validators(db)
    db.close()
    db = Database(tmp_path / "two.db")
    db.upsert_opportunity(first, publishable=True, source_id=s.id)
    hydrate(db, cache)
    assert cycle(2, None).verification.reviewed_at > first.verification.reviewed_at
    extended = cycle(4, "投稿截止：2027年1月1日，延期至2027年2月2日")
    assert extended.submission_deadline > first.submission_deadline
    last = cycle(6, note)
    assert last.status == status
    assert last.id == first.id and last.submission_deadline == extended.submission_deadline
    assert "STATUS:CANCELLED" in build_ics([last], generated_at=NOW.isoformat())
    db.close()


def test_programme_explicit_future_opening():
    from crawler.adapters.programmes import programme_detail

    s = next(s for s in load_registry().enabled_sources() if s.id == "amgen")
    html = (
        "<main><h1>Kyoto</h1>Applications open on 15 January 2027. "
        + PROGRAMMES["amgen"]
        + "</main>"
    )
    (row,) = ProgrammeAdapter().entries(s, html, s.entry_urls[0])
    o = build_record(s, row, programme_detail(row), fetched_at=NOW)
    assert o.status == "upcoming"
    assert o.registration_opens_at.isoformat() == "2027-01-15"


def test_mlh_fetches_only_reviewed_markdown_details():
    from crawler.adapters import get_adapter

    s = next(s for s in load_registry().enabled_sources() if s.id == "mlh")
    table = (
        "## Past Events\n"
        "| [HTML](https://events.mlh.io/events/123) | May |\n"
        "| [Query](/events/html?file=.md) | May |\n"
        "| [Markdown](/events/one.md) | May |\n"
    )
    (entry,) = get_adapter(s.adapter).entries(s, table, s.entry_urls[0])
    assert entry.url == "https://www.mlh.com/events/one.md"


def test_out_of_scope_drivendata_card():
    from crawler.adapters import get_adapter

    s = next(s for s in load_registry().enabled_sources() if s.id == "drivendata")
    card = (
        '<div class="panel-container"><a class="image" href="/benchmarks/310/" '
        'title="Medical benchmark"></a></div>'
    )
    adapter = get_adapter(s.adapter)
    assert not adapter.entries(s, card, s.entry_urls[0])
    assert adapter.entries(s, card.replace("benchmarks", "competitions"), s.entry_urls[0])


@pytest.mark.parametrize("key", ["title", "categories", "date_precision", "excerpt"])
def test_tampered_fields(key):
    payload = json.loads(Path("docs/data/opportunities.json").read_text(encoding="utf8"))
    row = next(o for o in payload["items"] if o["id"].startswith("cern-"))
    if key == "excerpt":
        row["verification"]["field_evidence"]["registration_deadline"][key] = "Not a deadline"
    elif key == "date_precision":
        row[key]["registration_deadline"] = "year"
    else:
        row[key] = ["literature"] if key == "categories" else "Retrospective award ceremony"
    assert list(regressions(payload))


def test_missing_checkpoint_defers_even_overdue_sources(tmp_path, monkeypatch):
    from tools import refresh as module
    from tools.refresh import refresh

    monkeypatch.setattr(module, "run", lambda *args: pytest.fail("network attempted"))
    later = NOW + timedelta(days=10)
    monkeypatch.setenv("OPIN_HOLD_FROM", later.isoformat())
    state = tmp_path / "state.json"
    refresh(Path("docs"), tmp_path / "check", state, now=later)
    assert len(json.loads(state.read_text())["attempts"]) == len(load_registry().enabled_sources())
    from zipfile import ZipFile

    with ZipFile(tmp_path / "check/candidate.zip") as bundle:
        assert json.loads(bundle.read("data/changes.json")) == json.loads(
            Path("docs/data/changes.json").read_bytes()
        )


def test_failed_collection_reserves_only_due_sources(tmp_path, monkeypatch):
    from tools import refresh as module

    monkeypatch.setenv("CI", "true")
    monkeypatch.delenv("OPIN_HOLD_FROM", raising=False)
    state = tmp_path / "cadence.json"
    # Advance from this snapshot, including the latest successful ESA observation.
    generated = json.loads(Path("docs/api/v1/index.json").read_bytes())["generated"]
    now = datetime.fromisoformat(generated) + timedelta(days=10)
    state.write_text(json.dumps({"attempts": {"mlh": now.isoformat()}}))

    def interrupted(due, db):
        attempts = json.loads(state.read_text())["attempts"]
        assert attempts["mlh"] == now.isoformat()
        assert due and all(s.id != "mlh" for s in due)
        assert all(datetime.fromisoformat(attempts[s.id]) > now for s in due)
        raise RuntimeError("interrupted")

    monkeypatch.setattr(module, "run", interrupted)
    started = datetime.now(UTC)
    with pytest.raises(RuntimeError, match="interrupted"):
        module.refresh(Path("docs"), tmp_path / "review", state, now=now)
    assert datetime.fromisoformat(json.loads(state.read_text())["attempts"]["esa"]) >= started
    assert not (tmp_path / "review").exists()
