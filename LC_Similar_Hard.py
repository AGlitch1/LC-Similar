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
    difficulty
    similarQuestions
  }
}
"""

def fetch_question_and_similars(slug: str, session: requests.Session):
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

    difficulty = q.get("difficulty", None)

    sim_raw = q.get("similarQuestions")
    sim_list = json.loads(sim_raw) if sim_raw else []
    similars = []
    for x in sim_list:
        if isinstance(x, dict) and "titleSlug" in x:
            similars.append({"titleSlug": x["titleSlug"], "difficulty": x.get("difficulty")})

    return slug, difficulty, similars


def build_hard_only_graph(
    seeds: list[str],
    max_depth: int,
    max_hard_nodes: int,
    crawl_cap: int,
):
    """
    Crawls outward from seeds, collecting nodes/edges, until:
      - depth limit reached, OR
      - we have max_hard_nodes Hard nodes, OR
      - crawl_cap total fetched nodes reached (safety)

    Returns:
      H: nx.DiGraph containing ONLY Hard nodes and ONLY Hard->Hard edges
      dist_hard: min distance from ANY seed (restricted to Hard nodes)
    """
    # Full crawl graph (may include non-hard while crawling)
    G = nx.DiGraph()

    # Distances for all visited nodes (so we can compute hard dist later)
    dist_all: dict[str, int] = {}
    visited: set[str] = set()
    hard_nodes: set[str] = set()

    q = deque()
    for s in seeds:
        s = s.strip()
        if not s:
            continue
        q.append((s, 0))
        dist_all[s] = 0
        G.add_node(s, difficulty=None)

    fetched_count = 0

    with requests.Session() as session:
        while q:
            slug, d = q.popleft()

            if slug in visited:
                continue
            visited.add(slug)

            if fetched_count >= crawl_cap:
                break

            try:
                slug, difficulty, similars = fetch_question_and_similars(slug, session=session)
            except Exception as e:
                print(f"[SKIP] {slug}  reason: {e}")
                continue

            fetched_count += 1

            # update difficulty
            G.add_node(slug, difficulty=difficulty)

            # collect hard
            if difficulty == "Hard":
                hard_nodes.add(slug)
                if len(hard_nodes) >= max_hard_nodes:
                    # We *can* stop early, but there may be new Hard->Hard edges
                    # that only appear if we expand a bit more.
                    # Since you asked ONLY Hard<->Hard edges, it’s fine to stop now.
                    pass

            if d >= max_depth:
                continue

            # expand neighbors
            for sim in similars:
                sim_slug = sim["titleSlug"]
                sim_diff = sim.get("difficulty")

                if sim_slug not in G:
                    G.add_node(sim_slug, difficulty=sim_diff)
                else:
                    if G.nodes[sim_slug].get("difficulty") is None and sim_diff is not None:
                        G.nodes[sim_slug]["difficulty"] = sim_diff

                G.add_edge(slug, sim_slug)

                nd = d + 1
                if sim_slug not in dist_all or nd < dist_all[sim_slug]:
                    dist_all[sim_slug] = nd

                # Keep crawling even through non-hard, because they may lead to hard nodes
                if sim_slug not in visited and nd <= max_depth:
                    q.append((sim_slug, nd))

            # hard target reached -> optional early stop
            if len(hard_nodes) >= max_hard_nodes:
                # stop crawling once we’ve collected enough hard nodes
                # (if you want *more* hard->hard edges, increase depth/crawl_cap)
                break

    # Keep ONLY Hard nodes
    hard_nodes = {n for n in hard_nodes if G.nodes[n].get("difficulty") == "Hard"}

    # If we collected more than needed, trim deterministically by distance then slug
    if len(hard_nodes) > max_hard_nodes:
        hard_sorted = sorted(list(hard_nodes), key=lambda n: (dist_all.get(n, 10**9), n))
        hard_nodes = set(hard_sorted[:max_hard_nodes])

    # Induced subgraph on Hard nodes only (edges only Hard->Hard)
    H = G.subgraph(hard_nodes).copy()

    # Distances restricted to hard nodes (still measured from seeds)
    dist_hard = {n: dist_all.get(n, 10**9) for n in H.nodes()}

    return H, dist_hard


def print_ranking_hard(G: nx.DiGraph, dist: dict[str, int], top: int):
    in_deg = dict(G.in_degree())
    rows = [(n, dist.get(n, 10**9), in_deg.get(n, 0)) for n in G.nodes()]
    rows.sort(key=lambda x: (x[1], -x[2], x[0]))

    print(f"{'rank':>4}  {'minDist':>7}  {'inDeg':>5}  slug")
    print("-" * 60)
    for i, (slug, d, indeg) in enumerate(rows[:top], start=1):
        print(f"{i:>4}  {d:>7}  {indeg:>5}  {slug}")


def visualize_pyvis(G: nx.DiGraph, dist: dict[str, int], out_html: str):
    net = Network(height="800px", width="100%", directed=True, notebook=False,
                  bgcolor="#0b0f14", font_color="#e6edf3")
    net.barnes_hut(
    gravity=-20000,
    central_gravity=0.3,
    spring_length=110,
    spring_strength=0.03,
    damping=0.4
    )


    in_deg = dict(G.in_degree())
    max_in = max(in_deg.values()) if in_deg else 1

    palette = {
        0: "#ffd166",
        1: "#06d6a0",
        2: "#118ab2",
        3: "#8e44ad",
        4: "#ef476f",
        5: "#f78c6b",
        6: "#b8c0ff",
    }
    default_color = "#7f8c8d"



    for node, attrs in G.nodes(data=True):
        d = dist.get(node, None)
        indeg = in_deg.get(node, 0)

        size = 10 + (30 * (indeg / max_in if max_in else 0))
        color = palette.get(d, default_color)

        tooltip = f"slug: {node}<br>difficulty: Hard<br>minDist: {d}<br>inDeg: {indeg}"
        net.add_node(node, label=node, title=tooltip, color=color, shape="dot", size=size)

    for u, v in G.edges():
        net.add_edge(u, v, color="#334155")

    net.write_html(out_html, open_browser=False, notebook=False)
    print(f"\nSaved interactive graph to: {out_html}")
    

def main():
    ap = argparse.ArgumentParser(description="Hard-only LeetCode Similar Questions graph (Hard nodes only).")
    ap.add_argument("--seeds", required=True, help="Comma-separated seed slugs, e.g. two-sum,merge-intervals")
    ap.add_argument("--depth", type=int, default=3, help="Max BFS depth (default: 3)")
    ap.add_argument("--max-hard-nodes", type=int, default=100, help="Number of Hard nodes to keep (default: 100)")
    ap.add_argument("--crawl-cap", type=int, default=5000,
                    help="Safety cap: maximum total pages fetched during crawl (default: 5000)")
    ap.add_argument("--top", type=int, default=100, help="How many rows to print (default: 100)")
    ap.add_argument("--html", default="hard_graph.html", help="Output HTML file (default: hard_graph.html)")
    ap.add_argument("--no-viz", action="store_true", help="Skip visualization")
    args = ap.parse_args()

    seeds_list = [s.strip() for s in args.seeds.split(",") if s.strip()]

    H, dist_hard = build_hard_only_graph(
        seeds=seeds_list,
        max_depth=args.depth,
        max_hard_nodes=args.max_hard_nodes,
        crawl_cap=args.crawl_cap,
    )

    # Guarantee: only Hard nodes
    # (If fewer than requested are reachable, you’ll get < max-hard-nodes.)
    print(f"Hard-only Graph: nodes={H.number_of_nodes()} edges={H.number_of_edges()}\n")
    print_ranking_hard(H, dist_hard, top=min(args.top, H.number_of_nodes()))

    if not args.no_viz:
        visualize_pyvis(H, dist_hard, out_html=args.html)


if __name__ == "__main__":
    main()
