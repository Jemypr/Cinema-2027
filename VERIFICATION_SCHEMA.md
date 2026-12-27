# Verification metadata model

Cinema-2027 keeps the state of an opportunity separate from the evidence used to verify its information.

## Opportunity status

The `opportunityStatus` field describes the current application cycle only:

- `open`: applications are open.
- `upcoming`: the next application window has a verified opening date.
- `closed`: the current cycle is closed.
- `not_announced`: the organizer has not announced the next date.
- `unknown`: the current cycle status has not been established.

The legacy `status` field is retained temporarily for compatibility with older data consumers. The website does not use it to determine the current opportunity status.

## Verification status

The record-level `verificationStatus` is one of `verified`, `partially_verified`, `unverified`, or `verification_failed`. It does not replace the opportunity status.

## Field-level evidence

Each changing or decision-critical field has a matching entry in `fieldVerification` (including the current `opportunityStatus`, deadline, opening date, deadline type, entry fee, funding/awards, eligibility, requirements, location, categories, free-entry status, half-year classification, and project stages).

Each field entry uses:

- `status`: `verified`, `partially_verified`, `unverified`, or `verification_failed`.
- `sourceUrl`: the exact source used to verify that field; null until verified.
- `verifiedAt`: ISO date of the verification; null until verified.

A field may be marked verified only when both its source URL and verification date are present. An unverified field must not carry verification evidence.

## Current dataset disposition

The 33 existing records are retained, but their current-cycle status is `unknown` and their record/field verification is `unverified`. Old fee, award, eligibility, and requirement text remains visible only as historical/reference information and is explicitly labeled as unverified for the current cycle. It must not be used as a confirmed basis for submission or payment.

Automated discovery and Gemini suggestions remain candidates. The updater resets changed/new candidates to unknown and unverified; it never promotes them to open, upcoming, or closed.
