"""Load, clean and join the raw sources into one match table.

wikipedia_matches.csv  -> results, format and both three-dart averages
oddsportal_matches.csv -> average closing odds (joined on player pair + date)
kalshi/markets.csv     -> Kalshi match markets (joined the same way)
"""
from __future__ import annotations

import pathlib
import re

import numpy as np
import pandas as pd

from .markov import Format
from .names import full_key, initial_key, initial_key_from_full, tokens

RAW = pathlib.Path(__file__).resolve().parents[1] / "data" / "raw"

EVENT_RULES = [
    ("wc", r"PDC World Darts Championship|World Darts Championship"),
    ("matchplay", r"World Matchplay"),
    ("grandprix", r"World Grand Prix"),
    ("grandslam", r"Grand Slam of Darts"),
    ("pcf", r"Players Championship Finals"),
    ("ukopen", r"UK Open"),
    ("euro_champ", r"European Championship"),
    ("premier", r"Premier League"),
    ("worldseries", r"World Series|Darts Masters"),
    ("masters", r"Masters"),
    ("protour", r"PDC Pro Tour|Players Championship(?! Finals)"),
    ("eurotour", r"Darts Open|Darts Trophy|Darts Grand Prix|Darts Championship|"
                 r"International Darts|European Darts|Baltic Sea|Flanders|Hungarian|Czech|Slovak|Austrian|Belgian|Dutch|German|Polish|Poland"),
]
EXCLUDE = re.compile(r"WDF|BDO|Women|Youth|Senior|Lakeside|World Cup of Darts|Development|"
                     r"Challenge Tour|Legends|\bin PDC\b|Asian Championship", re.I)


def event_type(title: str) -> str:
    for name, rx in EVENT_RULES:
        if re.search(rx, title):
            return name
    return "other"


def match_format(row) -> Format | None:
    if pd.isna(row.unit) or pd.isna(row.first_to):
        return None
    ft = int(row.first_to)
    if row.unit == "sets":
        return Format(unit="sets", first_to=ft, legs_per_set=3,
                      final_set_two_clear=(row.event == "wc"))
    if row.event == "matchplay":
        return Format(unit="legs", first_to=ft, two_clear=True, sudden_death_at=ft + 2)
    return Format(unit="legs", first_to=ft)


def load_wikipedia(path: pathlib.Path | None = None) -> pd.DataFrame:
    d = pd.read_csv(path or RAW / "wikipedia_matches.csv")
    d = d[~d.page.str.contains(EXCLUDE)].copy()
    d["event"] = d.page.map(event_type)
    d["date"] = pd.to_datetime(d.date, errors="coerce")
    d = d.dropna(subset=["date", "p1_score", "p2_score", "unit", "first_to"])
    d = d[d.p1_score != d.p2_score]
    d["first_to"] = d.first_to.astype(int)
    win = d[["p1_score", "p2_score"]].max(axis=1)
    # winner must reach the target (more only when two clear legs are needed)
    ok = (win == d.first_to) | ((d.event == "matchplay") & (win > d.first_to)) | (
        (d.unit == "legs") & (win > d.first_to) & ((d.p1_score - d.p2_score).abs() == 2))
    d["score_consistent"] = ok
    d["id1"] = d.p1.map(full_key)
    d["id2"] = d.p2.map(full_key)
    d["ik1"] = d.p1.map(initial_key_from_full)
    d["ik2"] = d.p2.map(initial_key_from_full)
    d["y"] = (d.p1_score > d.p2_score).astype(int)
    d["season_year"] = d.page.str.extract(r"^(\d{4})").astype(float)
    d = d.drop_duplicates(subset=["date", "id1", "id2", "p1_score", "p2_score"])
    return d.sort_values(["date", "page", "bracket", "round"]).reset_index(drop=True)


def load_oddsportal(path: pathlib.Path | None = None) -> pd.DataFrame:
    o = pd.read_csv(path or RAW / "oddsportal_matches.csv")
    o["date"] = pd.to_datetime(o.date, errors="coerce")
    o["ik1"] = o.p1.astype(str).map(initial_key)
    o["ik2"] = o.p2.astype(str).map(initial_key)
    o["sk1"] = o.p1_slug.fillna("").map(lambda s: " ".join(sorted(tokens(s))))
    o["sk2"] = o.p2_slug.fillna("").map(lambda s: " ".join(sorted(tokens(s))))
    for c in ["o1", "o2", "s1", "s2"]:
        o[c] = pd.to_numeric(o[c], errors="coerce")
    return o


def join_odds(w: pd.DataFrame, o: pd.DataFrame, max_days: int = 12) -> pd.DataFrame:
    """Attach OddsPortal closing odds to Wikipedia matches.

    Match on the unordered player pair (full-name keys from the slugs, falling
    back to surname+initial) and a date within `max_days` (Wikipedia gives the
    last day of each round). Odds are re-oriented to Wikipedia's p1/p2.
    """
    o = o[o.status == "finished"].dropna(subset=["o1", "o2", "date"])
    idx: dict = {}
    for r in o.itertuples():
        for key in ((frozenset((r.sk1, r.sk2)), "slug"), (frozenset((r.ik1, r.ik2)), "ini")):
            idx.setdefault(key, []).append(r)
    out = []
    for r in w.itertuples():
        cands = idx.get((frozenset((r.id1, r.id2)), "slug")) or idx.get(
            (frozenset((r.ik1, r.ik2)), "ini")) or []
        best, bd = None, None
        for c in cands:
            dd = abs((c.date - r.date).days)
            if dd <= max_days and (bd is None or dd < bd):
                best, bd = c, dd
        if best is None:
            out.append((np.nan, np.nan, np.nan, None, np.nan))
            continue
        same = (best.sk1 == r.id1) or (best.ik1 == r.ik1)
        o1, o2 = (best.o1, best.o2) if same else (best.o2, best.o1)
        s_ok = ((best.s1, best.s2) == (r.p1_score, r.p2_score)) if same else (
            (best.s2, best.s1) == (r.p1_score, r.p2_score))
        out.append((o1, o2, bd, best.tournament, float(s_ok)))
    w = w.copy()
    w[["close_o1", "close_o2", "odds_date_gap", "op_tournament", "op_score_agrees"]] = pd.DataFrame(
        out, index=w.index)
    return w
