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
        item.status = "unknown"
        item.verification.reviewed_at = None
        db.upsert_opportunity(item, publishable=True, source_id="cie")
        page = [Entry("https://www.cie.org.cn/list_43/1.html", "Other notice")]
        pending = pending_notices(db, page)
        assert pending[0].url == item.source.canonical_url
        assert not pending[0].title
        assert pending_notices(db, pending) == pending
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
    assert item.status == "archived" and item.source.health == "unavailable"
    assert not item.source.last_verified_at and not item.source.application_url
    assert item.verification.field_evidence["registration_deadline"].state == "needs_review"
    assert "STATUS:CANCELLED" in build_ics([item], generated_at=payload["generated_at"])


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
