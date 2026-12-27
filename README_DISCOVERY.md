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

Discovery fetches configured RSS/Atom feeds, configured open-calls pages, and
Google News RSS queries. It saves leads to `discovered_raw.json`. Verification
checks the available source and application links and writes:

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
  multilingual Google News queries, and seven institutional pages copied from
  official-site/submission URLs already present in `data.js`. These pages are
  tagged as official-open-call candidates, but their current content was not
  reachable for validation in this environment. No hostname is allowlisted and
  no page is treated as verified until independently checked. No official
  RSS/Atom feeds have been added yet.
- HTML pages and RSS descriptions may be incomplete. Extracted dates are
  candidates, not verified deadlines; Arabic natural-language dates are not
  reliably parsed.
- Link reachability is only a transport check. A 403, timeout, redirect, or
  working link does not prove an announcement's authenticity.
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

The existing Gemini integration remains in `update.py` and is unchanged. It is
not used as source verification and is not part of this experimental discovery
workflow.
