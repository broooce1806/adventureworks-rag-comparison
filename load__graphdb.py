"""
load_graphdb.py
===============
Automatically loads RDF files into GraphDB via its REST API.
No manual clicking in the UI — this is how it's done in production.

GraphDB REST API endpoints used:
  GET  /rest/repositories              → list repos (health check)
  POST /repositories/{id}/statements   → load RDF data
  DELETE /repositories/{id}/statements → clear a named graph

Usage:
  python load_graphdb.py

Requirements:
  pip install requests
"""

import requests
from pathlib import Path
import sys
from datetime import datetime

# ─────────────────────────────────────────────────────────────────
#  CONFIG — edit these to match your setup
# ─────────────────────────────────────────────────────────────────
GRAPHDB_URL  = "http://localhost:7200"      # GraphDB base URL
REPOSITORY   = "Adventure_works"            # repository name

# Files to load — ontology always first (it defines the schema)
FILES_TO_LOAD = [
    Path("ontology/aw-product-ontology.ttl"),
    Path("output/aw-kg.ttl"),
]

# Named graph URI — in production every load goes into a named graph
# so you can version, compare, and roll back loads.
# Using today's date makes each run traceable.
RUN_DATE     = datetime.now().strftime("%Y-%m-%d")
NAMED_GRAPH  = f"http://adventureworks.com/graphs/run-{RUN_DATE}"

# ─────────────────────────────────────────────────────────────────
#  STEP 1: Health check — is GraphDB running?
#
#  Always verify the server is up before attempting to load.
#  In production this would send an alert if it fails.
# ─────────────────────────────────────────────────────────────────
def check_graphdb():
    print(f"Checking GraphDB at {GRAPHDB_URL}...")
    try:
        resp = requests.get(
            f"{GRAPHDB_URL}/rest/repositories",
            timeout=5
        )
        if resp.status_code == 200:
            repos = [r.get("id") for r in resp.json()]
            print(f"  GraphDB is running. Repositories: {repos}")
            if REPOSITORY not in repos:
                print(f"\nERROR: Repository '{REPOSITORY}' not found.")
                print(f"Create it first in GraphDB Workbench:")
                print(f"  Setup → Repositories → Create new repository")
                print(f"  ID: {REPOSITORY}")
                sys.exit(1)
            print(f"  Repository '{REPOSITORY}' found.")
        else:
            print(f"\nERROR: GraphDB returned status {resp.status_code}")
            sys.exit(1)
    except requests.exceptions.ConnectionError:
        print(f"\nERROR: Cannot connect to GraphDB at {GRAPHDB_URL}")
        print(f"Make sure GraphDB is running.")
        sys.exit(1)


# ─────────────────────────────────────────────────────────────────
#  STEP 2: Clear the named graph (optional but recommended)
#
#  In production you almost always clear before reloading.
#  Without this, re-running the pipeline appends duplicate triples.
#
#  We clear only the named graph for this run — not the whole repo.
#  The ontology lives in its own graph and is not cleared here.
# ─────────────────────────────────────────────────────────────────
def clear_named_graph(graph_uri):
    print(f"\nClearing named graph: {graph_uri}")
    resp = requests.delete(
        f"{GRAPHDB_URL}/repositories/{REPOSITORY}/statements",
        params={"context": f"<{graph_uri}>"},
        timeout=30
    )
    if resp.status_code in (200, 204):
        print(f"  Cleared.")
    else:
        # Graph might not exist yet on first run — that's fine
        print(f"  Nothing to clear (first run or already empty).")


