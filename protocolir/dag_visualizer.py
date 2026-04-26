"""DAG visualization - show protocol structure with violation highlighting."""
import networkx as nx
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from ir.dag import ProtocolDAG, OpKind
from typing import Set


def plot_dag(dag: ProtocolDAG, violation_nodes: Set[str] = None, save_path="/tmp/dag.png"):
    """Plot protocol DAG with violations highlighted."""
    if violation_nodes is None:
        violation_nodes = set()

    G = nx.DiGraph()

    # Add nodes with labels
    node_labels = {}
    node_colors = []
    node_sizes = []

    for nid in dag.nodes:
        node = dag.nodes[nid]
        label = f"{node.kind.name}"
        if node.lw_alias:
            label += f"\n{node.lw_alias}"

        G.add_node(nid)
        node_labels[nid] = label

        # Color by violation status
        if nid in violation_nodes:
            node_colors.append("#e74c3c")  # Red for violations
            node_sizes.append(800)
        else:
            node_colors.append("#4A90D9")  # Blue for safe
            node_sizes.append(600)

    # Add edges
    for edge in dag.edges:
        G.add_edge(edge.src, edge.dst)

    # Layout
    plt.figure(figsize=(14, 10))
    pos = nx.spring_layout(G, k=2, iterations=50, seed=42)

    # Draw
    nx.draw_networkx_nodes(G, pos, node_color=node_colors, node_size=node_sizes, alpha=0.9)
    nx.draw_networkx_edges(G, pos, edge_color="#666666", arrows=True, arrowsize=15, width=1.5, alpha=0.6)
    nx.draw_networkx_labels(G, pos, node_labels, font_size=7, font_weight="bold")

    plt.title("Protocol DAG - Operation Flow\n🔴 Red = Violations  🔵 Blue = Safe", fontsize=14, fontweight="bold")
    plt.axis("off")
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close()

    return save_path


def get_violation_nodes(dag: ProtocolDAG, violations) -> Set[str]:
    """Get node IDs that have violations."""
    violation_nodes = set()
    for v in violations:
        # Try to find node associated with violation
        # This is a simplified mapping - expand as needed
        for nid in dag.nodes:
            node = dag.nodes[nid]
            if v.type in ["ASPIRATE_NO_TIP", "DISPENSE_NO_TIP"]:
                if node.kind in [OpKind.ASPIRATE, OpKind.DISPENSE]:
                    violation_nodes.add(nid)
    return violation_nodes
