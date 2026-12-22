import re

from app.services.matcher import norm

_STRENGTH_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu)\b", re.IGNORECASE)
_NOISE = {
    "tab", "tablet", "tablets", "cap", "capsule", "capsules",
    "syp", "syrup", "susp", "suspension", "ip", "bp",
}
FIELDS = ["strength", "dosage", "frequency", "duration", "instructions"]


def med_key(name):
    """Match lines across prescriptions by name only, ignoring strengths and tablet/capsule words."""
    cleaned = _STRENGTH_RE.sub(" ", name or "")
    tokens = [t for t in norm(cleaned).split() if t not in _NOISE]
    return " ".join(tokens) or norm(name)


def _clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def _entry(m):
    return {
        "name": m["name"],
        "strength": m.get("strength"),
        "dosage": m.get("dosage"),
        "frequency": m.get("frequency"),
        "duration": m.get("duration"),
        "instructions": m.get("instructions"),
    }


def _index(meds):
    out = {}
    for m in meds:
        out.setdefault(med_key(m["name"]), m)
    return out


def compare_medicines(older, newer):
    o, n = _index(older), _index(newer)
    added = [_entry(n[k]) for k in n if k not in o]
    removed = [_entry(o[k]) for k in o if k not in n]
    changed, unchanged = [], []
    for key in n:
        if key not in o:
            continue
        diffs = []
        for field in FIELDS:
            old_v, new_v = _clean(o[key].get(field)), _clean(n[key].get(field))
            if norm(old_v) != norm(new_v):
                diffs.append({"field": field, "old": old_v or None, "new": new_v or None})
        if diffs:
            changed.append({"name": n[key]["name"], "changes": diffs})
        else:
            unchanged.append(_entry(n[key]))
    return {"added": added, "removed": removed, "changed": changed, "unchanged": unchanged}
