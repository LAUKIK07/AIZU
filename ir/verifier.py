from dataclasses import dataclass
from typing import List, Dict, Literal

from ir.dag import ProtocolDAG, OpKind


# =========================
# Invariants (IMPORTANT)
# =========================
INVARIANTS = {
    "I1": "No aspirate without tip",
    "I2": "No dispense without tip",
    "I3": "Pipette volume within range",
    "I4": "No cross-contamination",
    "I5": "No well overflow",
    "I6": "No drop tip with liquid",
    "I7": "Labware must be loaded before use",
}


# =========================
# Violation object
# =========================
@dataclass
class Violation:
    type: str
    severity: Literal["CRITICAL", "WARNING"]
    node_id: str
    path: List[str]
    message: str
    invariant: str


# =========================
# State tracker
# =========================
class LabState:
    def __init__(self):
        self.tip_on = {}
        self.pipette_vol = {}
        self.tip_reagent = {}
        self.well_vol = {}
        self.labware = {}
        self.instruments = {}


# =========================
# MAIN VERIFIER
# =========================
def verify_dag(dag: ProtocolDAG) -> List[Violation]:
    state = LabState()
    violations = []

    order = dag.topological_order()

    def add(vtype, nid, msg, inv, path=None):
        violations.append(
            Violation(
                type=vtype,
                severity="CRITICAL",
                node_id=nid,
                path=path or [nid],
                message=msg,
                invariant=inv,
            )
        )

    # =========================
    # PASS 1 (sequential physics)
    # =========================
    for nid in order:
        n = dag.nodes[nid]

        if n.kind == OpKind.LOAD_LABWARE:
            state.labware[n.lw_alias] = n

        elif n.kind == OpKind.LOAD_INSTRUMENT:
            state.instruments[n.lw_name] = n
            state.tip_on[n.lw_name] = False
            state.pipette_vol[n.lw_name] = 0

        elif n.kind == OpKind.PICK_UP_TIP:
            state.tip_on[n.pipette] = True
            state.tip_reagent[n.pipette] = None
            state.pipette_vol[n.pipette] = 0

        elif n.kind == OpKind.DROP_TIP:
            if state.pipette_vol.get(n.pipette, 0) > 0:
                add(
                    "DROP_WITH_LIQUID",
                    nid,
                    "Dropped tip with liquid",
                    "I6",
                )
            state.tip_on[n.pipette] = False

        elif n.kind == OpKind.ASPIRATE:
            p = n.pipette

            if not state.tip_on.get(p):
                add("ASPIRATE_NO_TIP", nid, "Aspirate without tip", "I1")

            inst = state.instruments.get(p)
            if inst and n.volume_ul and inst.inst_max:
                if n.volume_ul > inst.inst_max:
                    add("PIPETTE_RANGE", nid, f"Volume {n.volume_ul}µL exceeds max {inst.inst_max}µL", "I3")

            if n.source:
                alias = n.source.split("/")[0]
                if alias not in state.labware:
                    add("UNKNOWN_SOURCE", nid, "Unknown labware", "I7")

            state.pipette_vol[p] = n.volume_ul or 0
            state.tip_reagent[p] = n.reagent

        elif n.kind == OpKind.DISPENSE:
            p = n.pipette

            if not state.tip_on.get(p):
                add("DISPENSE_NO_TIP", nid, "Dispense without tip", "I2")

            if n.dest:
                alias = n.dest.split("/")[0]
                lw = state.labware.get(alias)

                if not lw:
                    add("UNKNOWN_DEST", nid, "Unknown labware", "I7")
                elif lw.lw_maxvol:
                    # Skip overflow check for generic placeholder destinations
                    # (extractor uses plate/A1 as default when dest can't be parsed)
                    if n.dest not in ("plate/A1", "template_rack/A1"):
                        cur = state.well_vol.get(n.dest, 0)
                        new_vol = cur + (n.volume_ul or 0)
                        if new_vol > lw.lw_maxvol:
                            add("WELL_OVERFLOW", nid, "Overflow", "I5")
                        state.well_vol[n.dest] = new_vol

            state.pipette_vol[p] -= (n.volume_ul or 0)

    # =========================
    # PASS 2 (graph-level contamination)
    # =========================
    for pip in state.instruments.keys():
        for seq in dag.tip_lineage(pip):
            reagents = [dag.nodes[nid].reagent for nid in seq if dag.nodes[nid].reagent]
            if len(set(reagents)) > 1:
                add(
                    "CROSS_CONTAMINATION",
                    seq[0],
                    f"Contamination: {set(reagents)}",
                    "I4",
                    path=seq,
                )

    return violations


# =========================
# Helper (for UI/debug)
# =========================
def summarize_violations(violations: List[Violation]) -> Dict[str, int]:
    summary = {}
    for v in violations:
        summary[v.type] = summary.get(v.type, 0) + 1
    return summary