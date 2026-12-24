# F2: draft evaluation set (NOT SEALED)

Status: draft for owner review, built 2026-12-21. **No model has been run on any F2 ticket.** Nothing is sealed:
there is no `.sha256` and F2 is not in the runner's `SETS`.

Files:

| File | What |
|---|---|
| `data/f2_draft.yaml` | 40 tickets (same fields as H2/F1, plus `shape` and `language`) |
| `scripts/f2_inject.py` | 23 new scenario classes; adapter for 17 reused `scripts/inject_faults.py` scenarios |
| `scripts/f2_check.py` | live inject → verify → reset → baseline check, per scenario, N passes (no LLM) |
| `tests/test_f2_draft.py` | offline: schema, counts, scenario rules, leak check |

All people, companies, products and documents are Odoo demo data (fictional). No real client is named.

## Why F2

H2 (20) and F1 (12) are small, and together they have only 5 decoys and 10 healthy tickets.
F2 adds 40 independent scenarios (one ticket each): 20 fault, 12 healthy, 8 decoy, each with a language label.

## Rules followed

- **One scenario per ticket.** No scenario is used twice, and none is an H2 class, an F1 scenario, dev 1-5 (or 1b),
  or on F1's exclusion list. `tests/test_f2_draft.py` checks this.
- **Reused scenarios keep their answer key unchanged.** This covers expected verdict, cause, fix and score_keywords,
  copied from `data/faults.yaml`, `heldout.yaml` and `heldout_modules.yaml`; only the ticket text is new (as in F1).
- **New classes** use the `Ctx` of `scripts/hard_set_inject.py` (imported, not changed). It records everything
  created or changed and undoes exactly that.
  - Their state files live outside the repo: `$F2_STATE_DIR`, else `<system temp>/tashkhees_f2/`.
  - A healthy class breaks nothing: it only creates the normal situation the ticket describes.
