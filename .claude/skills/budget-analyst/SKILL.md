---
name: budget-analyst
description: Answer questions about the user's own spending from the self-hosted budget (Actual + mBank sync) — split a trip's costs with someone ("how much does grandma owe for London"), sum what something cost, family refunds (Werlas), month reviews. Use whenever the user asks to check, sum, split or analyse their transactions or budget.
---

# Budget analyst

Works on the user's personal budget: Actual Budget fed by mBank through Enable
Banking, mirrored read-only into Postgres. Runbook: `nas/budget/notes.md`.
Memory `project_budget_stack.md` has the household facts (who pays what, Werlas
siblings, joint account, card, categories).

## Ground rules

- **Read-only unless the user asks for a change.** Analysis never edits
  transactions, categories or budgets. A fix the user asks for goes through the
  worker CLI (`nas/budget/root-run.sh cli …`), never raw SQL writes.
- **Transaction data stays local.** Don't send merchants, amounts or
  descriptions to any web service, cloud LLM, artifact or shared doc. Results
  go in the chat only.
- **Ask, don't guess.** Every judgement call (is this shared? is this abroad?
  is this personal?) is shown to the user as a proposal they can overturn.
- Amounts are what mBank actually charged in PLN, including its currency fee,
  unless the user asks otherwise. The mirror has **no original currency or
  foreign amount**; mBank only passes the PLN value.

## Getting the data

```bash
cd ~/Projects/mati-lab
nas/budget/root-run.sh sql "<read-only SQL>" 2>&1 | grep -v '^Loading'
```

Tables: `transactions` (date, amount in PLN — negative = spending,
imported_payee, notes = bank description + our tags, account_id, category_id,
transfer_id, is_parent/parent_id), `accounts` (name, offbudget), `categories`
(name, group_name), `sync_runs` (at, account_name, status, new_count).

Base query (skip split parents, own transfers and the eMakler valuation rows):

```sql
SELECT t.date, a.name AS acct, t.amount, t.imported_payee, left(t.notes,100) AS notes, c.name AS cat
FROM transactions t JOIN accounts a ON a.id = t.account_id
LEFT JOIN categories c ON c.id = t.category_id
WHERE t.date BETWEEN '<from>' AND '<to>'
  AND NOT t.is_parent AND t.transfer_id IS NULL AND NOT a.offbudget
  AND t.notes NOT ILIKE '%PRZELEW WŁASNY%'
ORDER BY t.date, t.amount;
```

How to read the rows:
- Accounts: `mBank osobiste` (debit card, BLIK), `mBank karta` (Visa credit
  card), `mBank oszczędności` (savings), `mBiznes JDG` (company; usually not
  private spending).
- The **date is the booking date**, not the purchase date. Card payments book
  1–3 days later, so a trip from day A to day B shows up from A to about B+3.
- `ZAKUP PRZY UŻYCIU KARTY ZA GRANICĄ` marks a foreign purchase on the credit
  card; the debit card often lacks the marker, so judge by merchant
  (`TFL`, `TESCO METRO`, `PRET`, UK chains, `SUMUP *…` abroad).
- Same chain names exist in Poland (`MCDONALDS`, `Costa Coffee`): flag them as
  doubtful near the trip's start and end (airport purchases).
- Tags in notes: `#actual-ai` = category guessed by the local model,
  `#historia` = copied from the payee's history. Categories may be wrong; don't
  rely on them to decide what's shared.
- Freshness: check `SELECT account_name, max(at) FROM sync_runs WHERE status='ok' GROUP BY 1`.
  Syncs run 06:20 / 14:20 / 21:20. If the window's last days may not be booked
  yet, say so and offer to re-run after the next sync.

## Recipe: split a trip's costs

1. **Before querying, ask** (one message, skip what the user already said):
   - dates of the trip and the destination;
   - currency used there (e.g. GBP), to recognise foreign merchants;
   - who shares and the split (e.g. 1/3 each);
   - what's excluded by default (e.g. public transport, gift shops, personal
     items) and what's included (hotels, restaurants, groceries…);
   - anything paid **outside the dates**: bookings, flights, tickets bought
     before, airport parking. Also ask whether any of it is already settled.
2. Query from 7 days before the trip to trip end + 4 days. Days before the trip
   are only for prepaid items: show them as questions, not proposals.
3. **One numbered table with every candidate** — foreign merchants plus
   anything travel-related in Poland (airport, parking, eSIM, travel insurance,
   tickets bought online):

   | # | Date | Merchant | PLN | Proposal | Why |

   Proposal is one of: **split**, **exclude** (with the rule: metro, gift
   shop, Polish everyday spending, already settled…) or **?** (doubt; say what
   it might be). Typical doubts: entry permits (UK ETA), travel insurance,
   eSIM, tickets bought online before the trip, chains that also exist at the
   Polish airport, tiny charges (toilets). An unanswered **?** stays out of the
   final number and is named under it. Number every row so the user can answer "2, 5 and 12 were
   mine".
   Below the table, list the Polish everyday payments left out (one line each)
   so nothing disappears silently.
   **Accommodation check:** if no hotel/flat charge shows up, say so before
   the table and search back ~3 months (`hotel`, `booking`, `airbnb`, chain
   names, the destination). Hotels that charge at checkout book 1–3 days after
   it, so a missing hotel right after the trip usually means "wait for the
   next sync"; it may also have been paid by someone else.
4. Show the totals right under it: sum of **split** rows, the other person's
   share, and the same if every **?** row went in.
5. The user answers with row numbers to flip. Recompute and finish with:
   final table, total, the share **rounded to whole złoty**, and one sentence
   they can pass on ("Your third of London is 1 234 zł").
6. Offer, don't do: record the expected refund so it's tracked when it lands
   (it belongs in the same category as the spending, like Werlas refunds).
   Refunds are often partly cash, which never reaches the bank: only the
   transfer part can be matched; say so instead of waiting for the full sum.

**Pending payments:** the sync only imports *booked* transactions; card
payments abroad show as blocked ("blokada") in the mBank app for 1–3+ days.
If the user needs a number before they book, they can paste the app's list.
Use it once for that estimate (keep earlier answers, add only the new rows,
call the result an estimate: FX and the fee can shift a few złoty), never
save the pasted data, and offer an exact redo once everything has booked.

## Other questions

- "What did X cost?" — same query, filter by payee/notes ILIKE, sum, show rows.
- Werlas: category `Werlas (dom letni)`; spending and the siblings' refunds both
  live there. Each sibling owes 1/4 of the year's costs; Maśnik (caretaker) is
  only included when the user says so.
- Month review: `budget_months` / `budget_totals` for budgeted vs spent; compare
  with the six-month average; name the 3–5 biggest swings with their rows.
