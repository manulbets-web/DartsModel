"""Parse Wikipedia's per-player tournament statistics tables (data/raw/wikipedia_stats/tables.jsonl)."""
from __future__ import annotations

import json
import pathlib
import re

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "raw" / "wikipedia_stats" / "tables.jsonl"
COLS = {"player": r"^(player|name)$", "played": r"^played$", "legs_won": r"^legs won$", "legs_lost": r"^legs lost$",
        "sets_won": r"^sets won$", "sets_lost": r"^sets lost$", "s100": r"^100\+$", "s140": r"^140\+$", "s180": r"^180s?$",
        "high_checkout": r"^high(est)? checkout$", "avg": r"^3-dart average$", "checkout_pct": r"^checkout (success|%)$"}


def _clean(c: str) -> str:
    c = re.sub(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>|<[^>]+>", "", c, flags=re.S)
    c = re.sub(r"\{\{flagicon\|[^}]*\}\}|\{\{[^}]*\}\}", "", c)
    c = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", c)
    if "|" in c and re.match(r"^\s*[a-z-]+\s*=", c):          # cell attributes before the value
        c = c.split("|", 1)[1]
    return c.replace("'''", "").replace("''", "").strip()


def _num(s):
    m = re.search(r"-?\d+(?:\.\d+)?", str(s).replace(",", ""))
    return float(m.group()) if m else None


def parse() -> pd.DataFrame:
    rows = []
    for line in open(SRC):
        t = json.loads(line)
        parts = re.split(r"^\|-.*$", t["text"], flags=re.M)
        head, body = None, []
        for p in parts:
            cells = re.split(r"\n[|!]|\|\||!!", "\n" + p.strip())[1:]
            cells = [_clean(c) for c in cells if not c.startswith(("{", "}", "+"))]
            while cells and cells[-1] == "":
                cells.pop()
            if p.lstrip().startswith("!") or (head is None and any(c.lower() == "player" for c in cells)):
                hd = [c.lower() for c in cells]
                if "player" in hd or "name" in hd:
                    head = hd
                continue
            if head and len(cells) >= len(head) - 3:
                body.append(cells)
        if not head:
            continue
        idx = {k: next((i for i, h in enumerate(head) if re.match(rx, h)), None) for k, rx in COLS.items()}
        if idx["player"] is None or idx["s180"] is None or idx["legs_won"] is None:
            continue
        for cells in body:
            cells = cells + [""] * (len(head) - len(cells))
            if len(cells) != len(head) or not cells[idx["player"]]:
                continue
            r = {"title": t["title"], "player": cells[idx["player"]]}
            for k, i in idx.items():
                if k != "player":
                    r[k] = _num(cells[i]) if i is not None else None
            rows.append(r)
    d = pd.DataFrame(rows)
    d["year"] = d.title.str.extract(r"^(\d{4})")[0].astype(int)
    d = d.dropna(subset=["legs_won", "legs_lost", "s180"])
    d = d[(d.legs_won + d.legs_lost) > 0]
    return d.drop_duplicates(["title", "player"])