# ─────────────────────────────────────────────────────────────────
#  STEP 3: Load a single RDF file via HTTP POST
#
#  GraphDB's /statements endpoint accepts RDF in any format.
#  We POST the file content as text/turtle.
#
#  The `context` parameter loads into a named graph.
#  Named graphs let you:
#    - version your data (one graph per pipeline run)
#    - selectively query one version
#    - roll back to a previous load
#    - compare two runs side by side
# ─────────────────────────────────────────────────────────────────
def load_file(path, graph_uri=None):
    if not path.exists():
        print(f"\nERROR: File not found: {path}")
        sys.exit(1)

    file_size_kb = path.stat().st_size / 1024
    print(f"\nLoading {path.name} ({file_size_kb:.1f} KB)...")

    with open(path, "r", encoding="utf-8") as f:
        ttl_content = f.read()

    # Build params — context is the named graph URI
    params = {}
    if graph_uri:
        params["context"] = f"<{graph_uri}>"

    resp = requests.post(
        f"{GRAPHDB_URL}/repositories/{REPOSITORY}/statements",
        params=params,
        data=ttl_content.encode("utf-8"),
        headers={"Content-Type": "text/turtle"},
        timeout=120    # large files can take time — be generous
    )

    if resp.status_code in (200, 204):
        print(f"  Loaded successfully.")
    else:
        print(f"\nERROR: GraphDB returned {resp.status_code}")
        print(f"Response: {resp.text[:300]}")
        sys.exit(1)


# ─────────────────────────────────────────────────────────────────
#  STEP 4: Verify the load
#
#  After loading, run a quick SPARQL COUNT query to confirm
#  triples actually landed in the graph. This is your sanity check.
#
#  In production you'd compare this count against the previous run
#  and alert if it drops unexpectedly.
# ─────────────────────────────────────────────────────────────────
def verify_load(graph_uri):
    print(f"\nVerifying load...")

    # COUNT triples in the named graph
    query = f"""
        SELECT (COUNT(*) AS ?count)
        WHERE {{ GRAPH <{graph_uri}> {{ ?s ?p ?o }} }}
    """

    resp = requests.get(
        f"{GRAPHDB_URL}/repositories/{REPOSITORY}",
        params={"query": query},
        headers={"Accept": "application/sparql-results+json"},
        timeout=30
    )

    if resp.status_code == 200:
        results = resp.json()
        count = results["results"]["bindings"][0]["count"]["value"]
        print(f"  Triples in named graph: {int(count):,}")
        return int(count)
    else:
        print(f"  Could not verify (status {resp.status_code})")
        return 0


# ─────────────────────────────────────────────────────────────────
#  STEP 5: Count total triples across the whole repository
# ─────────────────────────────────────────────────────────────────
def count_total_triples():
    query = "SELECT (COUNT(*) AS ?count) WHERE { ?s ?p ?o }"
    resp = requests.get(
        f"{GRAPHDB_URL}/repositories/{REPOSITORY}",
        params={"query": query},
        headers={"Accept": "application/sparql-results+json"},
        timeout=30
    )
    if resp.status_code == 200:
        count = resp.json()["results"]["bindings"][0]["count"]["value"]
        print(f"  Total triples in repository: {int(count):,}")


# ─────────────────────────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────────────────────────
def main():
    print("=" * 55)
    print("  GraphDB Loader — AdventureWorks KG")
    print(f"  Run date   : {RUN_DATE}")
    print(f"  Repository : {REPOSITORY}")
    print(f"  Named graph: {NAMED_GRAPH}")
    print("=" * 55)

    # 1. Make sure GraphDB is up and repo exists
    check_graphdb()

    # 2. Clear previous data graph (keeps ontology intact)
    #    Comment this out if you want to accumulate runs instead
    clear_named_graph(NAMED_GRAPH)

    # 3. Load ontology into its own permanent graph
    #    The ontology rarely changes — it gets its own named graph
    ONTOLOGY_GRAPH = "http://adventureworks.com/graphs/ontology"
    load_file(FILES_TO_LOAD[0], graph_uri=ONTOLOGY_GRAPH)

    # 4. Load data into the run-specific named graph
    load_file(FILES_TO_LOAD[1], graph_uri=NAMED_GRAPH)

    # 5. Verify
    triple_count = verify_load(NAMED_GRAPH)
    count_total_triples()

    print(f"\n{'='*55}")
    print(f"  Load complete!")
    if triple_count > 0:
        print(f"  Status: SUCCESS ({triple_count:,} triples loaded)")
    else:
        print(f"  Status: WARNING — 0 triples found, check the file")
    print(f"{'='*55}")
    print(f"\nExplore at: {GRAPHDB_URL}/sparql")
    print(f"Named graph: {NAMED_GRAPH}")


if __name__ == "__main__":
    main()