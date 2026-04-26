"""
Repair a ProtocolDAG by inserting missing PickUpTip/DropTip nodes.
"""
from ir.dag import ProtocolDAG, DagNode, OpKind
from ir.verifier import Violation
from typing import List
import uuid


def repair_dag(dag: ProtocolDAG, violations: List[Violation]) -> ProtocolDAG:
    violated_ids = {v.node_id for v in violations
                    if v.type in ("ASPIRATE_NO_TIP", "DISPENSE_NO_TIP")}
    if not violated_ids:
        return dag

    new_order = []
    tip_state = {n.pipette: False for n in dag.nodes.values() if n.pipette}

    for nid in dag._order:
        n = dag.nodes[nid]
        if n.kind == OpKind.PICK_UP_TIP:
            tip_state[n.pipette] = True
            new_order.append(nid)
        elif n.kind == OpKind.DROP_TIP:
            tip_state[n.pipette] = False
            new_order.append(nid)
        elif n.kind == OpKind.ASPIRATE and nid in violated_ids:
            pip = n.pipette
            if not tip_state.get(pip):
                put = DagNode(kind=OpKind.PICK_UP_TIP, pipette=pip)
                put.id = str(uuid.uuid4())[:8]
                dag.nodes[put.id] = put
                new_order.append(put.id)
                tip_state[pip] = True
            new_order.append(nid)
        elif n.kind == OpKind.DISPENSE and nid in violated_ids:
            pip = n.pipette
            new_order.append(nid)
            drt = DagNode(kind=OpKind.DROP_TIP, pipette=pip)
            drt.id = str(uuid.uuid4())[:8]
            dag.nodes[drt.id] = drt
            new_order.append(drt.id)
            tip_state[pip] = False
        else:
            new_order.append(nid)

    dag._order = new_order
    dag.edges = []
    for i in range(1, len(new_order)):
        dag.add_edge(new_order[i-1], new_order[i], "control")
    return dag
