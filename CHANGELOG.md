# Changelog

All dates are the date the work landed. Format follows Keep a Changelog; the project follows
semantic versioning.

## v0.10.1 · Empiria · 2026-12-30 – 2027-01-01

See [published snapshots and downloads](https://github.com/styayur/OPin/releases).

- Check coarse deadlines at the end of the local month or year, revalidate classic details on upgrades, and verify published pages against the assembled snapshot after deployment.
- Quarantine unreviewed classic discoveries, distinguish household registration from team requirements and preserve source clocks across failed or partial deployments. Bind new projections to run manifests and replay them in deterministic order.
- Add scoped terms for research placements, engineering scholarships and Chinese university notices. Distinguish individual, institutional, nomination and invitation paths. Track targeted degree, dates, fees, stipends and application stages with field evidence.
- Publish [actionability v1](docs/api/v1/actionability.json) and matching local filters for the site, CLI and MCP. Improve narrow-screen details, evidence navigation, deadline sorting and evaluation of partially known alternatives.
- Retain [OCB v1](benchmarks/ocb/METHOD.md) and add [OCB v2](benchmarks/ocb/v2/METHOD.md) with independent labels, grouped evaluation, uncertainty estimates and a separate census of actionable records. See the [data guide](DISCOVERY.md#empiria-v0101) for definitions and limits.

## [v0.10.0 · Cognition](https://github.com/styayur/OPin/releases/tag/v0.10.0) · 2026-12-29

- Compare opportunities, keep unknowns in filtered results, check the evidence for each condition and manage an optional local profile in English or Chinese.
- Add versioned semantics, source health and provider concentration beside the v1 index. The CLI and read-only MCP expose structured search, decisions, comparison and diagnostics.
- Add 51 contributing employer directories to Radar. Distinguish employers from hosting platforms, respect host-level holds and retain prior observations on incomplete or failed collection.
- Validate against [OCB v1](benchmarks/ocb/METHOD.md), compare the browser and Python engines, and exercise recovery, accessibility and scaled loads. See the [data and operating guide](DISCOVERY.md#cognition-v0100) for limits.

## [v0.9.1 · Legibility Stable](https://github.com/styayur/OPin/releases/tag/v0.9.1) · 2026-12-29

- Read deadlines, restrictions and publishers in a bilingual directory with persistent filters, input composition support and a more compact mobile layout.
- Share individual records, navigate with Back and Forward, and return to the same position and keyboard focus after closing a dialog.
- Review evidence by field and compare conflicting sources. Group conditions without usable evidence and keep the original evidence JSON available on demand.
- Rebuild both interfaces from the checked snapshot without advancing its dates. Keep API v1, the classic dataset, subscriptions, storage keys and matching rules compatible. See the [design and operating guide](DISCOVERY.md#legibility-v091).

## [v0.9.0 · Nexus Stable](https://github.com/styayur/OPin/releases/tag/v0.9.0) · 2026-12-29

- Carry forward checked data between scheduled Pages updates. Validate each artifact digest, isolate failed collectors and support restoring the repository snapshot without fetching.
- Use reviewed summaries and short evidence locators for two CIE eligibility passages from #15.

- Apply the source rights, public-summary and web history updates in #12–#14 to both public views. Preserve evidence timestamps and distinguish data rights from the software licence.

- Nexus v0.9.0 adds static versioned JSON, source observations, deltas, entity links, an OpenAPI description, local CLI queries and a read-only MCP server.
- Resonance v0.8.0 adds bilingual discovery, browser-only profile matching, a saved application timeline and filtered RSS, ICS, JSON and change exports.
- Aperture v0.7.0 separates verified openings, discovery leads and archived editions. It adds UKRI, Simpler.Grants.gov, Erasmus Mundus, OIST, NLnet, CCFDDL and public internship boards.
- Discovery, Veritas, Continuity, Compass and Horizon were merged in [#5](https://github.com/styayur/OPin/pull/5) through [#9](https://github.com/styayur/OPin/pull/9). All seven preceding milestones were released in order on 2026-12-29. See the [design and operating guide](DISCOVERY.md).

## Prior releases · 2026-12-29

- [v0.2.0 · Discovery](https://github.com/styayur/OPin/releases/tag/v0.2.0)
- [v0.3.0 · Veritas](https://github.com/styayur/OPin/releases/tag/v0.3.0)
- [v0.4.0 · Continuity](https://github.com/styayur/OPin/releases/tag/v0.4.0)
- [v0.5.0 · Compass](https://github.com/styayur/OPin/releases/tag/v0.5.0)
- [v0.6.0 · Horizon](https://github.com/styayur/OPin/releases/tag/v0.6.0)
- [v0.7.0 · Aperture](https://github.com/styayur/OPin/releases/tag/v0.7.0)
- [v0.8.0 · Resonance](https://github.com/styayur/OPin/releases/tag/v0.8.0)

- Bind renewed detail checks to the current live run. Preserve independent field decisions and cycle history.
- Isolate failed source writes and retain successful observations for review.
- Preview browser-local profiles, search preferences and eligibility explanations in Compass.
- Add the Horizon v1 dataset schema, snapshot quality report and reproducible ZIP metadata. No new source has been enabled by the pre-screen.

## v0.2.0-rc.1 • Discovery preview

- Add five reviewed programme sources and recover eight active calls from quarantine.
- Gate dated samples and reviewed fields. Preserve old links and cancel invalid calendar reminders.
- Stage checked, downloadable candidates with per-source scheduling and rollback verification.

## Discovery development history

- Separate actionable dates from event dates, reject result pages and retain coarse precision.
- Add combined search, local saves, bilingual controls, themes, category feeds and per-record calendars.
- Preserve live verification across offline replay and refuse empty exports. Add a read-only scheduled candidate check.
- See [migration notes and limitations](DISCOVERY.md). Production still serves the previous snapshot.

## v0.1.0 “Genesis” — 2026-12-13

First runnable release: seven approved sources, 137 stored records (139 discoveries before dedup),
113 published, 24 held back by the gate, a 132-page static portal and three open feeds, published to
GitHub Pages.

### Phase 6 — publication and acceptance

- `https://github.com/styayur/OPin` holds the code; `docs/` is the published portal, served from
  `https://styayur.github.io/OPin/` by GitHub Pages, so the artefact a reader opens is the artefact in
  the repository. Third-party page snapshots stay out of the tree.
- `.github/workflows/ci.yml` runs the suite, the linters, `opindex validate --registry-only` and
  `tools/check_site.py` under `permissions: contents: read`, with the pinned actions checked out at
  their immutable SHAs. No job performs collection, so no crawl credential sits in CI.
- `.gitattributes` stores LF and keeps the calendar byte-exact; the first Pages build failed the ICS
  check because the CRLF stream had been normalised away on the way in.
- `ACCEPTANCE.md` records the matrix honestly: what passed, what is blocked by the platform (custom
  response headers on a project Pages site), and what was not executed at all — a ≥30-sample human
  field-accuracy benchmark, scheduled collection, and a run at a scale beyond a few hundred records.

### Phase 5 — open feeds and atomic publication

- `crawler/publish.py`: JSON dataset (the stored record verbatim), RSS 2.0 with `opind:` extension
  elements, ICS with RFC 5545 folding, all-day events, stable `UID:<record id>` so a re-publish
  updates a subscriber's entry instead of stacking duplicates, and `status.json` with the last run,
  per-source health and the declared known limits. Every writer goes through `write_atomic`, which
  writes a sibling temp file and `os.replace`s it, so a crash leaves the previous artefact intact.
- Records with no stated date are absent from the calendar rather than given an invented one.
- Fixes: `xml_text` escaped nothing beyond the five XML entities and left control characters that make
  an XML parser choke; `public_dict` re-emitted date-only values as midnight datetimes, which broke
  the round trip through the model's own precision check.

### Phase 4 — static portal

- `crawler/site.py` renders index, open, categories, per-category, per-source, method and one detail
  page per record (132 pages for 113 records) with every value escaped; `crawler/static/` holds the
  native CSS and a ~40-line filter script that only hides cards already in the DOM.
- Each detail page shows the field table, the quoted evidence behind it (excerpt, URL, observed time,
  extraction method), the risk flags a reader should weigh, and any alternate origins.
- Links are relative and derived from each page's own output path, so the site works from a filesystem
  checkout and from `https://styayur.github.io/OPin/` alike. Stale pages from an earlier export are
  pruned only after the whole new portal has rendered successfully.
- `tools/check_site.py` verifies the committed artefact: feeds parse, front-page counts match the
  dataset, no third-party script/asset/image reference, CSP meta present, ICS uses CRLF and unique UIDs.

### Phase 3 — grading, risk detection, deduplication, publication gate

- `crawler/verification/`: `grading.grade_for` (source grade downgraded by unresolved evidence gaps),
  `risks.detect_risks` warnings (`deadline_passed`, `conflicting_fee_statement`, `body_thin`,
  `conflicting_deadlines`, …) with a `BLOCKING` subset, and `grading.decide` returning the publishable
  verdict plus machine-readable reasons.
- `crawler/verification/dedup.py`: title-normalisation key plus date proximity and organiser overlap
  decide a cross-source duplicate; the merge keeps one canonical record and attaches the other as an
  alternate (capped, deduplicated by URL).
- 24 records are held back by the gate with recorded reasons — course previews and duty rosters from a
  university channel, and undated notices that would read as actionable but are not.

### Phase 2 — adapters and the collection pipeline

- `crawler/adapters/`: `md_table`, `html_list`, `html_cards`, `html_channel` — all configuration-driven
  from `adapter_config`; no adapter creates an HTTP client.
- `crawler/pipeline.py`: per-source client so one site cannot exhaust another's request budget,
  conditional GET against stored ETag/Last-Modified, content-hash short-circuit, same-day reuse of the
  snapshot already on disk, fixtures for offline replay, and the build → verify → write sequence that
  quarantines or releases each record inside a transaction.
- Fixes found while running against live sites: a card grid's `row_selector` matched the anchor itself
  so zero rows were read; flattening a detail body onto one line merged `主办单位:X` into the following
  sentence and produced an invented organiser; a `.md` URL that answered with HTML was mined as
  markdown and yielded the page's own markup as the summary; `报名` on the line above disqualified a
  `作品截稿日期` deadline below it; a listing-only record was published with a fabricated status.

### Phase 1 — foundation

- Brand centralised in `crawler/brand.py`; nothing else hard-codes the working name, the user agent
  or the repository URL.
- Strict source registry (`crawler/models/source.py`, `sources/registry.json`) with an approval gate:
  a source cannot be enabled unless its policy review is approved, dated, attributed, and carries a
  robots.txt decision. Seven reviewed sources registered; each entry names its hosts, entry URLs,
  detail path prefixes and adapter configuration.
- Egress layer (`crawler/security/`): HTTPS-only, port-443-only, exact-host allowlist, IP-literal and
  private/metadata-range rejection (IPv4, IPv6, IPv4-mapped, 6to4, Teredo, NAT64), resolve-then-dial
  the validated address to remove the DNS-rebinding window, per-hop redirect re-validation, streaming
  byte caps, request budget, monotonic run deadline, per-host throttling, conditional GET, hard stop
  on 401/402/403/407/451 and rate-limit handling that honours `Retry-After`, and no proxy or
  credential inheritance from the environment (`trust_env=False`).
- `sources/egress.json` declares the local fake-IP tunnel range as an explicit, documented narrowing;
  `parse_cidrs` refuses ranges that would re-permit private or documentation space, and
  `egress_mode()` reports direct/tunnel/mixed/none for every run.
- Opportunity schema (`crawler/models/opportunity.py`) encoding the anti-fabrication rules: date
  precision preserved, unknown stays unknown, unpublished fee is never `free`, total prize pool is
  distinct from single awards, registration deadline distinct from submission deadline, republication
  date distinct from original publish date, organiser identity never inferred from a title.
- Rule-based extraction (`crawler/extraction/`): CN/EN date normalisation with precision levels,
  fee/prize/organiser/eligibility/copyright/category extraction where every populated field carries
  its source URL, observation time and a bounded excerpt.
- SQLite storage (`crawler/storage/db.py`): versioned schema, upsert with field-level diffing into a
  change log (deadline moves are recorded as extended or shortened), document state for ETag/
  Last-Modified, run history, source health rows, quarantine that records and restores the previous
  visibility, and transactional writes over a WAL-enabled database.
- robots.txt parser and decision function following RFC 9309 (longest match, `Allow` breaks ties,
  empty `Disallow` means open, a missing file is not a refusal), plus pre-flight source checks that
  write a machine-readable policy note per source.
- `opindex` CLI (`crawler/cli.py`, `crawler/__main__.py`): `init`, `status`, `sources list|check`,
  `net probe`, `validate` — non-interactive, `--json` where it helps, with stable exit codes
  0/1/2/3/4. `net probe` accepts only registered source ids, never an arbitrary URL.
- Offline test suite at the end of Phase 1: 243 tests across model, extraction, storage, source
  governance, CLI behaviour and the whole security surface, with a recording transport that fails the
  suite if a blocked host ever reaches a socket. The suite now stands at 276 tests, still offline.
- Fixes found by those tests: redirects were not being followed from the re-validated hop; quarantine
  release did not restore the previous visibility; a deadline moved earlier was logged as an
  extension; `localhost` and other non-public hostnames were accepted by the URL guard; off-site links
  could escape the originating host during discovery; `robots.txt` was blocked by the source's own
  detail-path rule; a Brotli body was being handed to the extractor undecoded; an unprobed check
  reported a reachability verdict it had not earned.
- Docs: `README.md`, `SECURITY.md`, `docs/source-research.md` (the request log behind the registry),
  AGPL-3.0-only licence.

### Planned

- A ≥30-sample human field-accuracy benchmark, so the published grades carry a measured error rate
  rather than a reasoned one.
- Scheduled collection on a host without a fake-IP tunnel, which narrows the declared egress caveats.
- An acceptance matrix re-run at a scale beyond a few hundred records.

## v0.0.0 — 2026-12-13

Repository initialised; no released versions yet.
