import json, datetime
from typing import List
from ir.verifier import Violation


def generate_certificate(protocol_name, violations_before, violations_after, coverage=0.95):
    certified = len(violations_after) == 0
    return {
        "protocol": protocol_name,
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
        "certified": certified,
        "coverage_guarantee": coverage if certified else None,
        "violations_before": len(violations_before),
        "violations_after": len(violations_after),
        "violation_types_found": list({v.type for v in violations_before}),
        "verdict": "SAFE" if certified else "UNSAFE",
    }

def save_certificate(cert, path):
    with open(path, "w") as f:
        json.dump(cert, f, indent=2)
    return path
