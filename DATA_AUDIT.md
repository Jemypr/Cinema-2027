# Opportunity data audit — 2026-12-27

## Outcome and limits

The dataset contains 33 records. Live access could not be established: direct
checks of the MAFF, DFI, Hot Docs, ASFF, AFAC, and Red Sea Fund pages failed at
DNS resolution. The other records were not individually fetched. No current
official deadline, opening date, eligibility, fee, or application status is
claimed as freshly verified by this audit.

To avoid presenting stale or inferred dates as current, all 33 records are
retained with `status: "under_review"`, `deadline: null`, no `opens` date,
`deadlineType: "unknown"`, and null verification source/review date. Each
record's notes retain its former status and deadline, explicitly marked
unverified; prior event dates embedded in location descriptions were also
moved to those notes. Existing `url` and `officialSite` values are preserved as
unverified candidate links, not proof of official ownership. No opportunity
was deleted, closed solely because time passed, promoted to confirmed, or
published from discovery output.

## Unresolved records

The “previous deadline” column is historical data from the former dataset, not
a current or confirmed deadline. Every row remains under review until an
official source is reachable and its current cycle, status, dates, eligibility,
and fees are checked.

| ID | Opportunity | Previous deadline (unverified) |
| --- | --- | --- |
| `maff-fest` | Malmö Arab Film Festival (MAFF) 2027 | 2026-12-30 |
| `asff` | Alexandria Short Film Festival (ASFF) | 2027-01-15 |
| `cannes-cinef` | Cannes La Cinef | 2027-02-15 |
| `ismailia` | Ismailia International Film Festival | 2027-02-28 |
| `alternativa` | Alternativa Film Festival | 2027-03-01 |
| `aswan` | Aswan International Women Film Festival | 2026-12-20 |
| `dfi-spring` | Doha Film Institute Spring grants | 2027-01-06 |
| `maff-fund` | MAFF Short Development Fund | 2027-01-15 |
| `idfa-europe` | IDFA Bertha Fund — IBF Europe | 2027-01-15 |
| `idfa-classic` | IDFA Bertha Fund — IBF Classic | 2027-02-10 |
| `redsea-fund` | Red Sea Fund | 2027-01-27 |
| `afac-doc` | AFAC documentary and fiction grants | 2027-03-19 |
| `medfest-egypt` | Medfest Egypt | 2027-02-28 |
| `mawred-grants` | Culture Resource production grants | 2026-10-19 |
| `cinegouna` | CineGouna Funding & Emerge | 2027-06-30 |
| `hotdocs-2027` | Hot Docs 2027 | 2027-01-04 |
| `aanm-aff` | Arab Film Festival — Arab American National Museum | 2027-01-10 |
| `krakow` | Krakow Film Festival | 2027-01-31 |
| `palmsprings` | Palm Springs ShortFest | 2027-02-07 |
| `amman` | Amman International Film Festival | 2027-03-06 |
| `locarno-pardi` | Locarno Pardi di Domani | 2027-04-22 |
| `sharjah-sfp` | Sharjah Short Film Production Grant | 2027-05-28 |
| `oberhausen-2027` | Oberhausen Short Film Festival | 2027-01-18 |
| `wcf-berlinale` | Berlinale World Cinema Fund | 2027-02-09 |
| `annecy-2027` | Annecy International Animation Film Festival | 2027-02-15 |
| `hbf-iffr` | Hubert Bals Fund / IFFR | 2027-04-02 |
| `sundance-doc-fund` | Sundance Documentary Fund | 2027-06-01 |
| `hurghada-2027` | Hurghada Youth Film Festival | 2027-07-15 |
| `ciff-2027` | Cairo International Film Festival / Cairo Industry Days | 2027-08-01 |
| `marrakech-atlas` | Atlas Workshops | 2027-08-31 |
| `lafabrique-cinema` | La Fabrique Cinéma | 2027-09-29 |
| `carthage-jcc` | Carthage Film Festival / Takmil | 2027-09-22 |
| `cairo-shorts` | Cairo International Short Film Festival | 2027-10-15 |

## Counts

| Status | Count |
| --- | ---: |
| Open | 0 |
| Upcoming | 0 |
| Closed | 0 |
| Not announced | 0 |
| Under review | 33 |

These are audit dispositions, not findings that all programmes are inactive.
Records can move to another status only after evidence meets the policy in
[`VERIFYING_OPPORTUNITIES.md`](VERIFYING_OPPORTUNITIES.md).

## Reported discrepancies awaiting a live source check

The following earlier leads are retained as questions, not adopted as facts:

- **MAFF 2027:** the dataset had 2026-12-30; a prior review reported 2026-12-08
  on the official page. Neither date could be rechecked here.
- **DFI Spring 2027:** 2027-01-06 at 17:00 GMT+3 was previously reported but
  could not be rechecked.
- **Hot Docs 2027:** 2027-01-04 and the submission-fee details remain
  unverified.
- **ASFF:** 2027-01-15 was not established from the official application
  platform during this audit.
- **AFAC:** the dataset had 2027-03-19; a prior review reported an
  April 15 opening for a documentary cycle. Programme and date remain
  unverified.
- **Red Sea Fund:** 2027-01-27 is not confirmed for the 2027 call.
- **CineGouna:** the saved 2027 date may relate to a previous edition; not
  checked.
- **Sundance Documentary Fund:** the saved 2027-06-01 deadline is not
  confirmed; no date is currently displayed.
- **World Cinema Fund:** 2027-02-09 may be an opening date rather than a
  deadline; the date is not currently displayed.
- **Sharjah Short Film Production Grant:** the saved page is for SFP9 while
  the record named SFP10; the 2027 deadline is not confirmed.
- **Hubert Bals Fund:** the saved April 2 date may belong to an earlier cycle;
  not checked.
- **La Fabrique Cinéma:** a prior review reported that the 2027 call closed
  after reaching its application limit; this could not be rechecked here.

These entries, along with the other 21 records above, remain unresolved.
