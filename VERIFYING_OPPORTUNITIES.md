# Human verification checklist

Automated discovery and `verify.py` only create leads and preliminary checks.
They do not publish opportunities. Review every candidate against the
organization's own current announcement before considering it for the website.

## Source hierarchy and published status

Use an official festival, funding organization, application portal, or organizer
announcement as final evidence. Trusted industry submission platforms may
corroborate details, but aggregators, news search, social reposts, and Gemini
output are discovery clues only. Record the specific announcement or
application URL in `verificationSource`; a working URL does not establish
ownership, eligibility, or current status.

The site uses `open`, `upcoming`, `closed`, `not_announced`, and `under_review`.
`opens` is a confirmed opening date; `deadline` is a confirmed closing date.
Keep the original timezone/wording in the notes. `deadlineType` is one of
`fixed`, `rolling`, `multiple`, `not_announced`, or `unknown`. Do not infer
closure only from a passed date or assume a local midnight. A closed record
retains its historically verified deadline and remains visible with the label
«مغلق بالفعل». For an unannounced cycle, leave `opens` and `deadline` empty and
use `not_announced` only when recurrence and lack of a new call are established.
Use `under_review` for inaccessible, conflicting, or unconfirmed records; it is
not an open status.

`lastVerified` is the date an actual source review was completed, not a data
edit date. If a source could not be checked, leave it null and explain the
limitation in `verificationNotes`. Do not fill verification metadata with
assumptions.

For each opportunity, record the evidence and reviewer details in the
candidate's `human_review` object:

- [ ] **Official source:** confirm the announcement is on the organizer's
  official website. Record `official_source_url`; do not use Google News,
  aggregators, or social reposts as proof.
- [ ] **Current cycle:** confirm the announcement names the current edition or
  application cycle, not an old call.
- [ ] **Deadline:** record the deadline as `YYYY-MM-DD` only when stated by the
  official source. Preserve its original timezone or wording in your review
  notes if relevant.
- [ ] **Egyptian eligibility:** confirm the official terms explicitly allow
  applicants or projects from Egypt. Do not infer eligibility from an
  international label.
- [ ] **Opportunity type:** identify whether this is a festival, production
  grant, development call, co-production market, post-production support,
  student-film opportunity, residency, or training program.
- [ ] **Fees:** record the application fee, including whether it varies by
  category or submission period.
- [ ] **Application link:** verify the exact official submission page.
- [ ] **Open status:** confirm the current application window is open.
- [ ] **Verification record:** record reviewer name/identifier and the UTC
  review timestamp (`reviewer`, `reviewed_at`).

Only a completed human review can allow the `confirmed` status. A reachable URL,
an extracted date, an allowlisted domain, or a Gemini result is not sufficient
on its own. Missing, conflicting, inaccessible, or unclear information stays
`needs_human_verification`. A confirmed ineligibility, closed call, or expired
official deadline can be marked `rejected`.

`data_integrity.py` checks status/date/verification consistency without
automatically changing statuses. A passed deadline is a review warning, never
an automatic closure rule. Run the offline suite with
`python3.12 -m unittest discover -s tests -v`. The discovery engine saves raw
leads separately; only a completed human review and a separately reviewed site
change may change the public dataset.

The automatic updater uses the same public-IP-pinned and redirect-checked HTTP
transport as discovery and verification. It accepts only HTTP(S) on ports
80/443 for external content. Gemini uses a fixed API endpoint and redirects
are refused. AI suggestions remain under review and cannot set a public
opportunity to open.

`confirmed` is an internal triage state; it is **not permission to publish**.
The existing `data.js` must only be changed through a separate, reviewed pull
request after explicit approval.

Example of the human-only fields required for confirmation (replace with
evidence from the official call; do not copy placeholder values):

```json
{
  "human_review": {
    "official_source_url": "https://official.example/current-call",
    "source_official": true,
    "current_cycle": true,
    "application_url": "https://official.example/apply",
    "application_open": true,
    "deadline": "2027-03-31",
    "egypt_eligible": true,
    "opportunity_type": "production_grant",
    "entry_fee": "No fee",
    "reviewer": "reviewer identifier",
    "reviewed_at": "2026-12-27T08:00:00Z"
  }
}
```
