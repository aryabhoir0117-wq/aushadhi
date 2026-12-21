import re

_STRENGTH = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|g|ml|iu)\b", re.IGNORECASE)

HIGH = 0.7
MIN_SHOWN = 0.3
MIN_GAP = 0.15


def norm(text):
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _has_words(text, part):
    return bool(part) and f" {part} " in f" {text} "


def strengths(text):
    found = set()
    for number, unit in _STRENGTH.findall(text or ""):
        if "." in number:
            number = number.rstrip("0").rstrip(".")
        found.add(f"{number}{unit.lower()}")
    return found


def score_medicine(med, label, barcode):
    """Combine several signals. No single weak signal can reach a confident match."""
    score = 0.0
    matched = []

    barcode_hit = bool(barcode) and barcode in med.get("barcodes", [])
    if barcode_hit:
        score += 0.7
        matched.append("barcode")

    if label is not None:
        brand = norm(label.brand_name)
        if brand:
            db_brands = [norm(b) for b in med.get("brands", [])]
            if brand in db_brands:
                score += 0.4
                matched.append("brand name")
            elif any(len(b) >= 3 and _has_words(brand, b) for b in db_brands):
                score += 0.35
                matched.append("brand name")
            elif any(len(brand) >= 3 and _has_words(b, brand) for b in db_brands):
                score += 0.2
                matched.append("brand name (partial)")

        label_names = [norm(n) for n in label.generic_names if norm(n)]
        med_names = [norm(i["name"]) for i in med.get("ingredients", [])]
        if label_names and med_names:
            hits = sum(
                1
                for m in med_names
                if any(_has_words(n, m) or _has_words(m, n) for n in label_names)
            )
            fraction = hits / len(med_names)
            if len(label_names) > len(med_names):
                fraction *= len(med_names) / len(label_names)
            if fraction > 0:
                score += 0.3 * fraction
                matched.append("composition" if fraction >= 0.999 else "composition (partial)")

        med_strengths = set()
        for s in med.get("strengths_available", []):
            med_strengths |= strengths(s)
        if strengths(label.strength) & med_strengths:
            score += 0.1
            matched.append("strength")

        if not barcode_hit and (label.confidence < 0.6 or not label.legible):
            score = min(score, 0.6)

    return round(min(score, 1.0), 2), matched


def rank(medicines, label, barcode):
    scored = []
    for med in medicines:
        score, matched = score_medicine(med, label, barcode)
        if score >= MIN_SHOWN:
            scored.append({"medicine_id": med["_id"], "score": score, "matched_on": matched})
    scored.sort(key=lambda c: c["score"], reverse=True)
    return scored[:3]


def decide(candidates):
    if not candidates:
        return "no_match"
    top = candidates[0]["score"]
    second = candidates[1]["score"] if len(candidates) > 1 else 0.0
    if top >= HIGH and top - second >= MIN_GAP:
        return "matched"
    return "confirm"
