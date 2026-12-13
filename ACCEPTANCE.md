# Acceptance record — v0.1.0 “Genesis”

Verified 2026-12-13 against `https://styayur.github.io/OPin/` and the commit history at
`HEAD = 53f9e8c` plus the two commits that followed. Statuses are honest: **PASS** means someone
observed it, **NOT EXECUTED** means it was never tried, and neither is written as a pass.

## 1. Collection and provenance

| Item | Status | Evidence |
|---|---|---|
| Only approved hosts are reachable | PASS | `tests/security/test_urls.py`, `test_network.py`; `opindex net probe --source <id>` accepts only registry ids |
| Seven sources with dated human review + robots decision | PASS | `sources/registry.json`, `sources/policies/*.json` |
| Per-source request budget (≤15/run, ~1 rps) | PASS | `crawler/pipeline.py::client_for`; live run recorded `requests` per source, not cumulative |
| Conditional GET / unchanged short-circuit | PASS | live run then `crawl --offline` replay: run 14 reported 136 unchanged, 0 requests |
| No new hosts discovered at run time | PASS | off-registry row dropped — `test_a_row_pointing_off_the_registry_never_becomes_an_entry` |
| Evidence attached to every populated field | PASS | `test_every_populated_field_carries_the_page_it_came_from`; detail pages render the quote table |

## 2. Anti-fabrication rules

| Rule | Status | Evidence |
|---|---|---|
| Unstated fee never becomes “free” | PASS | 111 of 113 published records report `entry_fee.status = unknown`; only two pages state a waiver |
| Registration deadline ≠ submission deadline | PASS | `test_registration_and_submission_are_not_the_same_slot` |
| Prize pool ≠ single award | PASS | `test_two_sources_produce_records_a_gate_and_a_portal` asserts `amount_basis = total_pool` |
| Unreachable page ≠ cancelled event | PASS | `test_an_unreachable_page_is_not_a_cancelled_event` |
| Bare deadline stays a verbatim note | PASS | `test_a_deadline_without_a_label_stays_a_quoted_note` |
| Month/year precision not inflated to a day | PASS | `test_a_month_only_deadline_stays_a_month`; `_stated()` prints “2026-11 (month only)” |

## 3. Gate and integrity

| Item | Status | Evidence |
|---|---|---|
| Conflicting claims block publication | PASS | `test_conflicting_deadlines_block_publication` (`conflicting_deadlines`) |
| Grade D / undated C held back | PASS | 24 quarantined records, each with recorded reasons; `test_a_listing_only_record_is_downgraded_and_held_when_it_has_no_date` |
| Cross-source duplicate becomes one record + alternate | PASS | `test_the_same_notice_on_two_sites_becomes_one_record_with_an_alternate`; integration run merged 2 |
| Stored records re-parse against the schema | PASS | `opindex validate` → 137 records, 0 invalid |
| Atomic publication, last snapshot survives a failure | PASS | `write_atomic` rename + `test_an_atomic_write_replaces_the_file_and_leaves_no_trash` |

## 4. Publication surface

| Item | Status | Evidence |
|---|---|---|
| Portal served | PASS | `/OPin/`, `open.html`, `method.html`, `category/*`, `source/*`, `opportunity/*/index.html` → HTTP 200 |
| Feeds served and parse | PASS | `feed.xml` 99,530 B parsed by `tools/check_site.py`; `calendar.ics` 5,668 B with CRLF and unique UIDs |
| Dataset served | PASS | `/OPin/data/opportunities.json` 599,552 B, 113 items, licence + attribution present |
| Relative links resolve at the deployed depth | PASS | asset fetches from a two-level page returned 200; `test_every_generated_link_resolves_inside_the_built_site` |
| No third-party script, font, image or tracker | PASS | `tools/check_site.py` scans every page for external `src`/`href` |
| CSP, referrer and robots directives present | PASS (as `<meta>`) | emitted in every page; see the blocked item below |

## 5. Blocked by the platform, not by this project

| Item | Status | Why |
|---|---|---|
| Security response headers (`Content-Security-Policy`, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, `Permissions-Policy`) | **BLOCKED** | GitHub Pages for a project site cannot attach custom response headers. The portal ships the CSP as a `<meta http-equiv>` element and states the limitation in `docs/data/status.json`, on the method page, and in `SECURITY.md` rather than claiming a header it does not send. |
| Same-origin cookie-free session isolation | NOT APPLICABLE | The site stores nothing; there is no login, no comment form, no analytics. |

## 6. Not executed

| Item | Status | What would be needed |
|---|---|---|
| Human field-accuracy benchmark over ≥30 records | **NOT EXECUTED** | A person comparing each extracted value against the source page and grading it. The offline tests pin behaviour, not accuracy against reality. |
| Scheduled collection (cron / Actions on a timer) | **NOT EXECUTED** | The workflow runs on push and manual dispatch only; a timed crawl needs a host whose egress is not this workstation's fake-IP tunnel. |
| Scale run beyond ~140 records | **NOT EXECUTED** | SQLite, per-source budgets and page caps are unexercised above the current volume. |
| Adapter behaviour against a site redesign | NOT EXECUTED | Only the seven registered layouts have been read live. |
| Independent security review | NOT EXECUTED | No external auditor has looked at this code. |

## 7. Automated checks

- 276 offline tests: 167 unit, 106 security, 3 integration. `python -m pytest` needs no network.
- `ruff check .` and `ruff format --check .` clean.
- GitHub Actions (`ci`, run 49123442358 and later): `tests` and `site` jobs **PASS** on `ubuntu-latest`,
  Python 3.12, `permissions: contents: read`, actions pinned to verified commit SHAs.
- Dependabot reported one moderate advisory (`pytest < 9.0.3`, dev-only). Addressed by moving the dev
  extra to `pytest>=9.0.3,<10`; the alert stays open until the next dependency-graph scan.
- No CI job performs collection. Collection runs on the maintainer's machine; the committed `docs/`
  folder is the artefact Pages serves, which keeps crawl credentials out of the build entirely.

## 8. Known defects at release

- Two published records state a fee; 111 do not, so the portal's fee column is mostly “not stated”.
  This is the intended reading of the evidence, not a bug — but it makes the index less useful than a
  guessing one would look.
- 11 of 113 records carry a deadline the extractor could attribute to a specific gate. Widening that
  ratio means writing more label patterns against real page wording, one source family at a time.
- `pku-iie` contributes 0 publishable records: its channel pages are course previews and duty rosters,
  which the gate correctly refuses. The source stays enabled because the registry review is valid.
