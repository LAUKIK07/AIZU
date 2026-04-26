"""
Extracts a ProtocolDAG directly from an Opentrons Python script.
Handles both direct calls (m300.aspirate) and indirect (pip.aspirate inside functions).
"""
import ast
from ir.dag import ProtocolDAG, DagNode, OpKind
from protocolir.grounder import DECK_DEFAULTS
from typing import Dict, Optional
import uuid


# Known pipette method names
TIP_METHODS = {"pick_up_tip", "drop_tip"}
LIQUID_METHODS = {"aspirate", "dispense", "mix", "transfer", "distribute", "consolidate"}
ALL_PIPETTE_METHODS = TIP_METHODS | LIQUID_METHODS

# Instrument name -> (min, max)
INSTRUMENT_RANGES = {
    "p20_single_gen2":   (1.0,   20.0),
    "p20_multi_gen2":    (1.0,   20.0),
    "p300_single_gen2":  (30.0,  300.0),
    "p300_multi_gen2":   (30.0,  300.0),
    "p1000_single_gen2": (100.0, 1000.0),
}


def extract_dag_from_script(code: str) -> ProtocolDAG:
    dag = ProtocolDAG()

    # ── Load labware nodes ────────────────────────────────────────────────
    lw_nodes: Dict[str, str] = {}
    last_lw_id = None
    for alias, info in DECK_DEFAULTS.items():
        if "labware" not in info:
            continue
        n = DagNode(
            kind=OpKind.LOAD_LABWARE,
            lw_name=info["labware"],
            lw_slot=info["slot"],
            lw_alias=alias,
            lw_maxvol=info.get("max_volume_ul"),
        )
        nid = dag.add_node(n)
        lw_nodes[alias] = nid
        if last_lw_id:
            dag.add_edge(last_lw_id, nid, "control")
        last_lw_id = nid

    # ── Load instrument nodes ─────────────────────────────────────────────
    prev_id = last_lw_id
    for inst_name, (mn, mx) in INSTRUMENT_RANGES.items():
        n = DagNode(
            kind=OpKind.LOAD_INSTRUMENT,
            lw_name=inst_name,
            inst_min=mn,
            inst_max=mx,
        )
        nid = dag.add_node(n)
        if prev_id:
            dag.add_edge(prev_id, nid, "control")
        prev_id = nid

    last_inst_id = prev_id

    # ── Parse AST ─────────────────────────────────────────────────────────
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return dag

    # Pass 1: detect pipette variable names from load_instrument calls
    # e.g. m300 = ctx.load_instrument('p300_multi_gen2', ...)
    pipette_vars: Dict[str, str] = {}  # var -> instrument_name
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            if isinstance(node.value, ast.Call):
                func = node.value.func
                if isinstance(func, ast.Attribute) and func.attr == "load_instrument":
                    args = node.value.args
                    if args and isinstance(args[0], ast.Constant):
                        inst_name = args[0].value
                        for target in node.targets:
                            if isinstance(target, ast.Name):
                                pipette_vars[target.id] = inst_name

    # If none found, use common defaults
    if not pipette_vars:
        pipette_vars = {
            "p20": "p20_single_gen2",
            "p300": "p300_single_gen2",
            "p1000": "p1000_single_gen2",
            "m300": "p300_multi_gen2",
            "pip": "p300_multi_gen2",  # generic var
        }
    else:
        # Always add 'pip' as alias for the most common instrument found
        if "pip" not in pipette_vars and pipette_vars:
            # default pip to first instrument found
            pipette_vars["pip"] = list(pipette_vars.values())[0]

    def resolve_pipette(var: str) -> str:
        return pipette_vars.get(var, "p300_multi_gen2")

    # last_op tracks last DAG node per pipette
    last_op: Dict[str, str] = {inst: last_inst_id for inst in set(pipette_vars.values())}
    last_op["__any__"] = last_inst_id  # fallback

    def get_prev(pipette: str) -> str:
        return last_op.get(pipette, last_inst_id)

    def set_prev(pipette: str, nid: str):
        last_op[pipette] = nid
        last_op["__any__"] = nid

    # Pass 2: walk all Expr nodes for pipette method calls
    # Use lineno order (ast.walk is unordered, so collect + sort)
    all_calls = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            call = node.value
            if isinstance(call.func, ast.Attribute):
                method = call.func.attr
                if method in ALL_PIPETTE_METHODS:
                    obj = call.func.value
                    var_name = obj.id if isinstance(obj, ast.Name) else "pip"
                    all_calls.append((getattr(node, 'lineno', 0), method, var_name, call))

    all_calls.sort(key=lambda x: x[0])

    for lineno, method, var_name, call in all_calls:
        pipette = resolve_pipette(var_name)
        prev_node = get_prev(pipette)

        if method == "pick_up_tip":
            n = DagNode(kind=OpKind.PICK_UP_TIP, pipette=pipette)
            nid = dag.add_node(n)
            dag.add_edge(prev_node, nid, "control")
            set_prev(pipette, nid)

        elif method == "drop_tip":
            n = DagNode(kind=OpKind.DROP_TIP, pipette=pipette)
            nid = dag.add_node(n)
            dag.add_edge(prev_node, nid, "control")
            set_prev(pipette, nid)

        elif method == "aspirate":
            vol = _get_vol(call, 0)
            n = DagNode(kind=OpKind.ASPIRATE, pipette=pipette,
                        volume_ul=vol, source="reservoir/A1")
            nid = dag.add_node(n)
            dag.add_edge(prev_node, nid, "control")
            set_prev(pipette, nid)

        elif method == "dispense":
            vol = _get_vol(call, 0)
            n = DagNode(kind=OpKind.DISPENSE, pipette=pipette,
                        volume_ul=vol, dest="waste/A1")
            nid = dag.add_node(n)
            dag.add_edge(prev_node, nid, "control")
            set_prev(pipette, nid)

        elif method == "mix":
            vol = _get_vol(call, 1)
            n = DagNode(kind=OpKind.MIX, pipette=pipette,
                        volume_ul=vol, reps=3)
            nid = dag.add_node(n)
            dag.add_edge(prev_node, nid, "control")
            set_prev(pipette, nid)

        elif method in ("transfer", "distribute", "consolidate"):
            vol = _get_vol(call, 0)
            new_tip = _get_kwarg(call, "new_tip") or "always"

            if new_tip != "never":
                put = DagNode(kind=OpKind.PICK_UP_TIP, pipette=pipette)
                put_id = dag.add_node(put)
                dag.add_edge(prev_node, put_id, "control")
                prev_node = put_id

            asp = DagNode(kind=OpKind.ASPIRATE, pipette=pipette,
                          volume_ul=vol, source="reservoir/A1")
            asp_id = dag.add_node(asp)
            dag.add_edge(prev_node, asp_id, "control")

            disp = DagNode(kind=OpKind.DISPENSE, pipette=pipette,
                           volume_ul=vol, dest="waste/A1")
            disp_id = dag.add_node(disp)
            dag.add_edge(asp_id, disp_id, "control")
            dag.add_edge(asp_id, disp_id, "data")

            if new_tip != "never":
                drt = DagNode(kind=OpKind.DROP_TIP, pipette=pipette)
                drt_id = dag.add_node(drt)
                dag.add_edge(disp_id, drt_id, "control")
                set_prev(pipette, drt_id)
            else:
                set_prev(pipette, disp_id)

    return dag


def _get_vol(call: ast.Call, pos: int) -> Optional[float]:
    if len(call.args) > pos and isinstance(call.args[pos], ast.Constant):
        try:
            return float(call.args[pos].value)
        except (TypeError, ValueError):
            pass
    return None


def _get_kwarg(call: ast.Call, key: str) -> Optional[str]:
    for kw in call.keywords:
        if kw.arg == key and isinstance(kw.value, ast.Constant):
            return kw.value.value
    return None
