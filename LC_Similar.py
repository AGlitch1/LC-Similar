import argparse
import json
from collections import deque
import requests
import networkx as nx
from pyvis.network import Network

GRAPHQL_URL = "https://leetcode.com/graphql"

QUERY = """
query questionData($titleSlug: String!) {
  question(titleSlug: $titleSlug) {
    titleSlug
    similarQuestions
  }
}
"""

def fetch_similar_slugs(slug: str, session: requests.Session) -> list[str]:
    payload = {"query": QUERY, "variables": {"titleSlug": slug}}
    headers = {
        "Content-Type": "application/json",
        "Referer": f"https://leetcode.com/problems/{slug}/",
        "User-Agent": "Mozilla/5.0",
    }

    r = session.post(GRAPHQL_URL, headers=headers, json=payload, timeout=15)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} for slug={slug}")

    data = r.json()
    if "errors" in data:
        raise RuntimeError(f"GraphQL error for slug={slug}: {data['errors']}")

    q = data.get("data", {}).get("question")
    if not q:
        raise RuntimeError(f"Problem not found: {slug}")

    sim_raw = q.get("similarQuestions")
    sim_list = json.loads(sim_raw) if sim_raw else []
    return [x["titleSlug"] for x in sim_list if isinstance(x, dict) and "titleSlug" in x]


def build_graph_and_distance(seeds: list[str], max_depth: int, max_nodes: int):
    """
    Directed BFS crawl:
      u -> v means u lists v as similar.

    Returns:
      G: nx.DiGraph
      dist: dict[node] = min distance from ANY seed
    """
    G = nx.DiGraph()
    dist: dict[str, int] = {}
    visited: set[str] = set()
    q = deque()

    for s in seeds:
        s = s.strip()
        if not s:
            continue
        q.append((s, 0))
        dist[s] = 0
        G.add_node(s)

    with requests.Session() as session:
        while q and G.number_of_nodes() < max_nodes:
            slug, d = q.popleft()
            if slug in visited:
                continue
            visited.add(slug)

            if d >= max_depth:
                continue

            try:
                similars = fetch_similar_slugs(slug, session=session)
            except Exception as e:
                print(f"[SKIP] {slug}  reason: {e}")
                continue

            for sim_slug in similars:
                if G.number_of_nodes() >= max_nodes:
                    break

                G.add_node(sim_slug)
                G.add_edge(slug, sim_slug)

                nd = d + 1
                if sim_slug not in dist or nd < dist[sim_slug]:
                    dist[sim_slug] = nd

                if sim_slug not in visited and nd <= max_depth:
                    q.append((sim_slug, nd))

    return G, dist


def print_ranking(G: nx.DiGraph, dist: dict[str, int], seeds_set: set[str], top: int, include_seeds: bool):
    in_deg = dict(G.in_degree())
    rows = []
    for node in G.nodes():
        if (not include_seeds) and (node in seeds_set):
            continue
        d = dist.get(node, 10**9)
        if d >= 10**9:
            continue
        rows.append((node, d, in_deg.get(node, 0)))

    rows.sort(key=lambda x: (x[1], -x[2], x[0]))

    print(f"{'rank':>4}  {'minDist':>7}  {'inDeg':>5}  slug")
    print("-" * 60)
    for i, (slug, d, indeg) in enumerate(rows[:top], start=1):
        print(f"{i:>4}  {d:>7}  {indeg:>5}  {slug}")


def visualize_pyvis(G: nx.DiGraph, dist: dict[str, int], seeds_set: set[str], out_html: str):
    """
    Interactive HTML graph:
      - node size ~ in-degree
      - node color ~ distance (depth)
      - seed nodes highlighted
    """
    net = Network(height="800px", width="100%", directed=True, notebook=False, bgcolor="#0b0f14", font_color="#e6edf3")
    net.barnes_hut(gravity=-20000, central_gravity=0.3, spring_length=110, spring_strength=0.03, damping=0.4)

    in_deg = dict(G.in_degree())
    max_in = max(in_deg.values()) if in_deg else 1

    # Simple distance -> color palette (depth 0..6, else fallback)
    palette = {
        0: "#ffd166",  # seeds
        1: "#06d6a0",
        2: "#118ab2",
        3: "#8e44ad",
        4: "#ef476f",
        5: "#f78c6b",
        6: "#b8c0ff",
    }
    default_color = "#7f8c8d"

    for node in G.nodes():
        d = dist.get(node, None)
        indeg = in_deg.get(node, 0)

        # scale size (keeps small graphs readable)
        size = 10 + (30 * (indeg / max_in if max_in else 0))

        if node in seeds_set:
            color = palette[0]
            shape = "star"
            size = max(size, 22)
        else:
            color = palette.get(d, default_color)
            shape = "dot"

        tooltip = f"slug: {node}<br>minDist: {d}<br>inDeg: {indeg}"

        net.add_node(
            node,
            label=node,          # you said you don't need titles; keep slug
            title=tooltip,
            color=color,
            shape=shape,
            size=size,
        )

    for u, v in G.edges():
        net.add_edge(u, v, color="#334155")

    net.write_html(out_html, open_browser=False, notebook=False)
    print(f"\nSaved interactive graph to: {out_html}")


def main():
    ap = argparse.ArgumentParser(description="LeetCode Similar Questions graph + ranking + visualization.")
    ap.add_argument("--seeds", required=True, help="Comma-separated seed slugs, e.g. two-sum,merge-intervals")
    ap.add_argument("--depth", type=int, default=2, help="Max BFS depth (default: 2)")
    ap.add_argument("--max-nodes", type=int, default=1200, help="Safety cap (default: 1200)")
    ap.add_argument("--top", type=int, default=100, help="Top ranked nodes to print (default: 100)")
    ap.add_argument("--include-seeds", action="store_true", help="Include seeds in ranking output")
    ap.add_argument("--html", default="graph.html", help="Output HTML file (default: graph.html)")
    ap.add_argument("--no-viz", action="store_true", help="Skip visualization")
    args = ap.parse_args()

    seeds_list = [s.strip() for s in args.seeds.split(",") if s.strip()]
    seeds_set = set(seeds_list)

    G, dist = build_graph_and_distance(seeds_list, max_depth=args.depth, max_nodes=args.max_nodes)

    print(f"Graph: nodes={G.number_of_nodes()} edges={G.number_of_edges()}\n")
    print_ranking(G, dist, seeds_set, top=args.top, include_seeds=args.include_seeds)

    if not args.no_viz:
        visualize_pyvis(G, dist, seeds_set, out_html=args.html)


if __name__ == "__main__":
    main()
