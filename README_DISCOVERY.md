# Cinema-2027 discovery engine (experimental)

The discovery engine runs separately from the published website. It does not
edit `data.js`, `index.html`, or the existing update workflow, and it never
publishes discoveries. Every result requires human review before it can be
considered for a website change.

## Run locally

Requires Python 3.10 or newer and only the Python standard library:

```sh
python3 discover.py
python3 verify.py
python3 -m unittest discover -s tests -v
```

`safe_http.py` is the shared guarded transport used by both discovery and
verification. It restricts requests to HTTP/HTTPS on ports 80/443, resolves and
pins public IPs, blocks local/private/link-local/reserved destinations, and
revalidates redirect targets before connecting. HTTPS uses the standard TLS
certificate and hostname verification.

Discovery fetches configured RSS/Atom feeds, configured open-calls pages, and
Google News RSS queries through that shared transport. It saves leads to
`discovered_raw.json`. Verification checks the available source and application
links and writes:

- `verification_report.json`: all candidates, preliminary status, link checks,
  date candidates, and source failures.
- `pending.json`: candidates requiring human review.

All generated result files are ignored by Git and are uploaded as workflow
artifacts when the workflow is active. The report distinguishes
`confirmed`, `needs_human_verification`, and `rejected`. A raw discovery is
never automatically confirmed. Only a human-completed `human_review` record
can meet the confirmation criteria described in
[`VERIFYING_OPPORTUNITIES.md`](VERIFYING_OPPORTUNITIES.md); confirmation still
does not publish or update the website.

For a network-free smoke run with an existing raw file, use:

```sh
python3 verify.py --offline
```

## Add a source

Edit `search_sources.json` and add a feed or open-calls page to the relevant
category. These examples are templates, not real source URLs:

```json
{
  "name": "Organization call feed",
  "url": "https://example.org/feed.xml",
  "language": "en",
  "kind": "official_rss"
}
```

```json
{
  "name": "Organization open calls",
  "url": "https://example.org/open-calls",
  "language": "en",
  "kind": "official_open_calls",
  "keywords": ["film", "grant", "residency"]
}
```

Configured official sources are still not trusted automatically. Add an
organization hostname to the category's `official_domains` only after checking
that it belongs to the institution. This allowlist proves domain provenance
for preliminary checks; it does not establish that a specific call is current,
open, or eligible to Egyptian applicants. Leave an unverified domain out of
the allowlist. Google News is always marked `discovery_only`.

## Scope and limitations

- Google News RSS is a discovery aid, not an official source. Search coverage
  and RSS availability are not guaranteed.
- The source catalog includes eight film-opportunity categories, 24
  multilingual Google News queries, and seven candidate links already present
  in `data.js`. Two are submission-page candidates (MAFF, Alexandria), one is a
  fund overview (IDFA), one is a general institute homepage (Doha), two are
  program/deadline information pages (Atlas Workshops, Hubert Bals Fund), and
  one is competition rules (La Cinef). IDFA, Doha, and Atlas are disabled
  because they are not current open-call pages. Four more specific pages remain
  candidate inputs with required title keyword groups. None of the seven
  destinations was reachable for live verification in this environment, so
  none is described as verified, and no hostname is allowlisted. No official
  RSS/Atom feeds have been added yet.

  | Configured URL | Reviewed purpose | Collection status |
  | --- | --- | --- |
  | `maffswe.com/submit/` | Candidate film-submission page | Enabled; title must match a submission term and film/festival term |
  | `alex-sff.com/film-submission/` | Candidate festival-submission page | Enabled; same grouped title filter |
  | `professionals.idfa.nl/.../about-the-idfa-bertha-fund/` | Fund overview, not a confirmed current call | Disabled |
  | `dohafilm.com/en/` | Institute homepage, not an open-call page | Disabled |
  | `atlasateliers.marrakech-festival.com/` | Program homepage, not a confirmed current call | Disabled |
  | `iffr.com/en/hubert-bals-fund/hbf-practical-info-deadlines` | Fund deadlines/information page, not necessarily an open call | Enabled; title must match deadline and fund/application terms |
  | `festival-cannes.com/.../la-cinef-rules-and-regulations/` | Competition-rules/submission candidate, not proof a call is open | Enabled; title must match La Cinef and film/student/submit terms |

  The configured locations and institution names are candidates inherited from
  the current data file; this review did not establish domain ownership or live
  availability. All seven were untestable from the current environment because
  outbound DNS resolution failed. Treat workflow results as the first actual
  network observations, not as advance validation.
- HTML pages and RSS descriptions may be incomplete. Extracted dates are
  candidates, not verified deadlines; Arabic natural-language dates are not
  reliably parsed.
- Link reachability is only a transport check. A 403, timeout, redirect, or
  working link does not prove an announcement's authenticity.
- Verification resolves each hostname and connects to one of those exact
  public IP addresses, rejecting private, loopback, link-local, reserved, and
  non-global addresses. Redirect targets are independently resolved and checked
  before a new connection; only HTTP/HTTPS on ports 80/443 are allowed. This
  intentionally skips private institutional portals and unusual ports.
- Egyptian eligibility and application status require explicit evidence and
  human review. The engine does not call Gemini or need `GEMINI_API_KEY`.
- RSS/Atom parse and network failures are recorded per source so other sources
  can still be processed. If every source fails, discovery exits nonzero after
  saving the failure report.
- GitHub scheduled workflows run only when the workflow exists on the
  repository's default branch. This workflow is deliberately confined to
  `discovery-engine`; its daily schedule cannot activate until an approved
  merge makes the workflow available on the default branch. Manual runs and
  artifacts likewise depend on GitHub Actions being enabled and the workflow
  being available. The job has read-only repository permissions and never
  creates commits, pull requests, or website updates.
- The repository's default branch does not yet contain these workflow files.
  GitHub may therefore not start a `pull_request` workflow until the CI workflow
  is present on the default branch. A push to `discovery-engine` is configured
  to run read-only tests and the live source attempt; the dedicated CI workflow
  also targets PR events.

The existing Gemini integration remains in `update.py`, separate from this
experimental discovery workflow. External pages and candidate URLs are fetched
only through `safe_http.py`; the Gemini API call uses a fixed Google endpoint
with redirects disabled. Gemini suggestions are not source verification:
proposed dates and new records remain `under_review` with no current deadline
until a human checks the official announcement.

The published dataset records a status, `deadlineType`, `lastVerified`,
`verificationSource`, and `verificationNotes`. Do not promote a discovery lead
or a Gemini proposal directly to `open` or `confirmed`. For the current
record-by-record audit limitation and unresolved records, see
[`DATA_AUDIT.md`](DATA_AUDIT.md).
