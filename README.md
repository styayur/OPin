# Open Opportunity Index

**Working code name.** Product identity lives in one file, [`crawler/brand.py`](crawler/brand.py), so
renaming means editing that file and regenerating `web/src/brand.json` — no adapter, template or
data value carries the name.

Public calls, competitions and funding announcements collected from a reviewed list of official
sources, normalised into one schema, and published as a static portal plus open feeds — **with the
evidence attached to every field**. The index links to the organiser instead of mirroring them, and
it never invents a value it could not read.

Status: **v0.1.0 “Genesis”, under construction.** Phase 1 (foundation: security layer, schema,
storage, extraction rules, CLI, source registry) is complete and covered by
`243 offline tests`. Collection adapters, the portal and the feeds land in Phases 2–5.

## What it does

1. **Collect** from sources that a human approved in [`sources/registry.json`](sources/registry.json).
   One entry = one host allowlist, one entry URL set, one adapter, one review record.
2. **Extract** structured fields with deterministic rules — no model at runtime, ever — and attach a
   source URL, timestamp and ≤280-character excerpt to each populated field.
3. **Grade and gate** each record. A record with conflicting or missing proof is quarantined instead
   of guessed; publication is atomic, so a failed run leaves the last good snapshot standing.
4. **Publish** a static site (no accounts, no tracking, no third-party assets) plus JSON, RSS and
   ICS feeds that subscribers can consume without trusting the portal.

## Quick start

```powershell
uv venv .venv                     # or: python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

opindex init                      # create data/ and the SQLite schema
opindex status                    # interpreter, egress mode, registry, database counts
opindex sources list              # what is approved, and what it is allowed to touch
opindex sources check --offline   # configuration review, sends nothing
opindex sources check --notes     # polite live probe; writes sources/policies/<id>.json
opindex net probe --source mlh    # resolve + classify hosts, fetches no page
opindex validate                  # registry gate + every stored record re-parsed
python -m pytest                  # the whole suite runs with no network access
```

Exit codes are stable for automation: `0` ok, `1` failure, `2` usage, `3` unsafe configuration,
`4` blocked or unavailable. The CLI is never interactive.

## Layout

| Path | Role |
|---|---|
| `crawler/security/` | the only code that touches a socket: URL rules, IP policy, guarded client |
| `crawler/models/` | Pydantic schema for sources and opportunities, including the anti-fabrication validators |
| `crawler/extraction/` | date normalisation and rule-based field extraction with evidence |
| `crawler/storage/` | SQLite: records, change log, quarantine, conditional-GET state, run history |
| `crawler/sources.py` | registry loading, robots.txt review, pre-flight checks |
| `crawler/cli.py` | `opindex` command surface |
| `sources/` | the reviewed registry, egress declaration, per-source policy notes |
| `docs/` | source research log and (later) the acceptance matrix |
| `data/` | private database and page snapshots, public export — all gitignored |
| `tests/` | `unit`, `security`, `integration` — offline by construction |

## The safety story, in one paragraph

Every request goes through one client that resolves the hostname, filters the answers against a
public-address policy, and then **dials the address it validated** — so a second DNS answer cannot
move the connection. Only `https`, only port 443, only hosts named in an approved registry entry,
TLS verification always on, environment proxies ignored, responses streamed under a byte cap, ~1
request/second/host, ≤15 requests/source/run, conditional GETs honoured, and a 401/403/451 or a
challenge page stops that source rather than triggering a workaround. Details, including the one
documented narrowing that applies to this workstation, are in [SECURITY.md](SECURITY.md).

## Deliberate limits

- **No runtime dependency on any AI model.** Extraction is rules plus evidence; ambiguity becomes
  `unknown`, never a guess.
- **No new crawl targets discovered at run time.** Links are read to resolve detail pages on the
  same approved host; a page's suggestion is not an authorisation.
- **Sources that need JS rendering or sit behind a WAF challenge are marked unsupported,** not
  bypassed. Seven sources qualified; nine did not — see [docs/source-research.md](docs/source-research.md).
- **Static by design.** No server, no accounts, no comments, no ads, no third-party images or fonts.

## Licence

AGPL-3.0-only. See [LICENSE](LICENSE).
