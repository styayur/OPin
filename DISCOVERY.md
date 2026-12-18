# Discovery v0.2.0-rc.1

2026-12-18 · [Draft PR 5](https://github.com/styayur/OPin/pull/5) · [Preview and SHA-256](https://github.com/styayur/OPin/releases/tag/v0.2.0-rc.1) · [Previous engineering log](#discovery--development-log)

**Prerelease published. Stable remains blocked on live refresh of the legacy sources.**
The production branch remains at 26eeeb069387b7c2f1c063bd45d896ff3a269ccc.
The preview tag points to 54bc993f81cdbd26204018c649819f1518eabb98.
Commit 7731437 adds preview dispatch for the same scheduled workflow, without changing the tagged portal.

## What changed since a1e0630

The release snapshot has 87 distinct normalized titles, 31 open calls including six practice competitions, one rolling call, one upcoming call, 52 closed and two unknown. There are 12 approved sources, 11 represented, and 70 held records. Eight formerly held records and 16 entries from new sources account for the increase from 63. The previous six open calls remain. Three existing CIE notices, seven DrivenData entries and 15 new programme entries supply the 25 additional open calls. The 20-source and 50-open goals are product targets.

### Independent review

A separate automated reviewer read the stored notices without the original labels or rules. The [frozen first pass](tests/blind.csv) covers 141 IDs, with 129 detail snapshots and 12 listing-only observations. The reviewer knew the sampling strata. This is an independent assessment of the old implementation. The fixes used these findings, so the same labels cannot estimate generalization after tuning. No human sign-off is implied. There are 95 high, 37 medium and 9 low confidence observations.

The 63 previously public records comprise 38 MLH, 16 China Writer, seven CIE, one Beijing Planetarium and one DrivenData. All 63 canonical links match the labelled originals. Of these, 29 had a recorded live check and 34 had only offline evidence. URL identity and network reachability are separate measures.

| Field in the original 63 | Match among populated, assessable fields | Coverage among assessable cases |
|---|---:|---:|
| Status, counting ended as closed | 61/61 | 61/62 |
| Application or submission date, including one month-only value | 23/23 | 23/23 |
| Event end, separate from application deadline | 39/39 | 39/39 |
| Organizer identity, allowing aliases and abbreviated lists | 12/12 | 12/23 |
| Eligibility audience, including partial excerpts | 16/16 | 16/24 |

One genuinely uncertain month stays unknown. The [CIE proposal](https://www.cie.org.cn/list_43/17101.html) has a February 22 application date from a fixture and no verified active status. The independent label says open. Counting this abstention as a miss gives 61/62 for determinate statuses. Month-only precision was reviewed separately. Pose Bowl was completed, and the group date is excluded from application dates. The ISBONE invoice date has no application meaning. The May 7 CIE work submission moved from registration to submission. Organizer matching compares parties by name, not exact wording or completeness. Audience matching requires relevant scope, not every exception. These measures do not establish full eligibility. In the entire 87, organizers are populated for 12, audience for 22, deadlines for 47, exact deadlines for 45. The 16 new entries are outside the independent sample.

The 78 held IDs cover 24 DataFountain, 23 DrivenData, 18 PKU, six CIE, three China Writer, two planetarium and two MLH. The independent assessment found 60 opportunities, nine non-opportunities and nine uncertain. We restored one proposal, six explicitly labelled practice competitions with extensible listing dates, and one PKU rolling invitation. Of 52 other positive labels still withheld, 47 are historical and five have uncertain status. In the original sample 71/123 positive IDs are now visible, zero of nine negatives are visible, and 17/18 active or rolling positives surface as active (previously 6/18). Counting the uncertain group as true negatives would inflate accuracy. Candidate lists also contained 213 unmatched MLH, 53 DrivenData, six DataFountain and 21 China Writer rows including a possible duplicate. Two externally hosted calls lacked an approved detail origin. These unclassified rows prevent a population recall estimate.

### Sources and collection

The five new [registry entries](sources/registry.json) use automated policy reviews, HTTPS, scoped paths, a 72-hour minimum, 0.5 requests per second and a per-host request cap. Each programme uses the first-party detail or timetable itself. No application form is fetched. Metadata and bounded evidence are indexed, with no permission claimed to republish articles. No login, robots exception or bypass was used.

| First-party source | Observed fields and limits |
|---|---|
| [CERN Careers](https://careers.cern/jobs/tsc-me/) | Seven pages, Geneva local deadline, partial student criteria only |
| [Google Summer of Code](https://developers.google.com/open-source/gsoc/timeline) | One contributor window starting March 15, 2027 at 18:00 UTC, separate from organizer intake |
| [DOE SULI](https://science.osti.gov/wdts/suli/Key-Dates) and [CCI](https://science.osti.gov/wdts/cci/Key-Dates) | One source, two summer programmes, recommendations due January 6 at 17:00 Eastern |
| [ESA Academy](https://education.esa.int/training_current_opportunities/) | Three open training rows, linked status cells and CET deadlines |
| [Amgen Scholars Asia](https://amgenscholars.com/asia-program/) | Three distinct host applications, February 1, 2027 at date precision |

[First strict capture](https://github.com/styayur/OPin/actions/runs/50255103857) and [Amgen capture](https://github.com/styayur/OPin/actions/runs/50255759324) ran on GitHub Ubuntu with direct egress, robots enforcement and no tunnel allowance. Fourteen first-party pages returned 200 across these five sources. The temporary Amgen intake job succeeded but its separate lint job failed on import layout. The temporary tool was removed. UKRI links lacked reliable deadline fields and the UK innovation service was policy-blocked. Neither was enabled. Processing reused the bounded captures locally. The new permanent adapter was exercised with offline structured facts and test HTML. There was no second live crawl. The legacy last-run object still records the partial tunnel run, separately from these strict probes.

### Review and release checks

[CI for the tag](https://github.com/styayur/OPin/actions/runs/50258119578) passed Windows and Ubuntu. 314 local tests include the original 296. Registry, Ruff, locked install, dependency compatibility and pip-audit passed. The editable project itself is outside the dependency advisory scan. Independent code review found the out-of-scope benchmark link, missed future application window, insufficient field checks and lost checkpoint failure. Regression tests cover all four. Chromium 160 passed 16 combinations of four viewport widths, two languages and two themes, including saved-item migration, import, export, navigation and feeds. The 360 px Chinese dark and 1280 px English light screenshots were visually inspected.

The schema remains version 1. The source last_verified_at, verification reviewed_at and quality last_verified values are the same UTC instant or all null. They describe the last live source check, never an offline replay or a person's approval. Forty-eight obsolete IDs have withdrawal explanations and appear in data/retired.json outside the active dataset. Previously saved IDs can be removed. Four old group routes show explicit empty results. All 11 original calendar UIDs survive. Three obsolete reminders carry STATUS:CANCELLED, with their old DTSTART used solely for cancellation. There are 45 exact deadline records. Feed and calendar validation includes single-record calendars. Native Terics integration and full translation of technical messages remain pending.

The [downloaded preview](https://github.com/styayur/OPin/releases/download/v0.2.0-rc.1/OPin-v0.2.0-rc.1.zip) matched the build digest below. On a loopback HTTP server the pinned previous Git tree (139 static files, 113 records) switched to the checked archive (327 files, 87 records) and back. All legacy paths were present and the five primary endpoints matched their expected bytes at each step. A separate production GET of the homepage, dataset, status, RSS and calendar matched main after newline normalization. Pages reported a successful build of 26eeeb0. No live write or rollback was performed.

~~~powershell
python -m tools.rehearse OPin-v0.2.0-rc.1.zip 8a37d37193af7803a74eae3e302cf9526d441cc824b3629cc83e251ada8498eb 26eeeb069387b7c2f1c063bd45d896ff3a269ccc 54bc993f81cdbd26204018c649819f1518eabb98
~~~

### Operating the review queue

The read-only workflow checks the schedule every six hours on main. Before merging, authorized dispatch on codex/discovery uses the same job through ci.yml with refresh=true. A dispatch does not override intervals. Baseline timestamps, recent attempt receipts and a conservative fallback for missing artifacts enforce the minimum intervals. The first [preview refresh](https://github.com/styayur/OPin/actions/runs/50258458794) exercised the no-due path. No live source was due. The [second preview run](https://github.com/styayur/OPin/actions/runs/50258619887) restored the same checkpoint byte-for-byte. The first downloadable review zip passed the site and field gates after extraction. Both were no-due checks. The recovered receipt of December 18 at 08:20:10 UTC moves the first batch to December 19 at 08:20:10 UTC or later.

The cadence artifact retains attempt timestamps and reusable detail ETag or Last-Modified values for 30 days. Validators require the same card and reviewed version. Listing pages are fetched unconditionally when due. No raw page cache, credentials, or SQLite file travels between runners. Source health, prior changes, published rows and held IDs come from the reviewed tree. A failed run leaves it intact. An empty listing, lost record or fetch error stops the candidate. Zero open calls after genuine expiry is acceptable. Simulated time tests covered intervals, a restored 304, extension, explicit cancellation, withdrawal and failure. Silence or a network error does not prove withdrawal.

The review artifact lasts 14 days and includes the candidate zip, checksum, public data and hold ledger. Check the trusted Actions digest before staging into a new folder with python -m tools.bundle candidate.zip --sha256 HASH --stage NEW_FOLDER. Compare the extracted tree and held.json to the prior commit. Run python tools/score.py PATH for the report or add --gate for a nonzero result on regression. CI checks the public snapshot, dated cases, exclusions, schema, host, ID, evidence and the [reviewed field baseline](tests/reviewed.csv). Changes to an approved deadline, cancellation, field evidence or eligibility require comparing to the source and explicitly reviewing the baseline diff. Never regenerate expected answers during scoring. Only merge the reviewed site and matching sources/held.json. For recovery revert the complete site to the previous verified tree through a reviewed commit and verify Pages SHA and endpoint bytes.

**Stable exit condition.** Complete due strict refreshes of the legacy cohort and all five permanent programme adapters. Reconcile the unverified CIE status and any active discrepancies, then repeat the gates and rehearsal on the production candidate. The December 18 checkpoint puts the earliest windows at 08:20:10 UTC (16:20:10 Beijing) on December 19 for MLH, CIE and China Writer, December 20 for DrivenData, PKU and DataFountain, December 21 for the five programme sources and December 25 for the planetarium. Always honor later attempts. Historical records alone need no early collection.

During feature freeze the candidate job reserves due sources through its 35-minute timeout before making requests. Completion replaces the reservation with the actual attempt receipt, including on failure. Check the per-source request counts and direct egress in the job log. A missing active entry on a refreshed programme timetable stops the candidate for review. A retained database row alone cannot prove it is still open.

---

The following is the preserved a1e0630 development record. Its counts, limitations and earlier weekly workflow describe that snapshot.


# Discovery • development log
Base 26eeeb069387b7c2f1c063bd45d896ff3a269ccc, codex/discovery, 2026-12-18.
Production GET index, feed, calendar, JSON and status matched main after newline normalization.
Published 113 from 6 of 7, open 4, closed 69, unknown 40, dated 11, quarantined 24.
Last run offline on Dec 13. GitHub CLI returned zero releases, open PRs and issues.
Local baseline pytest and pip check passed. Source checks used workstation tunnel.

## Data contracts and migration

This is development version 0.2.0.dev0. The current release gate is BLOCKED.
Use a fresh working directory with an empty data/private directory for initial collection.
Keep older SQLite databases and their matching page snapshots as backups. Export refuses
legacy runs without the Discovery marker. Re-extract the source pages before switching.
An offline run never refreshes a live observation. Rows already verified online are retained
during fixture replay. For rule development use a separate database and the offline fixtures.

- The dataset is at [opportunities.json](docs/data/opportunities.json). The item schema remains
  version 1, documented in [schema.json](docs/data/schema.json). Consumers should handle rolling
  and archived states and missing timestamps. The dataset version identifies a build in UTC.
- For month/year precision the public date slot is null. Read the original precision and
  the string in coarse_dates[id][field]. Do not treat earlier padded dates as deadlines.
  The quality map reports field evidence counts, risk codes and last verification per ID.
  Source grades in status.json are registry grades. Item grades may be reduced by extraction risks.
- [changes.json](docs/data/changes.json) lists up to 500 recent public changes from the local
  database. History starts with this database. It is not a cross-deployment audit log.
  [status.json](docs/data/status.json) records the last run, replay, collection and build.
  A null publication time means the build has no deployment receipt. Builds warn on records
  whose last verification is at least seven days old. Rebuild before relying on status.
- Keep feed.xml and calendar.ics at site root. Category paths use category/KEY/feed.xml and
  category/KEY/calendar.ics. Each opportunity/ID/calendar.ics contains its own deadlines.
  RSS uses the notice date or first online observation when available. Consumers should
  reconcile by GUID and read the namespaced update and status fields.
  Calendar submission UIDs retain the original ID. Registration UIDs add -registration.
  Remove the old subscription once before subscribing again to clear legacy false and
  registration-only events. Standard UTC and all-day events are the interoperability boundary.
  [Terics ICS code](https://github.com/styayur/Terics/blob/main/src/v2/ics.ts) was inspected
  read-only. Native import of OPin events into Terics was not demonstrated.

## Operating a candidate

Use the locked install in the README. Use the registry review before any crawl. The scheduled
workflow runs on main only, once a week because the longest registered interval is 168 hours.
It seeds an isolated database from the public snapshot, checks due sources, generates a disposable
candidate and runs the site gate. It has no write token. The ephemeral job cannot preserve HTTP
validators or quarantine history across runs. Persistent self-hosted runs use the private SQLite
database and page cache for validators. The job is unsuitable for unattended publication.

Build into a staging directory with opindex export --out STAGING --site-url YOUR_HTTPS_BASE.
Keep the static files together. In a disposable checkout place the generated tree at docs/ and
run python tools/check_site.py. Only switch the complete tree after validation. For GitHub Pages
the current origin serves main/docs. Publish through a reviewed merge. Keep the last passing
commit, revert a faulty deployment through a new reviewed commit, then compare the served files
and deployed SHA again. No deployment or rollback was exercised for this build.

## Reproduction and evidence

Windows 2026-12-18, Python 3.13.18, Chromium 160.0.8195.19. The final local commands below
returned zero. Browser verification used an isolated Playwright environment with Chromium
installed. The vulnerability scan used pip-audit against the project environment, skipping the
editable project. No known vulnerability was reported. The 22 dependency metadata entries
used MIT, BSD, Apache, PSF and MPL licenses. This was a metadata review.

~~~powershell
uv sync --locked --extra dev
uv pip check
ruff check .
ruff format --check .
python -m pytest -o addopts='' -q
python -m crawler.cli validate --registry-only
python tools/check_site.py
python tools/score.py
data/private/browser/Scripts/python tools/browser_check.py
data/private/browser/Scripts/pip-audit --path .venv/Lib/site-packages --skip-editable
~~~

Two live runs used local tunnel egress during development. The first had an MLH connection
failure. The second had 77 requests, 69 discoveries, one rejected row and a blocked DrivenData
detail path. The runs were closer together than the registry's normal 24–168 hour intervals.
These were manual development runs. No additional live collection is scheduled on this branch.
Subsequent extraction used the saved pages and preserved the recorded online times. A historical
DrivenData listing had no matching detail page in the replay. A fresh checkout cannot reproduce
the private third-party snapshots. Never commit pages, local paths or credentials.

The December 18 [regression set](tests/discovery.csv) covers all six live open records, known
failures, English hackathons and five excluded notices. Empty annotation slots are unscored.
This is a purposive, implementation-informed audit. The classification and status target is
the December 18 snapshot. Earlier data is measured against that target, including a missing ID.

| Measure | Previous snapshot | Candidate |
|---|---:|---:|
| Inclusion | 12/18 | 18/18 |
| Status | 7/13 | 13/13 |
| Primary category | 4/13 | 13/13 |
| Explicit organizer set | 1/8 | 8/8 |
| Deadline kind, precision and value | 5/11 | 11/11 |

Candidate coverage is 12/63 for organizers, 12/63 for eligibility, 19/63 for deadlines and
17/63 for exact deadlines. Normalized title duplicates are 0/63. The survey cannot establish
95% population accuracy. Review found false invoice deadlines, duplicate URLs, invalid calendar
dates, year rollover, timezone, cancellation, empty detail and quarantine problems. Targeted
tests now cover these paths. Further blind sampling and end-to-end operations review remain open.

The [source screen](docs/source-research.md) covers 34 hosts including existing entries.
There are no additional approved channels. Only literature and academic calls contributed
open records. The 20-source and 50-open targets remain unmet. Technical diagnostic strings
are partly English in the Chinese interface. Complex multi-round schedules need individual
review. Changes and cancellations need a live multi-cycle subscription test. These limitations,
unverified production networking, and the lack of a validated automatic publish and rollback
cycle block stable promotion.
