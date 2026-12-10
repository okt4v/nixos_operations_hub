"""learn selftest: what would silently damage the study history if it broke (card parsing and ids,
the replay of the review logs, merging devices, taking a grade back), in a folder of its own."""

import os
import shutil
import sys
import tempfile

tmp = tempfile.TemporaryDirectory()
os.environ.update(LEARN_DIR=tmp.name, LEARN_DEVICE="a")

import learn as L  # noqa: E402

fails = 0


def same(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"ok    {name}" if ok else f"FAIL  {name}: {got!r}, not {want!r}")


os.makedirs(f"{tmp.name}/mathe")
path = f"{tmp.name}/mathe/vektoren.md"
with open(path, "w", encoding="utf-8") as f:
    f.write("""# Vektoren
## Grundlagen
- Betrag :: Länge des Vektors
- Hund ::: dog
- Warum? ::? darum
- 2+2 ::= 4
Die {{Summe}} und das {{Produkt}}.
Q: erste Zeile
zweite
A: Antwort

```
nicht :: eine Karte
```
""")
cards = L.parse_file(path, "mathe", "vektoren")
same("kinds", [c["kind"] for c in cards], ["basic", "basic", "basic", "explain", "typed", "cloze", "cloze", "basic"])
same("both directions", (cards[2]["front"], cards[2]["back"]), ("dog", "Hund"))
same("cloze blanks one gap", (cards[5]["front"], cards[5]["back"]), ("Die […] und das Produkt.", "Summe"))
same("question over lines", (cards[7]["front"], cards[7]["back"]), ("erste Zeile\nzweite", "Antwort"))
same("the section", cards[0]["section"], "Grundlagen")
# the id is what ties a card to its history: it must never change for the same card
same("id is stable", cards[0]["id"], "".join(__import__("hashlib").sha1("mathe/vektoren|basic|Betrag".encode()).hexdigest()[:12]))
same("ids differ", len({c["id"] for c in cards}), len(cards))

cid, t = cards[0]["id"], 1_800_000_000
L.log("reviews", {"id": cid, "g": 3}, t)
L.DEVICE = "b"
L.log("reviews", {"id": cid, "g": 3}, t + 5 * L.DAY)
L.log("reviews", {"id": cid, "g": 1}, t + 30 * L.DAY)
st = L.states()[cid]
same("both devices count", (st["reps"], st["lapses"]), (3, 1))
same("forgotten: back in five minutes", st["due"], t + 30 * L.DAY + 300)
# merging is copying files: the order they are read in must not matter
shutil.copy(f"{L.LOG}/reviews-a.jsonl", f"{L.LOG}/reviews-z.jsonl.part")
os.rename(f"{L.LOG}/reviews-a.jsonl", f"{L.LOG}/reviews-c.jsonl")
same("any file order", L.states()[cid], st)
os.rename(f"{L.LOG}/reviews-c.jsonl", f"{L.LOG}/reviews-a.jsonl")
with open(f"{L.LOG}/reviews-a.jsonl", "a") as f:
    f.write('{"t": 18000')  # a copy that was cut off
same("a broken line is skipped", L.states()[cid], st)
same("taken back", L.unrate(cid), True)
after = L.states()[cid]
same("it counts no more", (after["reps"], after["lapses"]), (2, 0))
same("the log is only added to", sum(1 for _ in open(f"{L.LOG}/reviews-b.jsonl")), 3)
good = L.step(None, 3, t, 0.9)
same("easier waits longer", L.step(good, 4, good["due"], 0.9)["due"] > L.step(good, 2, good["due"], 0.9)["due"], True)

__import__("check_material").run(same)  # books, PDFs, tables

print(f"{fails} failed" if fails else "learn: all good")
sys.exit(1 if fails else 0)
