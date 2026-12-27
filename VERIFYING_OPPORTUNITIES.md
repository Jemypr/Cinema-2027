# Human verification checklist

Automated discovery and `verify.py` only create leads and preliminary checks.
They do not publish opportunities. Review every candidate against the
organization's own current announcement before considering it for the website.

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
