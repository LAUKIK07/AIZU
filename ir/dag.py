from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Dict, List, Optional, Set, Literal, Any
import json
import uuid


class OpKind(str, Enum):
    LOAD_LABWARE = "LoadLabware"
    LOAD_INSTRUMENT = "LoadInstrument"
    PICK_UP_TIP = "PickUpTip"
    DROP_TIP = "DropTip"
    ASPIRATE = "Aspirate"
    DISPENSE = "Dispense"
    MIX = "Mix"
    DELAY = "Delay"
    COMMENT = "Comment"


@dataclass
class DagNode:
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    kind: OpKind = OpKind.COMMENT

    pipette: Optional[str] = None
    volume_ul: Optional[float] = None
    source: Optional[str] = None
    dest: Optional[str] = None
    reagent: Optional[str] = None
    reps: Optional[int] = None

    lw_name: Optional[str] = None
    lw_slot: Optional[int] = None
    lw_alias: Optional[str] = None
    lw_maxvol: Optional[float] = None

    inst_min: Optional[float] = None
    inst_max: Optional[float] = None
    inst_mount: Optional[str] = None
    tipracks: List[str] = field(default_factory=list)

    message: Optional[str] = None
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DagEdge:
    src: str
    dst: str
    kind: Literal["control", "data"] = "control"
    label: Optional[str] = None


class ProtocolDAG:
    def __init__(self, name: str = "ProtocolIR-DAG"):
        self.name = name
        self.nodes: Dict[str, DagNode] = {}
        self.edges: List[DagEdge] = []
        self._order: List[str] = []

    def add_node(self, node: DagNode) -> str:
        if node.id in self.nodes:
            node.id = str(uuid.uuid4())[:8]
        self.nodes[node.id] = node
        self._order.append(node.id)
        return node.id

    def add_edge(
        self,
        src: str,
        dst: str,
        kind: Literal["control", "data"] = "control",
        label: Optional[str] = None,
    ) -> None:
        if src not in self.nodes:
            raise KeyError(f"Edge source not found: {src}")
        if dst not in self.nodes:
            raise KeyError(f"Edge destination not found: {dst}")
        self.edges.append(DagEdge(src=src, dst=dst, kind=kind, label=label))

    def predecessors(self, nid: str) -> List[DagNode]:
        return [self.nodes[e.src] for e in self.edges if e.dst == nid]

    def successors(self, nid: str) -> List[DagNode]:
        return [self.nodes[e.dst] for e in self.edges if e.src == nid]

    def predecessor_ids(self, nid: str) -> List[str]:
        return [e.src for e in self.edges if e.dst == nid]

    def successor_ids(self, nid: str) -> List[str]:
        return [e.dst for e in self.edges if e.src == nid]

    def topological_order(self) -> List[str]:
        in_deg = {nid: 0 for nid in self.nodes}

        for e in self.edges:
            in_deg[e.dst] += 1

        queue = [nid for nid in self._order if in_deg[nid] == 0]
        result: List[str] = []

        while queue:
            nid = queue.pop(0)
            result.append(nid)

            for e in self.edges:
                if e.src == nid:
                    in_deg[e.dst] -= 1
                    if in_deg[e.dst] == 0:
                        queue.append(e.dst)

        if len(result) != len(self.nodes):
            cycle_nodes = [nid for nid, d in in_deg.items() if d > 0]
            raise ValueError(f"Protocol DAG contains a cycle: {cycle_nodes}")

        return result

    def all_paths(self, src: str, dst: str) -> List[List[str]]:
        if src not in self.nodes or dst not in self.nodes:
            return []

        paths: List[List[str]] = []
        stack = [(src, [src])]

        while stack:
            node, path = stack.pop()

            if node == dst:
                paths.append(path)
                continue

            for nxt in self.successor_ids(node):
                if nxt not in path:
                    stack.append((nxt, path + [nxt]))

        return paths

    def tip_lineage(self, pipette: str) -> List[List[str]]:
        sequences: List[List[str]] = []
        current: List[str] = []
        tip_active = False

        for nid in self._order:
            n = self.nodes[nid]

            if n.pipette != pipette:
                continue

            if n.kind == OpKind.PICK_UP_TIP:
                if current:
                    sequences.append(current)
                current = []
                tip_active = True

            elif n.kind == OpKind.DROP_TIP:
                if current:
                    sequences.append(current)
                current = []
                tip_active = False

            elif n.kind == OpKind.ASPIRATE:
                if tip_active:
                    current.append(nid)

        if current:
            sequences.append(current)

        return sequences

    def liquid_provenance(self, well: str) -> Set[str]:
        reagents: Set[str] = set()

        for nid in self._order:
            n = self.nodes[nid]
            if n.kind == OpKind.DISPENSE and n.dest == well and n.reagent:
                reagents.add(n.reagent)

        return reagents

    def parallel_groups(self) -> List[List[str]]:
        order = self.topological_order()
        depth: Dict[str, int] = {}

        for nid in order:
            preds = self.predecessor_ids(nid)
            depth[nid] = max((depth[p] for p in preds), default=-1) + 1

        groups: Dict[int, List[str]] = {}
        for nid, d in depth.items():
            groups.setdefault(d, []).append(nid)

        return [groups[d] for d in sorted(groups)]

    def nodes_by_kind(self, kind: OpKind) -> List[DagNode]:
        return [n for n in self.nodes.values() if n.kind == kind]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "nodes": [
                {
                    **asdict(n),
                    "kind": n.kind.value,
                }
                for n in self.nodes.values()
            ],
            "edges": [asdict(e) for e in self.edges],
            "order": self._order,
        }

    def save_json(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProtocolDAG":
        dag = cls(name=data.get("name", "ProtocolIR-DAG"))

        for raw in data.get("nodes", []):
            raw = dict(raw)
            raw["kind"] = OpKind(raw["kind"])
            node = DagNode(**raw)
            dag.nodes[node.id] = node

        dag.edges = [DagEdge(**e) for e in data.get("edges", [])]
        dag._order = data.get("order", list(dag.nodes.keys()))

        return dag

    @classmethod
    def load_json(cls, path: str) -> "ProtocolDAG":
        with open(path, "r", encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


if __name__ == "__main__":
    dag = ProtocolDAG("smoke-test")

    p = dag.add_node(DagNode(kind=OpKind.LOAD_INSTRUMENT, lw_name="p300_single_gen2"))
    pick = dag.add_node(DagNode(kind=OpKind.PICK_UP_TIP, pipette="p300_single_gen2"))
    asp = dag.add_node(
        DagNode(
            kind=OpKind.ASPIRATE,
            pipette="p300_single_gen2",
            volume_ul=50,
            source="reservoir/A1",
            reagent="buffer",
        )
    )
    disp = dag.add_node(
        DagNode(
            kind=OpKind.DISPENSE,
            pipette="p300_single_gen2",
            volume_ul=50,
            dest="plate/A1",
            reagent="buffer",
        )
    )
    drop = dag.add_node(DagNode(kind=OpKind.DROP_TIP, pipette="p300_single_gen2"))

    dag.add_edge(p, pick)
    dag.add_edge(pick, asp)
    dag.add_edge(asp, disp, "data", "liquid")
    dag.add_edge(disp, drop)

    print("Topological order:", dag.topological_order())
    print("Tip lineage:", dag.tip_lineage("p300_single_gen2"))
    print("Parallel groups:", dag.parallel_groups())
    print("DAG smoke test passed.")