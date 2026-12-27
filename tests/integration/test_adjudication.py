import json
from pathlib import Path

import pytest

from crawler.adapters.base import Entry, make_soup
from crawler.adapters.cern import section
from crawler.pipeline import pending_notices
from crawler.sources import load_registry
from crawler.storage.db import Database
from tools.refresh import restore
from tools.score import regressions


def test_channel_title_does_not_consume_publication_date():
    from crawler.adapters import get_adapter

    spec = next(s for s in load_registry().enabled_sources() if s.id == "bjp-astro")
    html = (
        '<ul class="block_list"><li><a class="linex1" href="/kphd/test.shtml">'
        "<span>2026-11-12</span>星空摄影征集</a></li></ul>"
    )
    (entry,) = get_adapter(spec.adapter).entries(spec, html, spec.entry_urls[0])
    assert (entry.title, entry.published) == ("星空摄影征集", "2026-11-12")


def test_out_of_page_notice_cannot_be_starved_or_duplicated(tmp_path):
    db = Database(tmp_path / "candidate.sqlite3")
    try:
        restore(db, Path("docs"), load_registry().enabled_sources())
        item = db.get_opportunity("cie-ea378b1e052b1d59")
        assert item.status == "unknown" and not item.verification.reviewed_at
        page = [Entry("https://www.cie.org.cn/list_43/1.html", "Other notice")]
        pending = pending_notices(db, page)
        assert pending[0].url == item.source.canonical_url
        assert not pending[0].title
        assert pending_notices(db, pending) == pending
        item.status = "archived"
        db.upsert_opportunity(item, publishable=True, source_id="cie")
        assert pending_notices(db, page) == pending
    finally:
        db.close()


def cern_sample():
    # Synthetic structural fixture. No claim about an actual application window.
    return """<main><h3>Your profile</h3><ul><li>You are currently studying optics.</li></ul>
    <h4>Eligibility criteria</h4><ul>
    <li>You are a national of a <a>CERN Member State or Associate Member State</a>.
    We cannot consider applications from Example nationals, until review.</li>
    <li>Complete at least 18 months of your studies (3 semesters) at the time of the selection.
    PhD students or holders are not eligible.</li>
    <li>You have a good knowledge of English or French.</li>
    <li>You remain enrolled as a full-time student during your studentship.</li></ul></main>"""


def test_cern_section_detects_context_loss():
    sample = cern_sample()
    rules = section(make_soup(sample))
    assert "Example nationals" in rules["criteria"]
    changed = section(make_soup(sample.replace("until review", "until next year")))
    assert changed["criteria_hash"] != rules["criteria_hash"]
    for term in ("Example nationals,", "Eligibility criteria", "18 months"):
        with pytest.raises(ValueError):
            section(make_soup(sample.replace(term, "")))
    for term in ("a national", "studying"):
        with pytest.raises(ValueError):
            section(make_soup(sample.replace(term, "not " + term)))


@pytest.mark.parametrize(
    "boundary",
    [
        "</section></main><main>",
        "</section>",
        "</section><section>",
        "<aside>",
        "<h1>Another programme</h1>",
        "<h6>Historical requirements</h6>",
        '<div role="heading">Previous call</div>',
        '<div role="region">',
        "<p>Requirements of the previous programme</p>",
    ],
)
def test_cern_cannot_borrow_an_adjacent_list(boundary):
    page = cern_sample().replace("<h4>", "<section><h4>").replace("</h4>", "</h4>" + boundary)
    with pytest.raises(ValueError):
        section(make_soup(page).main)


def test_cern_requires_the_named_heading_and_tolerates_layout_wrappers():
    page = cern_sample().replace("</h4>", "</h4><div>").replace("</main>", "</div></main>")
    assert "optics" in section(make_soup(page).main)["criteria"]
    official = page.replace("Eligibility criteria", "Be sure to meet the eligibility criteria")
    assert section(make_soup(official).main) == section(make_soup(page).main)
    with pytest.raises(ValueError):
        section(
            make_soup(page.replace("Eligibility criteria", "Previous eligibility criteria")).main
        )


