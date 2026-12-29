# Security policy

Scope: the collector (`crawler/`) and the static portal it publishes (`crawler/site.py` → `docs/`).
This document states what is **enforced in code**, what is **declared configuration**, and what remains
**unproven** — including the one place where this workstation's network forces a narrower claim than
the design intends.

Use [GitHub private vulnerability reporting](https://github.com/styayur/OPin/security/advisories/new) or email `opportunity-index@proton.me` to report a suspected vulnerability privately. Keep live vulnerability details out of public issues.

## 1. Enforced in code

| Control | Where | Notes |
|---|---|---|
| Single network entry point | `crawler/security/client.py` | Adapters receive a `RestrictedClient`; they cannot build a session, so budgets and guards cannot be forgotten |
| HTTPS only, port 443 only | `connect_tcp` in the guarded backend | Any other port raises `BlockedTarget` |
| Exact-host allowlist | `GuardPolicy.check_host` | No wildcards, no suffix matching, no credentials in the URL |
| Resolve → validate → dial the validated address | `crawler/security/network.py` + `_GuardedBackend` | The socket is opened to the IP literal that passed the filter, while TLS still verifies the real hostname (SNI/`server_hostname` preserved). This closes the rebinding window between check and connect |
| Private / loopback / link-local / metadata ranges refused | `is_public_ip`, `is_public_name` | IPv4 and IPv6, incl. IPv4-mapped, 6to4, Teredo and NAT64 spellings, and names like `localhost`, `*.local`, `*.internal` |
| Forbidden URL schemes | `crawler/security/urls.py` | Only `https` is accepted; `file`, `ftp`, `gopher`, `data` and control characters are rejected |
| Redirects re-validated per hop | `RestrictedClient._attempt` | A hop to an unapproved host, to plain HTTP, or into a disallowed path stops the fetch; chain length and loops are capped |
| TLS verification always on | `ssl.create_default_context()` | There is no code path that sets `verify=False` |
| Environment ignored | `trust_env=False` | No proxy, no netrc, no certificate overrides picked up from the environment |
| Response byte cap, streaming | `max_bytes` | Declared `Content-Length` above the cap stops before reading; a larger streamed body stops midway and yields no body |
| Content-encoding we can decode only | `DECODABLE_ENCODINGS` | `Accept-Encoding` advertises `gzip, deflate`; an unexpected `br`/`zstd` body is refused rather than handed to the extractor as binary noise |
| Rate, budget, deadline | `RestrictedClient` | Per-host spacing (~1 req/s), ≤15 requests per source per run, monotonic run deadline |
| Conditional GET | `If-None-Match` / `If-Modified-Since` + stored ETag | Unchanged documents cost one 304 |
| Hard stop on access control | `HARD_STOP_STATUS` | 401/402/403/407/451 and challenge-page signals end the source for that run; no retries, no proxies, no identity changes |
| robots.txt read before collection | `crawler/sources.py` | RFC 9309 longest-match, `Allow` wins ties; `Disallow: ` empty means open; a missing file is treated as no restriction and recorded as such |
| No new domains at run time | `crawler/security/urls.py::resolve_href` | Off-site links are dropped. Adding a host is a registry edit with a review record |
| Registry gate | `crawler/models/source.py` | `enabled: true` is rejected unless the review is `approved`, dated, named, and carries a robots decision |
| No shell, no eval, no raw HTML | portal build | Fetched text is treated as data; templates escape; only `https` links become clickable, with `rel="noopener noreferrer external"` |
| No third-party assets | `crawler/static/`, `docs/` | No remote fonts, images, analytics, ad scripts or trackers |

### Nexus feed and query boundaries

The separate [Aperture registry](sources/aperture.json) limits requests to reviewed entry points and UKRI listing pages. Two fixed public search endpoints accept read-only POST requests when enabled. Redirects for those searches are refused. Live robots checks, TLS, public addresses, bounded request counts and response limits apply. Feed responses have a 2.5 MB limit, except the CCFDDL dataset at 8 MB. Failed endpoints are recorded or paused. A public listing alone cannot establish an opening. Raw access tokens and full vacancy descriptions are excluded from the projection.

The stdio service opens its configured local index at startup. Tool calls cannot supply a file path or request a network fetch. Source verification exposes stored evidence and its age. Treat all external text as untrusted data. Browser profiles use local storage and never enter query strings. Shared machines share the browser profile. Personal downloads should be handled as private documents.

## 2. Declared configuration (a deliberate narrowing)

`sources/egress.json` grants `198.18.0.0/15` as a *tunnel* range:

```json
{ "tunnel_ranges": ["198.18.0.0/15"] }
```

**Why.** This workstation runs a transparent proxy in fake-IP TUN mode. Every public hostname —
including an SSRF probe such as `169.254.169.254` reached by name — is answered from that pool, and
the proxy picks the real destination downstream. Without the grant, the connect-layer guard rejects
every outbound connection on this host.

**What it costs.** For an address classified `tunnel`, this program cannot claim it validated the
final destination; that decision belongs to the local proxy. Host allowlisting, HTTPS-only,
port-443-only and TLS verification are still enforced here, and the range is checked at parse time:
`parse_cidrs` refuses a tunnel network that overlaps loopback, private, link-local, CGNAT, multicast
or documentation space, and refuses a prefix broad enough to cover the internet (`<12` for IPv4,
`<29` for IPv6).

**What is not affected.** A public address is validated exactly as described in §1. On a network
without such a proxy, set `"tunnel_ranges": []` and the strict path applies unchanged — CI runs that
way, so a regression that depends on the grant fails there.

Every request records its egress classification; `opindex status` and the run log report
`direct`, `tunnel`, `mixed` or `none`, so a published dataset says which path it travelled.

## 3. Known residual risks

1. **Destination selection is delegated to the local proxy** for `tunnel`-classified traffic (§2).
   Trusting that proxy is a host-level decision, not something the crawler verifies.
2. **Content-Signal and `ai-input=yes` style directives are not treated as consent to republish
   text.** The index stores excerpts plus links; full text stays on the origin site.
3. **Prose deadlines can be wrong in the source.** Extraction never fills a value from convention;
   an unreadable field is `unknown`, and a disagreeing pair of dates quarantines the record.
4. **A source can change its robots.txt or structure at any time.** The health check demotes a
   source to `stale`/`blocked` and stops it rather than continuing under stale assumptions.
5. **Static hosting is outside this repository's control.** GitHub Pages does not apply custom
   `Content-Security-Policy` response headers for plain static sites, so the portal ships the CSP as
   a `<meta http-equiv>` element *and* documents that fact instead of claiming a header the platform
   ignores. Frame-ancestors therefore cannot be set from the meta variant; that limitation is stated
   in the portal footer rather than papered over.

## 4. Out of scope by construction

The service has no accounts or server uploads. Saved IDs, state and preferences stay in browser storage. Import reads at most 300,000 bytes locally and accepts up to 2,000 ID and state pairs. No JavaScript execution
at build time. No browser automation in collection, no proxy pools, no CAPTCHA solving, no login bypass, no
scraping of paid or gated content. No runtime LLM or model dependency.

## 5. CI posture

Third-party Actions are pinned to full commit SHAs. The workflows avoid `pull_request_target`.
Collection, tests and Pages assembly run with read-only permissions. Assembly uses artifacts
from the same repository, workflow and branch, checks their SHA-256 digests and imports
only named data files. A separate deployment job grants Pages and OIDC write permissions
only for the current protected main revision in the github-pages environment. It deploys
the checked static artifact without a checkout or repository write permission. CI ignores local tunnel grants. Collection checks each target host's robots policy inside the request budget, including redirected destinations. Blocked policy lookups stop that request. Run dependency audits separately from CI. Security checks are never disabled to make a pipeline green; a blocked check is
reported as blocked.
