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
