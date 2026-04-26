import networkx as nx
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from ir.dag import ProtocolDAG, OpKind


def build_contamination_graph(dag: ProtocolDAG) -> nx.DiGraph:
    G = nx.DiGraph()
    tip_reagent = {}
    seen_tip_reagents = {}

    for nid in dag._order:
        n = dag.nodes[nid]
        if n.kind == OpKind.PICK_UP_TIP:
            tip_reagent[n.pipette] = None
            seen_tip_reagents[n.pipette] = set()
        elif n.kind == OpKind.DROP_TIP:
            tip_reagent.pop(n.pipette, None)
        elif n.kind == OpKind.ASPIRATE:
            tip_reagent[n.pipette] = n.reagent
            if n.reagent and n.pipette in seen_tip_reagents:
                seen_tip_reagents[n.pipette].add(n.reagent)
            if n.source:
                G.add_node(n.source, type="source")
        elif n.kind == OpKind.DISPENSE:
            pip = n.pipette
            contaminated = len(seen_tip_reagents.get(pip, set())) > 1
            src = tip_reagent.get(pip)
            if n.dest:
                G.add_node(n.dest, type="dest")
                src_node = n.source or "unknown_src"
                G.add_node(src_node)
                G.add_edge(src_node, n.dest,
                           reagent=src or "unknown",
                           contaminated=contaminated)
    return G


def plot_contamination_graph(G: nx.DiGraph, save_path="/tmp/contamination.png"):
    plt.figure(figsize=(12, 7))
    pos = nx.spring_layout(G, seed=42, k=2)
    safe = [(u,v) for u,v,d in G.edges(data=True) if not d.get("contaminated")]
    bad  = [(u,v) for u,v,d in G.edges(data=True) if d.get("contaminated")]
    nx.draw_networkx_nodes(G, pos, node_color="#4A90D9", node_size=600, alpha=0.9)
    nx.draw_networkx_labels(G, pos, font_size=7, font_color="white", font_weight="bold")
    nx.draw_networkx_edges(G, pos, edgelist=safe, edge_color="#2ECC71", arrows=True, arrowsize=20, width=2)
    nx.draw_networkx_edges(G, pos, edgelist=bad,  edge_color="#E74C3C", arrows=True, arrowsize=20, width=3, style="dashed")
    plt.title("Well Transfer Graph\nRed = Contamination Risk   Green = Safe", fontsize=13, fontweight="bold")
    plt.axis("off")
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close()
    return save_path