def test_unavailable_notice_preserves_history_without_an_active_reminder():
    from crawler.models.opportunity import Opportunity
    from crawler.publish import build_ics

    payload = json.loads(Path("docs/data/opportunities.json").read_bytes())
    row = next(o for o in payload["items"] if o["id"] == "cie-ea378b1e052b1d59")
    item = Opportunity.model_validate(row)
    assert item.status == "unknown" and item.source.health == "unavailable"
    assert not item.source.last_verified_at and not item.source.application_url
    assert item.verification.field_evidence["registration_deadline"].state == "needs_review"
    calendar = build_ics([item], generated_at=payload["generated_at"])
    assert "STATUS:CANCELLED" in calendar and "STATUS:CONFIRMED" not in calendar
    assert "SUMMARY:Unverified reminder removed" in calendar
    row["status"] = "archived"
    assert item.id + " missing withdrawal or cancellation evidence" in regressions(payload)


def test_a_successful_listing_cannot_hide_the_missing_detail(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from crawler.pipeline import RunReport, SourceOutcome
    from tools import refresh

    now = datetime.now(UTC) + timedelta(days=10)
    monkeypatch.setenv("CI", "true")
    monkeypatch.delenv("OPIN_HOLD_FROM", raising=False)
    ledger = tmp_path / "cadence.json"
    attempts = {
        spec.id: now.isoformat() for spec in load_registry().enabled_sources() if spec.id != "cie"
    }
    ledger.write_text(json.dumps({"attempts": attempts}))

    def missing(due, db):
        assert [spec.id for spec in due] == ["cie"]
        row = SourceOutcome("cie", requests=2, discovered=1, unchanged=1, egress_mode="direct")
        return RunReport(1, "live", now.isoformat(), outcomes=[row])

    monkeypatch.setattr(refresh, "run", missing)
    with pytest.raises(ValueError, match="Unverified notices missing"):
        refresh.refresh(Path("docs"), tmp_path / "bundle", ledger, now=now)
    receipt = json.loads((tmp_path / "collection.json").read_bytes())
    assert receipt["expected_sources"] == ["cie"]
    assert receipt["expected_details"] == receipt["missing_details"] == ["cie-ea378b1e052b1d59"]
    assert not (tmp_path / "bundle").exists()


@pytest.mark.parametrize("failure", ["missing", "duplicate", "detail", "parser"])
def test_incomplete_or_contradictory_direct_receipts_are_fatal(failure):
    from crawler.pipeline import RunReport, SourceOutcome
    from tools.refresh import guard

    outcome = SourceOutcome("cie", requests=2, discovered=1, unchanged=1, egress_mode="direct")
    report = RunReport(1, "live", "start", outcomes=[outcome])
    if failure == "missing":
        report.outcomes.clear()
    elif failure == "duplicate":
        report.outcomes.append(outcome)
    elif failure == "detail":
        outcome.failed_details["cie-ea378b1e052b1d59"] = "fetch_error:http_error:404"
    else:
        outcome.parser_failures["cie-ea378b1e052b1d59"] = "programme_layout"
    with pytest.raises(ValueError, match=r"Source receipts|Collection failed"):
        guard(report, set(), set(), expected_sources=["cie"])


def test_new_record_requires_independent_field_review(tmp_path, monkeypatch):
    payload = json.loads(Path("docs/data/opportunities.json").read_bytes())
    uid = payload["items"][0]["id"]
    reviewed = Path("tests/reviewed.csv")
    rows = reviewed.read_text(encoding="utf-8").splitlines(keepends=True)
    blind = Path("tests/blind.csv").read_bytes()
    monkeypatch.chdir(tmp_path)
    reviewed.parent.mkdir()
    reviewed.write_text(
        "".join(row for row in rows if not row.startswith(uid + ",")), encoding="utf-8"
    )
    Path("tests/blind.csv").write_bytes(blind)
    assert uid + " missing field review" in regressions(payload)


def test_bad_cern_layout_does_not_hide_the_other_pages(tmp_path, monkeypatch):
    from crawler import pipeline
    from crawler.record import stable_id
    from tests.security.test_client import make_client
    from tools.refresh import diagnostics, guard

    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp_path / "pages")
    spec = next(s for s in load_registry().enabled_sources() if s.id == "cern")
    html = cern_sample().replace("Eligibility criteria", "Previous eligibility criteria")
    responses = [(200, {"Content-Type": "text/html"}, html.encode()) for _ in spec.entry_urls]
    client = make_client(responses, hosts=set(spec.allowed_hosts))
    db = Database(tmp_path / "db.sqlite3")
    try:
        report = pipeline.run([spec], db, client=client)
        (evidence,) = diagnostics(report)
        assert evidence["requests"] == len(spec.entry_urls)
        assert evidence["parser_failures"] == {
            stable_id(spec.id, url): "Check CERN eligibility heading" for url in spec.entry_urls
        }
        assert evidence["error"]
        with pytest.raises(ValueError):
            guard(report, set(), set())
    finally:
        db.close()


