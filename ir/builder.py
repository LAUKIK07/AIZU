from ir.dag import ProtocolDAG, DagNode, OpKind
from typing import Dict


def build_dag(grounded: Dict) -> ProtocolDAG:
    dag = ProtocolDAG()
    deck = grounded["deck"]
    actions = grounded["actions"]

    lw_nodes: Dict[str, str] = {}
    last_lw_id = None

    # Load labware nodes — control chain only
    for alias, info in deck.items():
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

    # Load instrument nodes
    prev_id = last_lw_id
    for inst_name, mount, tipracks, mn, mx in [
        ("p20_single_gen2",  "left",  ["tiprack_20"],  1.0,  20.0),
        ("p300_single_gen2", "right", ["tiprack_300"], 30.0, 300.0),
    ]:
        n = DagNode(
            kind=OpKind.LOAD_INSTRUMENT,
            lw_name=inst_name,
            inst_mount=mount,
            tipracks=tipracks,
            inst_min=mn,
            inst_max=mx,
        )
        nid = dag.add_node(n)
        if prev_id:
            dag.add_edge(prev_id, nid, "control")
        prev_id = nid

    last_inst_id = prev_id
    last_op: Dict[str, str] = {
        "p20_single_gen2":  last_inst_id,
        "p300_single_gen2": last_inst_id,
    }

    for action in actions:
        if action["action_type"] not in ("transfer", "mix", "delay", "comment"):
            continue

        vol = action.get("volume_ul") or 10.0
        pipette = "p20_single_gen2" if vol <= 20.0 else "p300_single_gen2"
        prev_node = last_op[pipette]

        if action["action_type"] == "transfer":
            src = action.get("source")
            dst = action.get("destination")
            reagent = action.get("reagent")

            # PickUpTip
            put = DagNode(kind=OpKind.PICK_UP_TIP, pipette=pipette)
            put_id = dag.add_node(put)
            dag.add_edge(prev_node, put_id, "control")

            # Aspirate — control only, no labware data edges (avoids cycles)
            asp = DagNode(kind=OpKind.ASPIRATE, pipette=pipette,
                          volume_ul=vol, source=src, reagent=reagent)
            asp_id = dag.add_node(asp)
            dag.add_edge(put_id, asp_id, "control")

            # Dispense
            disp = DagNode(kind=OpKind.DISPENSE, pipette=pipette,
                           volume_ul=vol, dest=dst, reagent=reagent)
            disp_id = dag.add_node(disp)
            dag.add_edge(asp_id, disp_id, "control")
            dag.add_edge(asp_id, disp_id, "data")  # liquid: asp -> disp only

            # Mix
            mix = DagNode(kind=OpKind.MIX, pipette=pipette,
                          volume_ul=min(vol, 15.0), dest=dst, reps=3)
            mix_id = dag.add_node(mix)
            dag.add_edge(disp_id, mix_id, "control")

            # DropTip
            drt = DagNode(kind=OpKind.DROP_TIP, pipette=pipette)
            drt_id = dag.add_node(drt)
            dag.add_edge(mix_id, drt_id, "control")

            last_op[pipette] = drt_id

        elif action["action_type"] == "mix":
            dst = action.get("destination") or action.get("source")
            mix = DagNode(kind=OpKind.MIX, pipette=pipette,
                          volume_ul=vol, dest=dst, reps=3)
            mix_id = dag.add_node(mix)
            dag.add_edge(prev_node, mix_id, "control")
            last_op[pipette] = mix_id

        elif action["action_type"] == "delay":
            delay = DagNode(kind=OpKind.DELAY, message="Wait")
            delay_id = dag.add_node(delay)
            dag.add_edge(prev_node, delay_id, "control")
            last_op[pipette] = delay_id

        elif action["action_type"] == "comment":
            c = DagNode(kind=OpKind.COMMENT, message=action.get("reagent", ""))
            c_id = dag.add_node(c)
            dag.add_edge(prev_node, c_id, "control")
            last_op[pipette] = c_id

    return dag
