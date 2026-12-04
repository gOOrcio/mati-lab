---
name: budget-reply
description: Use when the user's message starts with "budget:" or "budżet:". It is the answer to the monthly budget proposal sent by budget-worker (extra expenses or expected income for this month, or "no").
---

# Budget reply

The user got a Telegram message "Budget proposal for YYYY-MM" from the budget
worker. It asked: any extra expenses or income this month? Their message after
"budget:" is the answer.

## Steps

1. Read `/opt/data/budget/autobudget/pending.json`. It holds `month` and
   `categories`, the only valid category names. If the file is missing, tell the
   user no proposal is waiting and stop.
2. Turn the answer into JSON:
   - `"expenses"`: money the user will **spend** this month beyond the plan
     (a trip, a gift, a repair). One item per thing.
   - `"income"`: money the user **expects to receive** (a refund, someone paying
     them back). It is not spent in advance; it is assigned when it arrives.
   - Each item: `{"category": "<exact name from categories>", "amount": <PLN number>, "note": "<2–4 words in the user's language>"}`.
   - "no", "nie", "nothing", "brak" → `{"none": true}`.
   - Pick the closest category. Typical ones: trips → `Podróże i wakacje`, gifts →
     `Prezenty i okazje`, bars and concerts → `Wyjścia i wydarzenia`, the summer
     house and family refunds for it → `Werlas (dom letni)`, children →
     `Dzieci`, car repairs → `Samochód: serwis i ubezpieczenie`.
   - If an amount or the category is unclear, ask the user one short question
     instead of guessing.
3. Run (single quotes around the JSON):
   `python3 /opt/data/scripts/budget_reply.py '<json>'`
4. Send the user exactly what the script printed. If it says a category is
   unknown, ask the user which category it is and run it again.

Do not change the plan, the amounts or the categories in any other way, and do
not write any other file. Use only category names and amounts; there are no
transactions here.
