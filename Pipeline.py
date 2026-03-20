"""
pipeline.py
===========
One command runs the full pipeline:
  1. Build ontology  → ontology/aw-product-ontology.ttl
  2. Build KG data   → output/aw-kg.ttl
  3. Load GraphDB    → POSTs both files via REST API

Usage:
  python pipeline.py
"""

import subprocess
import sys
import time
from datetime import datetime


def run_step(label, script):
    print(f"\n{'─'*55}")
    print(f"  {label}")
    print(f"{'─'*55}")
    start = time.time()
    result = subprocess.run([sys.executable, script])
    elapsed = time.time() - start
    if result.returncode != 0:
        print(f"\nPIPELINE FAILED at: {label}")
        sys.exit(1)
    print(f"\n  Step completed in {elapsed:.1f}s")
    return elapsed


def main():
    start_total = time.time()
    print("=" * 55)
    print("  AdventureWorks KG Pipeline")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 55)

    t1 = run_step("Step 1/3 — Build ontology",    "build_ontology.py")
    t2 = run_step("Step 2/3 — Build RDF data",    "build_kg.py")
    t3 = run_step("Step 3/3 — Load into GraphDB", "load__graphdb.py")

    total = time.time() - start_total
    print(f"\n{'='*55}")
    print(f"  Pipeline complete!")
    print(f"  Ontology build : {t1:.1f}s")
    print(f"  Data build     : {t2:.1f}s")
    print(f"  Load time      : {t3:.1f}s")
    print(f"  Total          : {total:.1f}s")
    print(f"{'='*55}")


if __name__ == "__main__":
    main()