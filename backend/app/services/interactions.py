import itertools

from app.services.matcher import norm

COVERAGE_NOTE = (
    "This check uses a small development-stage database and covers only some medicines and "
    "combinations. Many real interactions are not included, so a result with no flags is not "
    "a safety check. Always ask a pharmacist or doctor about your full list of medicines."
)
SEVERITY_ORDER = {"major": 0, "moderate": 1, "minor": 2, "not_rated": 3}


def pair_id(a, b):
    return "__".join(sorted([a, b]))


def make_item(label, source, med, cabinet=None):
    ingredients = [i["name"] for i in med.get("ingredients", [])] if med is not None else []
    if cabinet is not None:
        strengths = [cabinet["strength"]] if cabinet.get("strength") else []
        form = cabinet.get("form")
    elif med is not None:
        strengths = list(med.get("strengths_available", []))
        forms = med.get("form", [])
        form = forms[0] if forms else None
    else:
        strengths, form = [], None
    return {
        "label": label,
        "source": source,
        "cabinet_id": str(cabinet["_id"]) if cabinet is not None else None,
        "medicine_id": med["_id"] if med is not None else None,
        "ingredients": ingredients,
        "strengths": strengths,
        "form": form,
        "checked": med is not None,
    }


def candidate_pairs(items):
    ids = sorted({i["medicine_id"] for i in items if i["checked"]})
    return [pair_id(a, b) for a, b in itertools.combinations(ids, 2)]


def same_ingredient_duplicates(items):
    groups = {}
    shown = {}
    for index, item in enumerate(items):
        if not item["checked"]:
            continue
        for name in item["ingredients"]:
            key = norm(name)
            if not key:
                continue
            shown.setdefault(key, name)
            groups.setdefault(key, set()).add(index)
    found = []
    for key, indexes in groups.items():
        if len(indexes) < 2:
            continue
        labels = [items[i]["label"] for i in sorted(indexes)]
        found.append(
            {
                "kind": "same_ingredient",
                "ingredient": shown[key],
                "items": labels,
                "message": (
                    f"{', '.join(labels)} all contain {shown[key]}. Taking them together may add up "
                    "to more of it than intended. Ask your doctor or pharmacist before combining them."
                ),
                "sources": [],
            }
        )
    return found


def assemble(items, pair_docs):
    duplicates = same_ingredient_duplicates(items)
    interactions = []
    label_of = {}
    for item in items:
        if item["checked"]:
            label_of.setdefault(item["medicine_id"], item["label"])
    for doc in pair_docs:
        a, b = doc["medicines"]
        labels = [label_of.get(a, a), label_of.get(b, b)]
        if doc.get("kind") == "class_duplication":
            duplicates.append(
                {
                    "kind": "same_class",
                    "ingredient": None,
                    "items": labels,
                    "message": f"{doc['summary']} {doc['why_it_matters']} {doc['what_to_do']}",
                    "sources": doc.get("sources", []),
                }
            )
        else:
            interactions.append(
                {
                    "medicines": [a, b],
                    "labels": labels,
                    "severity": doc.get("severity", "not_rated"),
                    "summary": doc["summary"],
                    "why_it_matters": doc["why_it_matters"],
                    "what_to_do": doc["what_to_do"],
                    "sources": doc.get("sources", []),
                    "data_status": doc.get("data_status", "seed"),
                }
            )
    interactions.sort(key=lambda i: SEVERITY_ORDER.get(i["severity"], 3))
    return duplicates, interactions