@pytest.mark.parametrize("field", ["note", "hash"])
def test_eligibility_and_origin_are_independently_gated(field):
    payload = json.loads(Path("docs/data/opportunities.json").read_bytes())
    item = next(o for o in payload["items"] if o["id"].startswith("cern-732"))
    if field == "note":
        item["eligibility"]["note"] = "Full-time student."
    else:
        item["source"]["content_hash"] = "a" * 64
    assert any(item["id"] in issue for issue in regressions(payload))


def test_another_programme_on_the_same_host_is_not_a_source():
    payload = json.loads(Path("docs/data/opportunities.json").read_bytes())
    first, second, *_ = [o for o in payload["items"] if o["source"]["source_id"] == "cern"]
    fields = first["verification"]["field_evidence"]
    other = second["verification"]["field_evidence"]["title"]["source_url"]
    fields["categories"]["source_url"] = other
    issue = first["id"] + " mismatched programme evidence"
    assert issue in regressions(payload)
    for proof in fields.values():
        proof["source_url"] = other
    assert issue in regressions(payload)


@pytest.mark.parametrize(
    "defect", ["previous", "outside", "title", "origin", "carried", "health", "replay"]
)
def test_recheck_binds_the_detail_to_its_live_run(defect):
    from datetime import timedelta

    from crawler.models.opportunity import Opportunity
    from crawler.pipeline import RunReport
    from tools.refresh import observed_in_run

    data = json.loads(Path("docs/data/opportunities.json").read_bytes())
    spec = next(s for s in load_registry().enabled_sources() if s.id == "cern")
    item = Opportunity.model_validate(next(o for o in data["items"] if o["id"].startswith("cern-")))
    stamp = item.verification.reviewed_at
    previous = stamp - timedelta(days=1)
    batch = RunReport(1, "live", stamp.isoformat(), stamp.isoformat())
    title = item.verification.field_evidence["title"]
    assert observed_in_run(item, previous, batch, spec)
    if defect == "previous":
        previous = stamp
    elif defect == "outside":
        batch.started_at = batch.finished_at = (stamp + timedelta(seconds=1)).isoformat()
    elif defect == "title":
        title.observed_at = previous
    elif defect == "origin":
        title.source_url = "https://careers.cern/jobs/other/"
    elif defect == "carried":
        title.method = "carry_forward"
    elif defect == "health":
        item.source.health = "unavailable"
    else:
        batch.mode = "offline"
    assert not observed_in_run(item, previous, batch, spec)


