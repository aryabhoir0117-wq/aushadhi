SOURCE = [
    "Development seed data. Replace with a validated interaction source (for example a licensed "
    "drug interaction database or official prescribing information) before release."
]

INTERACTIONS = [
    {
        "_id": "amlodipine__ibuprofen",
        "medicines": ["amlodipine", "ibuprofen"],
        "kind": "interaction",
        "severity": "moderate",
        "summary": "Anti-inflammatory painkillers such as ibuprofen can reduce the blood pressure lowering effect of some blood pressure medicines.",
        "why_it_matters": "Blood pressure may be less well controlled, and ibuprofen can also affect the kidneys and cause fluid retention.",
        "what_to_do": "Ask your doctor or pharmacist before using them together, especially if you use ibuprofen regularly.",
        "sources": SOURCE,
        "data_status": "seed",
    },
    {
        "_id": "ibuprofen__metformin",
        "medicines": ["ibuprofen", "metformin"],
        "kind": "interaction",
        "severity": "moderate",
        "summary": "Anti-inflammatory painkillers such as ibuprofen can affect kidney function. Metformin is cleared by the kidneys.",
        "why_it_matters": "If the kidneys work less well, metformin can build up, which is linked to a rare but serious condition called lactic acidosis.",
        "what_to_do": "Ask your doctor or pharmacist before using them together, especially with kidney problems, dehydration or long-term use.",
        "sources": SOURCE,
        "data_status": "seed",
    },
    {
        "_id": "omeprazole__pantoprazole",
        "medicines": ["omeprazole", "pantoprazole"],
        "kind": "class_duplication",
        "severity": "not_rated",
        "summary": "Both are proton pump inhibitors, medicines of the same type that reduce stomach acid.",
        "why_it_matters": "Taking two medicines of the same type does not usually add benefit and can increase the chance of side effects.",
        "what_to_do": "Check with your doctor or pharmacist whether you are meant to take both.",
        "sources": SOURCE,
        "data_status": "seed",
    },
]
