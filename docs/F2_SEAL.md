# F2 seal (2026-12-23)

`data/f2_set.yaml` is `data/f2_draft.yaml` (commit 2ba1de9) with the fixes below. No model has been run on F2
before this seal, and no model output was read to choose a keyword. Sealed hash (SHA-256 of the raw bytes):

    f8312273c0654a7b118a1847cf421659420b8b96535284ba24717388755f6ebb  data/f2_set.yaml

It is held in `data/f2_set.sha256` (runner style) and in `eval/bench72.sha256` together with H2 and F1. The bench harness
(`scripts/bench72.py`) checks all three before and after every run and refuses to run if any of them changed.

## 1. Seven weak single-word keyword groups

No list of the seven was recorded, so this rule chose them: a single-word group whose word also occurs in 4 or
more OTHER tickets' text (title, body, expected cause, expected fix). Such a word does not tell this ticket's cause
from any other. Exactly 7 groups pass the cut. The next ones (`tax` in F2-15/17/40 and `posted` in F2-32, each in 3
other tickets) are below it and were left unchanged.
Each new group lists phrases from that ticket's own expected cause and fix only (`tests/test_f2_set.py` checks that
the ground truth meets the new key, and that the ticket text alone still does not).

| Ticket | Old group | New group (any one phrase) |
|---|---|---|
| F2-03 | `[manual]` | reservation_method, reservation method, reserves stock manually, manual reservation, reserved manually, manually reserv, at confirmation |
| F2-15 | `["15"]` | 15%, 15 %, 15 percent, 105 |
| F2-21 | `[company]` | default company, company_id, res.users, user's company, switch company |
| F2-31 | `[manual]` | trigger set to manual, trigger is set to manual, trigger is manual, trigger: manual, trigger = manual, trigger=manual, trigger to manual, manual trigger, trigger to auto |
| F2-37 | `[company]` | company e-mail, company email, company's e-mail, company's email, res.company |
| F2-38 | `[confirm]` | not confirmed, never confirmed, not been confirmed, not yet confirmed, unconfirmed, confirm the order, confirm the purchase order, confirm the rfq, until it is confirmed, when the purchase order is confirmed |
| F2-39 | `[deliver]` | until a delivery, until delivery, until it is delivered, delivery is done, after delivery, not delivered, not been delivered, nothing delivered, nothing has been delivered, qty_delivered |

Every other group of these tickets is unchanged.

## 2. Line endings

`git ls-files --eol` showed `i/lf w/lf` for the draft (`.gitattributes`: `* text=auto eol=lf`), and the file had 0
CR bytes, so there was nothing to convert. `data/f2_set.yaml` is written with LF only (`tests/test_f2_set.py`
checks this).

## 3. Inject state

`scripts/f2_inject.py` kept its state in `<system temp>/tashkhees_f2`. It is now `eval/results/f2/inject_state` in the
repo, a fixed path like H2's `eval/results/hard/inject_state` (`$F2_STATE_DIR` still overrides it). A run killed
mid-ticket is reset from that path on the next start, on any machine.

## 4. Batches

`batches.A` and `batches.B` in the sealed file (so the hash covers them): each shape is split alternately in id order.
Both batches have 20 tickets: 10 fault, 6 healthy, 4 decoy.