@pytest.mark.parametrize(
    "target",
    ["/list_43/20000.html", "/list_43/", "/list_43/17101.html?edition=2029", None],
)
def test_a_redirect_to_a_different_notice_cannot_restore_the_missing_id(
    tmp_path, monkeypatch, target
):
    from crawler import pipeline
    from crawler.sources import source_path_prefixes
    from tests.security.test_client import make_client
    from tools.refresh import diagnostics, observed_in_run

    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp_path / "cache")
    specs = load_registry().enabled_sources()
    spec = next(s for s in specs if s.id == "cie")
    uid = "cie-ea378b1e052b1d59"
    listing = (
        '<ul class="headlines-list"><li><a href="/list_43/17101.html">Test notice</a></li></ul>'
    )
    detail = (
        '<h1 class="headlines-news-title">合成创新大赛公告</h1>'
        '<div class="headlines-news-content">主办单位：示例大学<br>'
        "报名截止：2027年2月28日<br>赛事作品征集</div>"
    )
    headers = {"content-type": "text/html"}
    replies = [(200, headers, listing.encode())]
    if target:
        replies.append((301, {"location": target}, b""))
    replies.append((200, headers, detail.encode()))
    client = make_client(replies, hosts=set(spec.allowed_hosts), paths=source_path_prefixes(spec))
    db = Database(tmp_path / "case.db")
    try:
        restore(db, Path("docs"), specs)
        before = db.get_opportunity(uid)
        batch = pipeline.run([spec], db, client=client)
        row = db.get_opportunity(uid)
        assert observed_in_run(row, None, batch, spec) == (target is None)
        if target:
            assert row == before
            assert not db.document_state(row.source.canonical_url)["local_path"]
            (receipt,) = diagnostics(batch)
            assert receipt["failed_details"] == {uid: "fetch_error:identity_mismatch:200"}
            assert "edition=2029" not in json.dumps(receipt)
    finally:
        db.close()


@pytest.mark.parametrize(
    "source,requests,batch_egress,mode",
    [
        ("cern", 1, "direct", "live"),
        ("cie", 1, "direct", "live"),
        ("doe", 1, "direct", "live"),
        ("esa", 2, "tunnel", "live"),
        ("esa", 2, "direct", "offline"),
        ("esa", 1000, "direct", "live"),
    ],
)
def test_direct_counts_must_cover_registered_pages_and_pending_details(
    source, requests, batch_egress, mode
):
    from crawler.pipeline import RunReport, SourceOutcome
    from tools.refresh import guard

    row = SourceOutcome(source, requests=requests, discovered=7, unchanged=7, egress_mode="direct")
    stamp = "2026-12-26T03:00:00Z"
    report = RunReport(1, mode, stamp, stamp, egress_mode=batch_egress, outcomes=[row])
    kwargs = {"expected_sources": [source]}
    if source == "cie":
        kwargs["expected_details"] = ["cie-ea378b1e052b1d59"]
    with pytest.raises(ValueError, match=r"direct|coverage"):
        guard(report, set(), set(), **kwargs)
    # Three ESA statuses may share the same timetable request.
    row.requests = {"cern": 7, "doe": 2, "cie": 2, "esa": 1}[source]
    report.mode, report.egress_mode = "live", "direct"
    guard(report, set(), set(), **kwargs)


@pytest.mark.parametrize("finish", ["", "invalid", "2026-12-26T02:59:59Z", "2026-12-26T03:00:01"])
def test_a_legacy_only_batch_still_needs_a_complete_live_interval(finish):
    from crawler.pipeline import RunReport, SourceOutcome
    from tools.refresh import guard

    row = SourceOutcome("mlh", requests=2, discovered=1, unchanged=1, egress_mode="direct")
    report = RunReport(1, "live", "2026-12-26T03:00:00Z", finish, "direct", [row])
    with pytest.raises(ValueError, match="interval"):
        guard(report, set(), set(), expected_sources=["mlh"])
