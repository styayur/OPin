# Open Opportunity Index

**Live portal:** <https://styayur.github.io/OPin> ·
**Dataset:** [`docs/data/opportunities.json`](docs/data/opportunities.json) ·
**RSS:** <https://styayur.github.io/OPin/feed.xml> ·
**Calendar:** <https://styayur.github.io/OPin/calendar.ics>

[简体中文](README.zh-CN.md)

Find competitions, grants, hackathons and calls for submissions. Follow the source link beside each extracted field to check its wording. An unstated fee is unknown. A prize pool may cover several awards. Verify deadlines with the organizer.

## Empiria · v0.10.1

[Design and data guide](DISCOVERY.md#empiria-v0101) · [Change history](CHANGELOG.md) · [Stable releases](https://github.com/styayur/OPin/releases/latest) · [OpenAPI](docs/api/v1/openapi.json) · [Source health](docs/api/v1/health.json) · [Coverage](docs/api/v1/metrics.json)

Select **Actionable** to see verified openings with at least one checkable requirement supported by current official evidence. Narrow the results to individual applications, undergraduate paths, costs, funding or materials. Check availability on the linked official page or form. See [evidence coverage](docs/api/v1/actionability.json) and [OCB v2 validation](benchmarks/ocb/v2/METHOD.md).

Find confirmed openings, leads awaiting verification and past editions. Filter by subject, applicant or support, keep unknown conditions in view and compare up to three records. Check dates, restrictions, costs, funding and the official evidence in the details. A match covers only the documented requirements tested. Individual programmes can have additional conditions.

Optional profile fields, bookmarks, saved searches and the application timeline stay in your browser. You can export or delete your profile. **Copy link** shares only the public record ID. **Searches & export** downloads filtered snapshots. The [classic view](docs/classic.html) and [Horizon data](docs/data/opportunities.json) remain available.

The [v0.10.1 tag](https://github.com/styayur/OPin/releases/tag/v0.10.1) identifies the fixed snapshot when published. The [live index](https://styayur.github.io/OPin/api/v1/index.json), [RSS](https://styayur.github.io/OPin/api/v1/feed.xml) and [calendar](https://styayur.github.io/OPin/api/v1/calendar.ics) roll forward independently. Check observation and expiry times. Development branches can contain changes beyond the latest release.

Run `uv sync --locked --extra dev` and `uv run opindex search --flag actionable --flag individual --limit 5` at the repository root. Use `uv run opindex mcp` for read-only stdio access. Pages serves static files. See [semantic data](docs/api/v1/semantics-schema.json), [OCB v1](benchmarks/ocb/METHOD.md) and [scheduled refresh and recovery](DISCOVERY.md#生产刷新与恢复). The Python test suite also needs Node.js for browser rule comparisons.

## Classic pipeline

1. **Collect** from reviewed sources in [`sources/registry.json`](sources/registry.json). The [feed registry](sources/aperture.json) covers structured imports. A classic
   entry has one host allowlist, one set of entry URLs, one adapter, one review record with a dated
   robots.txt decision.
2. **Extract** structured fields with deterministic rules — no model at runtime, ever — attaching a
   source URL, observation time and a bounded excerpt to each populated field.
3. **Grade and gate** every record. Conflicting or missing proof quarantines the record instead of
   guessing at it, and the previous good snapshot stays published.
4. **Publish** a static portal plus JSON, RSS and ICS feeds, written atomically and committed to
   `docs/` as the checked starting point for the rolling GitHub Pages deployment.

## Reading the output

Classic record pages show extracted fields, retained evidence, source links and risk flags. The [method page](docs/method.html) reports the status of classic sources. The **About OPin** panel covers the current index and issues with additional sources.

## Quick start

```powershell
uv sync --extra dev
. .venv\Scripts\Activate.ps1          # or: python -m venv .venv && pip install -e ".[dev]"

opindex init                      # create data/ and the SQLite schema
opindex status                    # interpreter, egress mode, registry, database counts
opindex sources list              # what is approved, and what it is allowed to touch
opindex sources check --offline   # configuration review; sends nothing
opindex sources check --notes     # polite live probe; writes sources/policies/<id>.json
opindex net probe --source mlh    # resolve + classify hosts, fetches no page
opindex crawl                     # collect from the approved registry into the local index
opindex crawl --source mlh        # one source only
opindex export --out dist/preview # build a separate classic portal
opindex validate                  # registry gate + every stored record re-parsed
python -m pytest                  # no network access required
```

`crawl` needs outbound HTTPS to registered hosts. `export` requires a nonempty database built with the current rules, and `tools/check_site.py` then verifies the folder that gets published. Page snapshots
stay out of git (they are third-party documents), so a fresh clone replays from its own crawl: run
`opindex crawl` once, and `scripts/capture_fixtures.py` if you want `--offline` runs afterwards.

Exit codes are stable for automation: `0` ok, `1` failure, `2` usage, `3` unsafe configuration,
`4` blocked or unavailable. The CLI is never interactive.

## Network and publishing safeguards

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
  See the current screen and earlier reviews — see [docs/source-research.md](docs/source-research.md).
- **Static by design.** No server, no accounts, no comments, no ads, no tracking, no third-party
  assets, no cookies.
- **GitHub Pages cannot set the response headers this site would prefer.** CSP, `Referrer-Policy` and
  the rest are emitted as `<meta>` tags in the HTML, which is weaker than a real header; the limitation
  is stated in `docs/data/status.json` and on the method page instead of being papered over.
- **Source review.** The registry identifies the reviewer for each source. Five new entries carry
  automated reviews. Each collection enforces the allowed paths, request budget and robots policy.

## Contributing

Add a source by adding a registry entry with its hosts, entry URLs, detail path prefixes, adapter
configuration and a `policy_review` block that records who checked robots.txt, when, and what they
found — then run `opindex sources check --notes`. `opindex validate` fails on any enabled source that
lacks approval, and the publication gate fails any record whose claims are not backed by evidence.

## Public records

The portal builds a short summary from the source ID, categories and precise deadline dates. It omits copied summaries, copyright paragraphs and their evidence, and removes excerpts used for category, fee and prize extraction. Consult the linked notice for the full conditions. The local database retains the original observations. Eligibility notes and the evidence required to check reviewed fields, opening claims and dates remain source material. Do not treat the resulting dataset as a freely licensed corpus.

## Licence

AGPL-3.0-only for the code. Individual records link to and quote their sources; the underlying notices
remain the property of whoever published them. See [LICENSE](LICENSE). The dataset uses NOASSERTION for its license field. Check source.canonical_url and verification.field_evidence for each notice. Link to the publisher where redistribution rights are uncertain. Do not republish unverified extracts as an open corpus.
