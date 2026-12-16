"""Player-name normalisation shared by every data source.

Sources spell names differently ("Raymond van Barneveld", "van Barneveld R.",
slug "van-barneveld-raymond"). We key players by the set of lower-case ASCII
name tokens, and fall back to surname + first initial when a source only
gives an initial.
"""
import re
import unicodedata

_SPLIT = re.compile(r"[\s\-_.',]+")


def ascii_fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def tokens(name: str) -> frozenset:
    name = ascii_fold((name or "").replace("\u2019", "'").replace("\u2018", "'")).lower()
    toks = [t for t in _SPLIT.split(name) if t and not t.isdigit()]
    return frozenset(toks)


def full_key(name: str) -> str:
    """Order-free key from a full name or a surname-first slug."""
    return " ".join(sorted(tokens(name)))


def initial_key(display: str) -> str:
    """Key from an OddsPortal-style display name, e.g. 'van Barneveld R.'."""
    display = ascii_fold(display).strip()
    m = re.match(r"^(.*?)\s+([A-Za-z])\.?$", display)
    if not m:
        return display.lower()
    surname, ini = m.group(1).lower(), m.group(2).lower()
    return f"{surname}|{ini}"


def initial_key_from_full(name: str) -> str:
    """Same key as initial_key, from a full 'First [middle] Surname' name.

    Uses the first token as the given name and the rest as the surname, which
    matches how OddsPortal abbreviates ("Gian van Veen" -> "van Veen G.").
    """
    parts = ascii_fold(name).strip().split()
    if len(parts) < 2:
        return name.lower()
    return f"{' '.join(parts[1:]).lower()}|{parts[0][0].lower()}"
