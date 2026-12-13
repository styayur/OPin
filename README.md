# Open Opportunity Index

**Live portal:** <https://styayur.github.io/OPin> ·
**Dataset:** [`docs/data/opportunities.json`](docs/data/opportunities.json) ·
**RSS:** <https://styayur.github.io/OPin/feed.xml> ·
**Calendar:** <https://styayur.github.io/OPin/calendar.ics>

A public index of open calls — competitions, grants, hackathons, submissions — where **every field
carries the sentence it came from**. The working code name is *Opportunity Index*; product identity
lives in one file, [`crawler/brand.py`](crawler/brand.py).

An index like this usually fails in one of two ways: it guesses, or it copies. This one refuses both.
A fee the page never states is reported as *not stated*, not as free. A prize pool is not a first
prize. A page that has gone missing is *unreachable*, not cancelled. And if the extractor cannot tie a
value to a line on the page, the field stays empty and the record loses a grade — or loses its place in
the index altogether.

| As published 2026-12-13 | |
|---|---|
| Approved sources | 7 (all with a dated human policy review) |
| Records collected | 137 |
| Published | 113 — grade A 49, B 63, C 1 |
| Held back by the gate | 24, each with a recorded reason |
| Carrying a deadline this index could read | 11 |
| Open or upcoming right now | 4 |
| Offline tests | 276 |

Four open notices out of 137 collected is what an honest count looks like. Most of what these sites
publish is news, and most deadlines on the web are stated in a way that cannot be safely parsed. The
index says so rather than filling the gap.

## What it does

1. **Collect** from sources a human approved in [`sources/registry.json`](sources/registry.json). One
   entry = one host allowlist, one set of entry URLs, one adapter, one review record with a dated
   robots.txt decision.
2. **Extract** structured fields with deterministic rules — no model at runtime, ever — attaching a
   source URL, observation time and a ≤280-character excerpt to each populated field.
3. **Grade and gate** every record. Conflicting or missing proof quarantines the record instead of
   guessing at it, and the previous good snapshot stays published.
4. **Publish** a static portal plus JSON, RSS and ICS feeds, written atomically and committed to
   `docs/` so GitHub Pages serves exactly what was verified.

## Reading the output

Each record page shows three things a reader normally has to reconstruct: the **field table**, the
**quoted evidence** behind each populated field with a link back to the notice, and **what a reader
should doubt** — the risk flags raised during extraction, in plain words. The footer of the index
links to the dataset, the feeds and the [method page](docs/method.html), which lists every source,
its grade and the commands that rebuilt this snapshot.

## Quick start

```powershell
uv sync --extra dev          # or: python -m venv .venv && pip install -e ".[dev]"

opindex init                      # create data/ and the SQLite schema
opindex status                    # interpreter, egress mode, registry, database counts
opindex sources list              # what is approved, and what it is allowed to touch
opindex sources check --offline   # configuration review; sends nothing
opindex sources check --notes     # polite live probe; writes sources/policies/<id>.json
opindex net probe --source mlh    # resolve + classify hosts, fetches no page
opindex crawl                     # collect from the approved registry into the local index
opindex crawl --source mlh        # one source only
opindex export --out docs         # rebuild the portal, the feeds and the dataset
opindex validate                  # registry gate + every stored record re-parsed
python -m pytest                  # 276 tests, no network access required
```

`crawl` needs outbound HTTPS to the seven registered hosts. `export` works from whatever the local
database holds, and `tools/check_site.py` then verifies the folder that gets published. Page snapshots
stay out of git (they are third-party documents), so a fresh clone replays from its own crawl: run
`opindex crawl` once, and `scripts/capture_fixtures.py` if you want `--offline` runs afterwards.

Exit codes are stable for automation: `0` ok, `1` failure, `2` usage, `3` unsafe configuration,
`4` blocked or unavailable. The CLI is never interactive.

## Layout

| Path | Role |
|---|---|
| `crawler/security/` | the only code that touches a socket: URL rules, IP policy, guarded client |
| `crawler/models/` | Pydantic schema for sources and opportunities, including the anti-fabrication validators |
| `crawler/extraction/` | date normalisation and rule-based field extraction with evidence |
| `crawler/adapters/` | configuration-driven readers for four page shapes; none of them opens a connection |
| `crawler/record.py` | one entry plus one page body → one schema-valid record with its evidence |
| `crawler/verification/` | risk warnings, grading, duplicate merging, the publication gate |
| `crawler/pipeline.py` | per-source budgets, conditional GET, quarantining, atomic writes |
| `crawler/site.py` / `crawler/publish.py` | the static portal and the open feeds |
| `crawler/storage/` | SQLite: records, change log, quarantine, conditional-GET state, run history |
| `sources/` | the reviewed registry, the egress declaration, per-source policy notes |
| `docs/` | the published portal (GitHub Pages serves this folder) and the source research log |
| `tools/check_site.py` | CI gate over the artefact that actually gets served |
| `tests/` | `unit`, `security`, `integration` — offline by construction |

## The safety story, in one paragraph

Every request goes through one client that resolves the hostname, filters the answers against a
public-address policy, and then **dials the address it validated** — so a second DNS answer cannot
move the connection. Only `https`, only port 443, only hosts named in an approved registry entry,
TLS verification always on, environment proxies ignored, responses streamed under a byte cap, ~1
request/second/host, ≤15 requests/source/run, conditional GETs honoured, and a 401/403/451 or a
challenge page stops that source rather than triggering a workaround. Published pages are built from
escaped text only: no source HTML is ever re-inserted, no third-party script, font, image or tracker is
loaded, and the portal ships a CSP meta tag. Details — including the one documented narrowing that
applies to this workstation — are in [SECURITY.md](SECURITY.md).

## Deliberate limits

- **No runtime dependency on any AI model.** Extraction is rules plus evidence; ambiguity becomes
  `unknown`, never a guess.
- **No new crawl targets discovered at run time.** Links are read to resolve detail pages on the same
  approved host; a page's suggestion is not an authorisation.
- **Sources that need JS rendering or sit behind a WAF challenge are marked unsupported,** not bypassed.
  Seven sources qualified; nine did not — see [docs/source-research.md](docs/source-research.md).
- **Static by design.** No server, no accounts, no comments, no ads, no tracking, no third-party
  assets, no cookies.
- **GitHub Pages cannot set the response headers this site would prefer.** CSP, `Referrer-Policy` and
  the rest are emitted as `<meta>` tags in the HTML, which is weaker than a real header; the limitation
  is stated in `docs/data/status.json` and on the method page instead of being papered over.
- **The registry is small and hand-reviewed.** Seven sources is a starting set chosen so each one's
  permission to be read could be checked by a person. Growing it is a review task, not a config task.

## Contributing

Add a source by adding a registry entry with its hosts, entry URLs, detail path prefixes, adapter
configuration and a `policy_review` block that records who checked robots.txt, when, and what they
found — then run `opindex sources check --notes`. `opindex validate` fails on any enabled source that
lacks approval, and the publication gate fails any record whose claims are not backed by evidence.

## Licence

AGPL-3.0-only for the code. Individual records link to and quote their sources; the underlying notices
remain the property of whoever published them. See [LICENSE](LICENSE).
