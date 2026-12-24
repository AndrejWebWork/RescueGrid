"""Graph bottlenecks. These are structural centralities, not damage findings."""

from __future__ import annotations

import networkx as nx

from app.domain.models import Network


def critical_edges(network: Network, limit: int = 8) -> list[dict]:
    graph = nx.Graph()
    for node in network.nodes:
        graph.add_node(node.id)
    for edge in network.edges:
        if graph.has_edge(edge.from_node, edge.to_node):
            continue
        graph.add_edge(edge.from_node, edge.to_node, id=edge.id, bridge=edge.bridge, domain=edge.failure_domain)
    if graph.number_of_edges() == 0:
        return []
    # Exact betweenness on a city extract is too slow for a map request.
    if graph.number_of_nodes() > 1200:
        scores = nx.edge_betweenness_centrality(graph, k=64, normalized=True, seed=1)
    else:
        scores = nx.edge_betweenness_centrality(graph, normalized=True)
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:limit]
    rows = []
    for (src, dst), score in ranked:
        data = graph.edges[src, dst]
        rows.append(
            {
                "edge_id": data["id"],
                "from_node": src,
                "to_node": dst,
                "betweenness": round(float(score), 4),
                "bridge_flag": bool(data["bridge"]),
                "failure_domain": data["domain"],
                "interpretation": (
                    "High betweenness on this schematic graph. "
                    "Not a structural inspection and not a closure recommendation."
                ),
            }
        )
    return rows