- **Decoys:** the ticket or the data carries a plausible wrong clue (a new tax, a changed payment term, another
  customer's order, low stock, an edited cost, an edited address, a 45-day template). The true cause is a different
  record.
- **Keywords** come from the root cause only, short and lowercase, never from any model output.
- **Leak rule:** no ticket's title + body contains its whole key, so at least one keyword group is absent. The test
  uses the scorer's own matching (`eval.scoring._missing`).
- **Scenario ids are namespaced:** `inject_faults:<key>` or `f2:<class>`. The plain name "H2" is never used as an id.
  The reused held-out tax scenario appears only as `inject_faults:H2`.

## Dates

No class uses a fixed date. Three compute dates from today inside `inject()`/`verify()`:
- **HN02:** the quotation is dated now - 35 days, with validity now - 5 days.
- **D05:** the delivery date is today + 60 days, checked as at least today + 55.
- **D08:** validity is today + 3.

The reused scenarios use the dates their own classes compute.

## Scenario table

Type: `single` / `cross-module` (fault), `no-fault` (healthy), `decoy`.

| Ticket | Shape | Language | Module | Scenario | Root cause (one line) |
|---|---|---|---|---|---|
| F2-01 | fault | english | sales | inject_faults:H1 | product Office Lamp archived |
| F2-02 | healthy | roman_urdu | sales | f2:HN02 | quotation older than its 30-day validity shows expired |
| F2-03 | decoy | mixed | inventory | f2:D03 | Delivery Orders reserve manually (decoy: another customer's reserved order) |
| F2-04 | fault | roman_urdu | sales | inject_faults:22 | Ready Mat pricelist item fixed price 7.00 (typo for 70) |
| F2-05 | healthy | english | purchase | f2:HN05 | standard costing: a cheaper PO does not change cost |
| F2-06 | fault (cross) | mixed | sales | f2:X04 | Delivery Orders "create backorder = never"; rest of partial delivery dropped |
| F2-07 | decoy | english | accounting | f2:D01 | Office Furniture income account = 450000 Other Income (decoy: new 0% tax) |
| F2-08 | fault | roman_urdu | purchase | inject_faults:M2 | two-step PO approval with threshold 0 |
| F2-09 | healthy | mixed | accounting | f2:HN07 | full credit note matched: invoice "Reversed" |
| F2-10 | fault | english | mail | inject_faults:16 | outgoing mail server points to a non-existent host |
| F2-11 | decoy | roman_urdu | purchase | f2:D02 | blocking purchase warning on Ready Mat (decoy: changed payment terms) |
| F2-12 | fault (cross) | english | sales | inject_faults:18 | delivery route archived; orders cannot be confirmed |
| F2-13 | healthy | roman_urdu | sales | f2:HN09 | confirming an order does not create the invoice |
| F2-14 | fault | roman_urdu | mail | f2:X05 | Marc's own user e-mail is empty; he cannot send mail |
| F2-15 | healthy | english | accounting | inject_faults:N2 | invoice total = 700 + 15% tax |
| F2-16 | decoy | mixed | purchase | f2:D06 | Wood Corner vendor price for Large Desk = 0 (decoy: edited product cost) |
| F2-17 | fault | english | accounting | inject_faults:10 | 15% tax switched to "Included in Price" |
| F2-18 | fault | mixed | manufacturing | inject_faults:M4 | Desk Combination BoM archived |
| F2-19 | healthy | roman_urdu | inventory | f2:HN04 | stock below min but incoming PO lifts forecast above it |
| F2-20 | decoy | english | sales | f2:D05 | Large Cabinet customer lead time 60 days (decoy: payment terms) |
| F2-21 | fault (cross) | roman_urdu | sales | inject_faults:25 | Marc's default company = Chicago |
| F2-22 | healthy | english | manufacturing | f2:HN06 | confirmed MO reserves; components consumed only when done |
| F2-23 | fault | english | accounting | inject_faults:27 | "Send invoices automatically" next run a year ahead |
| F2-24 | decoy | roman_urdu | sales | f2:D07 | old invoice-address child contact (decoy: main address edited) |
| F2-25 | fault | mixed | accounting | inject_faults:17 | Gemini Furniture's e-mail deleted |
| F2-26 | healthy | mixed | inventory | f2:HN10 | counted quantity entered but not applied |
| F2-27 | fault (cross) | english | inventory | inject_faults:M20 | Table lost its Manufacture route |
| F2-28 | fault | roman_urdu | access | inject_faults:7 | Marc removed from the Sales user group |
| F2-29 | healthy | english | accounting | f2:HN08 | same vendor bill reference entered twice: duplicate warning |
| F2-30 | decoy | english | manufacturing | f2:D04 | Wood Panel BoM consumption Strict (decoy: low Ply Layer stock) |
| F2-31 | fault (cross) | mixed | purchase | f2:X02 | new reordering rule saved with Manual trigger |
| F2-32 | healthy | roman_urdu | accounting | f2:HN01 | posted invoice is locked |
| F2-33 | fault | english | sales | inject_faults:28 | quotation e-mail template subject uses a missing field |
| F2-34 | decoy | mixed | sales | f2:D08 | Default Quotation Validity 3 days (decoy: 45-day template) |
| F2-35 | fault (cross) | roman_urdu | manufacturing | inject_faults:M14 | "Resupply Subcontractor on Order" route archived |
| F2-36 | healthy | english | purchase | inject_faults:M16 | landed cost still draft |
| F2-37 | fault | english | settings | f2:X03 | company e-mail address typo |
| F2-38 | healthy | mixed | purchase | f2:HN03 | RFQ sent but never confirmed: no receipt |
| F2-39 | fault | roman_urdu | sales | f2:X01 | software's invoicing policy = delivered quantities |
| F2-40 | fault | roman_urdu | accounting | inject_faults:H2 | default sales tax amount 1.5 (typo for 15) |

### Counts

| | |
|---|---|
| Tickets | 40 |
| Shape | 20 fault (6 cross-module), 12 healthy, 8 decoy |
| Language | 16 english, 14 roman_urdu, 10 mixed |
| Language by shape | fault 8 / 8 / 4; healthy 5 / 4 / 3; decoy 3 / 2 / 3 (en / ru / mixed) |
| Module | sales 12, accounting 9, purchase 7, inventory 4, manufacturing 4, mail 2, access 1, settings 1 |
| Scenarios | 17 reused (15 fault, 2 healthy), 23 new (5 fault, 10 healthy, 8 decoy) |

## Rejected scenarios

The earlier report listed 24 "clean" scenarios. Seven were rejected:

| Scenario | Why rejected |
|---|---|
| H4 (reordering rule archived) | the cause H2-08 uses as its *decoy* (archived orderpoint) |
| H5 (VIP pricelist archived) | the cause H2-09 uses as its *decoy* (archived pricelist) |
| H3 (user Marc archived) | same access area and user as catalogue 7, which is used |
| M11 (expense account deprecated) | same pattern as F1's M10 (journal archived → entries cannot be posted) |
| N1 (Daily Sales Summary healthy) | built on dev ticket 1's job, which the prompt was tuned on |
| 15 (paper format → US Letter) | on this database the company paper format is **already** US Letter, so the "fault" is the baseline |
| M8 (POS category hidden) | inject fails: POS session POS/00003 (opened 2026-12-17) is still open; Odoo refuses the change. The session was left alone |

Rejected new ideas (not written):
- the discount column, because the discount setting is already off at baseline;
- "In Payment" after a bank payment, because this database's bank journal posts straight to "Paid";
- a disabled procurement cron, because it is the same mechanism as dev 1 and F-01 (a disabled scheduled job);
- double tax and price-included variants, because there were already three tax faults.

New classes are checked against H2 and F1 by root cause. Some share an object but not the cause:
- X04 (never backorder) is the fault counterpart of H2-06 (healthy backorder).
- D04 (Strict consumption) uses a different BoM and cause than H2-11, H2-19 and M5.
- X02 and HN04 are rule trigger or forecast cases, not the archived orderpoint of H4 or H2-08.

## Live check (`python scripts/f2_check.py --passes 2`, 2026-12-21, local Odoo 17)

- 40 / 40 scenarios OK in both passes: every intended state seen, every touched record back to baseline.
- Drift (open documents per model, on-hand of 12 touched products) vs the start: none after pass 1 or pass 2.
- Median inject 0.40 s, median reset 0.28 s. The slowest is catalogue 16 (mail server), about 4 s each way.
- For reused scenarios, the probe in `scripts/f2_inject.py` (`PROBES`) reads exactly the records each one touches.

## Before sealing (not done)

1. The owner reviews the tickets and answer keys (and may edit the text; the leak test must still pass).
2. Rename or copy to the final file, e.g. `data/f2_set.yaml`, with `set: f2` and `sealed: "<date>"`.
3. Compute the hash the runner checks: SHA-256 of the file's raw bytes, `sha256sum data/f2_set.yaml >
   data/f2_set.sha256` (same format as `data/hard_set.sha256`). Commit both in one commit.
4. Add F2 to `SETS` in `scripts/hard_set_run.py`:
   `"f2": ("f2_set.yaml", "f2_set.sha256", "f2", load_f2_injectors)`. The loader maps each ticket's `scenario` with
   `f2_inject.injector()`, and `--set` takes its choices from `SETS`.
5. Decide where F2 inject state should live for runs (now `<temp>/tashkhees_f2`) and add a test like
   `tests/test_step5_harness.py` for the seal check.
