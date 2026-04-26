"""Risk severity scoring - quantify violation impact."""
from ir.verifier import Violation
from typing import Dict, List, Tuple


VIOLATION_SEVERITY = {
    "ASPIRATE_NO_TIP": {
        "severity": "CRITICAL",
        "impact_usd": 500000,
        "reason": "Pipette shaft contaminated. All downstream samples compromised."
    },
    "DISPENSE_NO_TIP": {
        "severity": "CRITICAL",
        "impact_usd": 500000,
        "reason": "Destination well contaminated. Sample batch invalidated."
    },
    "CROSS_CONTAMINATION": {
        "severity": "CRITICAL",
        "impact_usd": 250000,
        "reason": "Tip carries multiple reagents. Reaction chemistry corrupted."
    },
    "WELL_OVERFLOW": {
        "severity": "HIGH",
        "impact_usd": 100000,
        "reason": "Liquid spills on deck. Equipment damage + cross-contamination."
    },
    "PIPETTE_RANGE": {
        "severity": "MEDIUM",
        "impact_usd": 50000,
        "reason": "Volume outside calibrated range. Measurement unreliable."
    },
    "DROP_WITH_LIQUID": {
        "severity": "MEDIUM",
        "impact_usd": 50000,
        "reason": "Tip dropped with contents. Reaction balance incorrect."
    },
}


def score_violations(violations: List[Violation]) -> Dict:
    """Score violations by severity and financial impact."""
    if not violations:
        return {
            "total_violations": 0,
            "critical_count": 0,
            "high_count": 0,
            "medium_count": 0,
            "total_impact_usd": 0,
            "risk_level": "SAFE",
            "violations_by_type": {},
        }

    violations_by_type = {}
    for v in violations:
        vtype = v.type
        violations_by_type[vtype] = violations_by_type.get(vtype, 0) + 1

    critical_count = sum(
        count
        for vtype, count in violations_by_type.items()
        if VIOLATION_SEVERITY.get(vtype, {}).get("severity") == "CRITICAL"
    )
    high_count = sum(
        count
        for vtype, count in violations_by_type.items()
        if VIOLATION_SEVERITY.get(vtype, {}).get("severity") == "HIGH"
    )
    medium_count = sum(
        count
        for vtype, count in violations_by_type.items()
        if VIOLATION_SEVERITY.get(vtype, {}).get("severity") == "MEDIUM"
    )

    total_impact = sum(
        VIOLATION_SEVERITY.get(vtype, {}).get("impact_usd", 0) * count
        for vtype, count in violations_by_type.items()
    )

    if critical_count > 0:
        risk_level = "CRITICAL"
    elif high_count > 0:
        risk_level = "HIGH"
    elif medium_count > 0:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    return {
        "total_violations": len(violations),
        "critical_count": critical_count,
        "high_count": high_count,
        "medium_count": medium_count,
        "total_impact_usd": total_impact,
        "risk_level": risk_level,
        "violations_by_type": violations_by_type,
        "severity_details": {
            vtype: {
                "count": count,
                "severity": VIOLATION_SEVERITY.get(vtype, {}).get("severity"),
                "impact_per_violation": VIOLATION_SEVERITY.get(vtype, {}).get(
                    "impact_usd", 0
                ),
                "reason": VIOLATION_SEVERITY.get(vtype, {}).get("reason"),
            }
            for vtype, count in violations_by_type.items()
        },
    }


def get_severity_color(severity: str) -> str:
    """Get color for severity level."""
    colors = {
        "CRITICAL": "#e74c3c",  # Red
        "HIGH": "#f39c12",  # Orange
        "MEDIUM": "#f1c40f",  # Yellow
        "LOW": "#2ecc71",  # Green
    }
    return colors.get(severity, "#95a5a6")
