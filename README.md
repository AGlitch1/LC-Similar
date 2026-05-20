# 📊 LeetCode Similar Questions Graph Explorer

This project builds and visualizes a directed graph of LeetCode problems using the **“Similar Questions”** relationship via LeetCode’s internal GraphQL API.

It allows you to:

- Crawl similar questions starting from one or more seed problems
- Expand the graph to a configurable depth
- Rank problems by:
  - Minimum distance from any seed
  - In-degree (how many discovered problems refer to it)
- Generate an interactive HTML visualization

---

## 🚀 Features

- 🔎 BFS-based graph expansion from seed problems  
- 📈 Ranking by:
  - Minimum BFS distance from seeds  
  - In-degree (local centrality measure)  
- 🌐 Interactive graph visualization (PyVis)  
- 🧠 Uses LeetCode's internal GraphQL API  
- ⚙️ Fully configurable via CLI  

---

## 🧩 How It Works

Each problem is treated as a **node**.

If problem `A` lists problem `B` as similar:



This creates a directed edge from A to B.

The graph is built using **Breadth-First Search (BFS)** up to a specified depth.

---

## 📌 Ranking Logic

Each discovered problem is ranked by:

1. **Minimum distance** from any seed (closer = higher priority)
2. **In-degree** (how many problems in the crawled graph refer to it)

This identifies:

- Core problems within the explored cluster
- Frequently referenced problems

> Note: In-degree is **local to the crawled graph**, not global across all LeetCode problems.

---

## 🛠 Installation

### 1️⃣ Create a virtual environment (recommended)

```bash
python3 -m venv .venv
source .venv/bin/activate

## Install dependencies
pip install requests networkx pyvis jinja2
```
---
## Usage Without Graph
```bash
python main.py --seeds two-sum,merge-intervals --depth 2 --top 50
```
---
---
## Usage With Graph
```bash
python main.py --seeds two-sum,merge-intervals --depth 2 --html graph.html
```
---

## ⚙️ CLI Arguments

The script is fully configurable via command-line arguments.

### Required Argument

| Argument | Type | Description |
|----------|------|-------------|
| `--seeds` | string | Comma-separated list of seed slugs (e.g. `two-sum,merge-intervals`). |

---

### Optional Arguments

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--depth` | int | `2` | Maximum BFS expansion depth from the seed nodes. |
| `--max-nodes` | int | `1200` | Safety cap to limit total nodes crawled. Prevents graph explosion. |
| `--top` | int | `100` | Number of ranked results to display in terminal output. |
| `--include-seeds` | flag | `False` | Include seed nodes in the ranking output. |
| `--html` | string | `graph.html` | Output file name for the generated interactive visualization. |
| `--no-viz` | flag | `False` | Disable graph visualization generation. |

---

### Example Usage

```bash
python LC_Similar.py \
  --seeds two-sum,merge-intervals \
  --depth 3 \
  --top 50 \
  --html output.html
```

```bash
python LC_Similar_Hard.py \
  --seeds find-minimum-in-rotated-sorted-array-ii,find-in-mountain-array,nth-magical-number,split-array-largest-sum \
  --depth 6 \
  --max-hard-nodes 100 \
  --crawl-cap 5000 \
  --html graph.html
```