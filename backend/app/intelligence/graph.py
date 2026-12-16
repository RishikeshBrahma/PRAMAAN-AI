import networkx as nx

from app.intelligence.schemas import Graph


class EvidenceGraph:
    """Dependency edges point from inputs to dependants. Other links cannot drive invalidation."""
    def __init__(self):
        self.dependencies = nx.DiGraph()
        self.links: list[dict] = []

    def node(self, key: str, kind: str, **attributes) -> None:
        self.dependencies.add_node(key, kind=kind, **attributes)

    def depends(self, parent: str, child: str) -> None:
        if parent not in self.dependencies or child not in self.dependencies:
            raise ValueError('Dependency nodes must exist')
        self.dependencies.add_edge(parent, child)
        if not nx.is_directed_acyclic_graph(self.dependencies):
            self.dependencies.remove_edge(parent, child)
            raise ValueError('Dependency cycle')

    def link(self, source: str, target: str, kind: str) -> None:
        if source not in self.dependencies or target not in self.dependencies:
            raise ValueError('Link nodes must exist')
        self.links.append({'source': source, 'target': target, 'kind': kind})

    def invalidate(self, key: str) -> set[str]:
        return nx.descendants(self.dependencies, key)

    def export(self) -> Graph:
        nodes = [{'id': k, **v} for k, v in sorted(self.dependencies.nodes(data=True))]
        edges = [{'source': a, 'target': b, 'kind': 'depends'} for a, b in sorted(self.dependencies.edges())]
        return Graph(nodes=nodes, edges=edges + self.links)
