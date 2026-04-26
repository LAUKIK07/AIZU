"""Analyze violation dependencies - show root causes and cascading effects."""
from ir.verifier import Violation
from typing import List, Dict


def analyze_dependencies(violations: List[Violation]) -> Dict:
    """Build dependency map showing root cause → cascading violations."""
    if not violations:
        return {"chains": [], "root_causes": {}}

    # Group by common patterns
    aspirate_issues = [v for v in violations if "ASPIRATE" in v.type or "NO_TIP" in v.type]
    dispense_issues = [v for v in violations if "DISPENSE" in v.type or "NO_TIP" in v.type]
    contamination_issues = [v for v in violations if "CONTAMINATION" in v.type]
    overflow_issues = [v for v in violations if "OVERFLOW" in v.type]

    chains = []

    # Pattern: Missing pick_up_tip
    if aspirate_issues and dispense_issues:
        chains.append({
            "root_cause": "Missing pick_up_tip() call",
            "reason": "Pipette state tracking shows no tip loaded",
            "cascading_violations": [
                "ASPIRATE_NO_TIP: Pipette tries to draw without tip",
                "DISPENSE_NO_TIP: Pipette tries to dispense without tip"
            ],
            "impact": "$500K+ sample loss (shaft + destination contamination)",
            "fix": "Add pick_up_tip() before transfer()",
            "severity": "CRITICAL"
        })

    # Pattern: Cross contamination
    if contamination_issues:
        chains.append({
            "root_cause": "Same tip used across multiple reagents",
            "reason": "Tip state not reset between transfers",
            "cascading_violations": [
                "CROSS_CONTAMINATION: Multiple reagents on same tip",
                "Downstream reactions: All samples contain mixed reagents"
            ],
            "impact": "$250K+ (reaction chemistry corrupted)",
            "fix": "Drop and pick up fresh tip between reagent changes",
            "severity": "CRITICAL"
        })

    # Pattern: Overflow
    if overflow_issues:
        chains.append({
            "root_cause": "Well volume exceeds capacity",
            "reason": "Dispense volume not validated against well max volume",
            "cascading_violations": [
                "WELL_OVERFLOW: Liquid spills on deck",
                "Equipment damage: Pipette tip wear, motor issues",
                "Cross-contamination: Spillage contacts adjacent wells"
            ],
            "impact": "$100K+ (equipment damage + batch loss)",
            "fix": "Validate dispense volume ≤ (max_volume - current_volume)",
            "severity": "HIGH"
        })

    return {
        "chains": chains,
        "total_chains": len(chains),
        "root_causes": len(set(c["root_cause"] for c in chains))
    }


def get_recommended_fix(violation_type: str) -> str:
    """Get recommended fix for a violation type."""
    fixes = {
        "ASPIRATE_NO_TIP": "Add pick_up_tip() before aspirate",
        "DISPENSE_NO_TIP": "Add pick_up_tip() before dispense",
        "CROSS_CONTAMINATION": "Drop tip and pick_up_tip() after each reagent change",
        "WELL_OVERFLOW": "Check well capacity before dispense",
        "PIPETTE_RANGE": "Use appropriate pipette size for volume",
        "DROP_WITH_LIQUID": "Drop tip only after dispensing all liquid",
    }
    return fixes.get(violation_type, "Check protocol logic")
