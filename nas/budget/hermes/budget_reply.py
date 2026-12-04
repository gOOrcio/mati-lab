#!/usr/bin/env python3
"""Hand the user's answer to the monthly budget proposal to budget-worker.

Called by the Hermes skill `budget-reply` with one JSON argument:

    {"none": true}
    {"expenses": [{"category": "Podróże i wakacje", "amount": 2500, "note": "London"}],
     "income":   [{"category": "Werlas (dom letni)", "amount": 900, "note": "sister"}]}

Categories must be names from pending.json, which budget-worker writes while a
proposal waits. The answer lands in replies/<month>.json; the worker applies the
budget within a few minutes. Whatever this prints is what Hermes tells the user.

The folder is shared with another container, so nothing here follows a symlink.
"""
import json
import os
import re
import stat
import sys
from pathlib import Path

MAX_ITEMS = 20
base = Path(os.environ.get("HERMES_HOME", "/opt/data")) / "budget" / "autobudget"
replies = base / "replies"


def real_dir(d: Path) -> bool:
    try:
        return stat.S_ISDIR(os.lstat(d).st_mode)
    except FileNotFoundError:
        return False


def fail(msg: str) -> None:
    print(msg)
    sys.exit(0)


if not real_dir(base):
    fail("No budget proposal is waiting for a reply right now.")
try:
    fd = os.open(base / "pending.json", os.O_RDONLY | os.O_NOFOLLOW)
except OSError:
    fail("No budget proposal is waiting for a reply right now.")
with os.fdopen(fd) as fh:
    pending = json.load(fh)
month, cats = pending.get("month"), pending.get("categories")
# pending.json comes from another container: trust nothing in it.
if not (isinstance(month, str) and re.fullmatch(r"\d{4}-\d{2}", month)):
    fail("The waiting proposal is malformed (month). Nothing was saved.")
if not (isinstance(cats, list) and all(isinstance(c, str) for c in cats)):
    fail("The waiting proposal is malformed (categories). Nothing was saved.")
known = set(cats)

if len(sys.argv) != 2:
    fail("Usage: budget_reply.py '<json>'")
try:
    answer = json.loads(sys.argv[1])
except json.JSONDecodeError as e:
    fail(f"Could not read the answer: {e}")


def items(key: str) -> list[dict]:
    out = []
    for it in answer.get(key) or []:
        cat, amount = it.get("category"), it.get("amount")
        if cat not in known:
            fail(f'"{cat}" is not a budget category. Ask the user which category it belongs to.')
        if not isinstance(amount, (int, float)) or not 0 < amount < 100_000:
            fail(f"Amount for {cat} must be a positive number of złoty.")
        note = str(it.get("note") or "")[:40]
        out.append({"category": cat, "amount": round(float(amount), 2), "note": note or None})
    if len(out) > MAX_ITEMS:
        fail("Too many items in one reply.")
    return out


expenses, income = items("expenses"), items("income")
reply = {"month": month, "none": not expenses and not income, "expenses": expenses, "income": income}

if not real_dir(replies):
    os.mkdir(replies, 0o750)
# Create and rename relative to the opened directory, so a swapped symlink
# can't redirect the write.
dfd = os.open(replies, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
try:
    name, tmp = f"{month}.json", f".{month}.json.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o640, dir_fd=dfd)
    with os.fdopen(fd, "w") as fh:
        json.dump(reply, fh, ensure_ascii=False)
    os.replace(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd)
finally:
    os.close(dfd)


def fmt(xs: list[dict]) -> str:
    return ", ".join(f"{x['note'] or x['category']} {x['amount']:,.0f} zł ({x['category']})".replace(",", " ") for x in xs)


lines = [f"Got it for {month}."]
if expenses:
    lines.append(f"Extra expenses: {fmt(expenses)}.")
if income:
    lines.append(f"Expected income, assigned when it arrives: {fmt(income)}.")
if reply["none"]:
    lines.append("No extras: the proposal goes in as it is.")
lines.append("The budget will be set within 5 minutes and you'll get a confirmation.")
print("\n".join(lines))
