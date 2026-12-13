# Changelog

All dates are the date the work landed. Format follows Keep a Changelog; the project follows
semantic versioning.

## Unreleased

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
- Offline test suite: 243 tests across model, extraction, storage, source governance, CLI behaviour
  and the whole security surface, with a recording transport that fails the suite if a blocked host
  ever reaches a socket.
- Fixes found by those tests: redirects were not being followed from the re-validated hop; quarantine
  release did not restore the previous visibility; a deadline moved earlier was logged as an
  extension; `localhost` and other non-public hostnames were accepted by the URL guard; off-site links
  could escape the originating host during discovery; `robots.txt` was blocked by the source's own
  detail-path rule; a Brotli body was being handed to the extractor undecoded; an unprobed check
  reported a reachability verdict it had not earned.
- Docs: `README.md`, `SECURITY.md`, `docs/source-research.md` (the request log behind the registry),
  AGPL-3.0-only licence.

### Planned

- Phase 2: adapters (`md_table`, `html_list`, `html_cards`, `html_channel`) and offline fixtures.
- Phase 3: grading, risk detection, deduplication, change tracking, publication gate.
- Phase 4: static portal.
- Phase 5: JSON/RSS/ICS feeds and atomic publication.
- Phase 6: security regression suite, quality benchmark, performance runs, CI, acceptance matrix.

## v0.0.0 — 2026-12-13

Repository initialised; no released versions yet.
