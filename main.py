import argparse
import json
from collections import deque
import requests
import networkx as nx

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


def build_graph_and_distance(
    seeds: list[str],
    max_depth: int,
    max_nodes: int,
) -> tuple[nx.DiGraph, dict[str, int]]:
    """
    Directed BFS crawl:
      edge u -> v means: u lists v as a similar question.

    Returns:
      G: directed graph over discovered nodes
      dist: min BFS distance from ANY seed (0 for seeds)
    """
    G = nx.DiGraph()
    dist: dict[str, int] = {}
    visited: set[str] = set()

    q = deque()
    for s in seeds:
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


def rank_by_distance_then_indegree(
    G: nx.DiGraph,
    dist: dict[str, int],
    seeds: set[str],
    include_seeds: bool,
    top: int,
):
    """
    Rank by:
      1) min distance from any seed (asc)
      2) in-degree (desc)  <-- "how many questions refer to it"
      3) slug (asc)

    Prints ranked rows.
    """
    in_deg = dict(G.in_degree())

    rows = []
    for node in G.nodes():
        if (not include_seeds) and (node in seeds):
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


def main():
    ap = argparse.ArgumentParser(
        description="LeetCode Similar Questions: crawl graph and rank by min distance + in-degree."
    )
    ap.add_argument(
        "--seeds",
        required=True,
        help="Comma-separated seed slugs, e.g. two-sum,merge-intervals",
    )
    ap.add_argument("--depth", type=int, default=2, help="Max BFS depth (default: 2)")
    ap.add_argument("--max-nodes", type=int, default=1500, help="Safety cap (default: 1500)")
    ap.add_argument("--top", type=int, default=200, help="How many rows to print (default: 200)")
    ap.add_argument(
        "--include-seeds",
        action="store_true",
        help="Include seed nodes in output (default: excluded)",
    )
    ap.add_argument(
        "--save-graphml",
        default="",
        help="Optional path to save GraphML (e.g. graph.graphml). Empty = don't save.",
    )
    args = ap.parse_args()

    seeds_list = [s.strip() for s in args.seeds.split(",") if s.strip()]
    if not seeds_list:
        raise SystemExit("No valid seeds provided.")

    seeds_set = set(seeds_list)

    G, dist = build_graph_and_distance(
        seeds=seeds_list,
        max_depth=args.depth,
        max_nodes=args.max_nodes,
    )

    print(f"Graph: nodes={G.number_of_nodes()} edges={G.number_of_edges()}")
    print("Ranking: min distance asc, in-degree desc\n")

    rank_by_distance_then_indegree(
        G=G,
        dist=dist,
        seeds=seeds_set,
        include_seeds=args.include_seeds,
        top=args.top,
    )

    if args.save_graphml:
        nx.write_graphml(G, args.save_graphml)
        print(f"\nSaved GraphML to: {args.save_graphml}")


if __name__ == "__main__":
    main()
