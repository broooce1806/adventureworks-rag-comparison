"""
AdventureWorks Knowledge Graph Builder
=======================================
Reads AdventureWorks CSV files (Ruby-converted, no headers, tab-delimited)
and produces a Turtle (.ttl) RDF file ready to load into GraphDB.

File format facts (discovered by inspecting raw files):
  - NO header rows — column positions are hardcoded below
  - Tab/whitespace delimited (Ruby update_csvs.rb output format)
  - productmodel.csv is pipe "|" delimited and contains XML blobs
  - BOM file is called "billofmaterials.csv" not "bom.csv"

Column positions (0-indexed) per file:
  productcategory.csv    : 0=id, 1=name, 2=guid, 3=modifieddate
  productsubcategory.csv : 0=id, 1=categoryid, 2=name, 3=guid, 4=date
  productmodel.csv       : 0=id, 1=name (pipe-delimited, rest is XML skipped)
  product.csv            : 0=id, 1=name, 2=productnumber, 5=color,
                           8=standardcost, 9=listprice, 10=size, 13=weight,
                           18=productsubcategoryid, 19=productmodelid
  billofmaterials.csv    : 0=productassemblyid, 1=componentid, 2=startdate,
                           3=enddate, 4=unitmeasurecode, 5=bomlevel,
                           6=perassemblyqty, 7=modifieddate

Run:
  pip install rdflib pandas
  python build_kg.py
"""

import pandas as pd
from rdflib import Graph, Namespace, Literal, RDF, RDFS, XSD
from pathlib import Path
import sys

# ─────────────────────────────────────────────────────────────────
#  Namespaces
#  AW  = schema (classes + properties defined in the ontology)
#  AWD = data   (individual nodes: each product, category, etc.)
# ─────────────────────────────────────────────────────────────────
AW  = Namespace("http://adventureworks.com/ontology#")
AWD = Namespace("http://adventureworks.com/data/")

# ─────────────────────────────────────────────────────────────────
#  In-memory RDF graph
# ─────────────────────────────────────────────────────────────────
g = Graph()
g.bind("aw",   AW)
g.bind("awd",  AWD)
g.bind("rdf",  RDF)
g.bind("rdfs", RDFS)
g.bind("xsd",  XSD)

# ─────────────────────────────────────────────────────────────────
#  Paths
# ─────────────────────────────────────────────────────────────────
DATA_DIR   = Path("data")
OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)

# ─────────────────────────────────────────────────────────────────
#  Helper: safely extract a value by column position
#  Returns None for empty/NaN — we never add bad triples
# ─────────────────────────────────────────────────────────────────
def val(row, col):
    try:
        v = row.iloc[col]
    except (IndexError, KeyError):
        return None
    if v is None:
        return None
    if isinstance(v, float) and pd.isna(v):
        return None
    s = str(v).strip()
    return s if s else None

# ─────────────────────────────────────────────────────────────────
#  Helper: mint a URI for a data node
#  uri("product", 317) → awd:product/317
# ─────────────────────────────────────────────────────────────────
def uri(entity_type, entity_id):
    return AWD[f"{entity_type}/{entity_id}"]

# ─────────────────────────────────────────────────────────────────
#  Helper: load a tab-delimited no-header CSV
# ─────────────────────────────────────────────────────────────────
def load_tsv(path, ncols):
    print(f"  Loading {path.name}...", end=" ")
    try:
        df = pd.read_csv(
            path,
            sep='\t',
            header=None,
            usecols=range(ncols),
            on_bad_lines='skip',
            engine='python',
            encoding='utf-8'
        )
        print(f"{len(df)} rows")
        return df
    except FileNotFoundError:
        print(f"\nERROR: File not found: {path}")
        sys.exit(1)
    except Exception as e:
        print(f"\nERROR reading {path.name}: {e}")
        sys.exit(1)

# ─────────────────────────────────────────────────────────────────
#  Helper: load productmodel.csv
#  Special case — pipe-delimited, contains huge XML blobs.
#  We read line by line and only extract id + name.
# ─────────────────────────────────────────────────────────────────
def load_productmodel(path):
    print(f"  Loading {path.name}...", end=" ")
    rows = []
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                line = line.strip()
                if not line or not line[0].isdigit():
                    continue
                parts = line.split('|')
                if len(parts) >= 2:
                    model_id = parts[0].strip()
                    name     = parts[1].strip().rstrip('+').strip()
                    if model_id.isdigit():
                        rows.append({'id': int(model_id), 'name': name})
    except FileNotFoundError:
        print(f"\nERROR: File not found: {path}")
        sys.exit(1)
    df = pd.DataFrame(rows)
    print(f"{len(df)} rows")
    return df


# ═════════════════════════════════════════════════════════════════
#  MAPPING FUNCTIONS
#  Pattern every time:
#    subject = uri(...)              ← mint the node URI
#    g.add((s, RDF.type, AW.X))     ← type triple (what class)
#    g.add((s, AW.prop, Literal())) ← data triple (a value)
#    g.add((s, AW.rel,  uri(...)))  ← link triple (edge to another node)
# ═════════════════════════════════════════════════════════════════

def map_categories(df):
    print("\n[1/5] Mapping ProductCategory...")
    count = 0
    for _, row in df.iterrows():
        cid  = val(row, 0)
        name = val(row, 1)
        if not cid:
            continue
        subject = uri("category", cid)
        g.add((subject, RDF.type,      AW.ProductCategory))
        g.add((subject, AW.categoryId, Literal(int(cid), datatype=XSD.integer)))
        if name:
            g.add((subject, RDFS.label, Literal(name, datatype=XSD.string)))
        count += 1
    print(f"   → {count} ProductCategory nodes")


def map_subcategories(df):
    print("\n[2/5] Mapping ProductSubcategory...")
    count = 0
    for _, row in df.iterrows():
        sid  = val(row, 0)
        cid  = val(row, 1)
        name = val(row, 2)
        if not sid:
            continue
        subject = uri("subcategory", sid)
        g.add((subject, RDF.type,         AW.ProductSubcategory))
        g.add((subject, AW.subcategoryId, Literal(int(sid), datatype=XSD.integer)))
        if name:
            g.add((subject, RDFS.label, Literal(name, datatype=XSD.string)))
        if cid:
            g.add((subject, AW.belongsToCategory, uri("category", cid)))
        count += 1
    print(f"   → {count} ProductSubcategory nodes")


def map_models(df):
    print("\n[3/5] Mapping ProductModel...")
    count = 0
    for _, row in df.iterrows():
        mid  = str(row.get('id',   '')).strip()
        name = str(row.get('name', '')).strip()
        if not mid:
            continue
        subject = uri("model", mid)
        g.add((subject, RDF.type,   AW.ProductModel))
        g.add((subject, AW.modelId, Literal(int(mid), datatype=XSD.integer)))
        if name:
            g.add((subject, RDFS.label, Literal(name, datatype=XSD.string)))
        count += 1
    print(f"   → {count} ProductModel nodes")


def map_products(df):
    print("\n[4/5] Mapping Product...")
    count = 0
    for _, row in df.iterrows():
        pid = val(row, 0)
        if not pid:
            continue
        subject = uri("product", pid)

        g.add((subject, RDF.type,     AW.Product))
        g.add((subject, AW.productId, Literal(int(pid), datatype=XSD.integer)))

        # String properties
        for col_idx, predicate in [
            (1,  RDFS.label),
            (2,  AW.productNumber),
            (5,  AW.color),
            (10, AW.size),
        ]:
            v = val(row, col_idx)
            if v:
                g.add((subject, predicate, Literal(v, datatype=XSD.string)))

        # Numeric properties
        for col_idx, predicate in [
            (8,  AW.standardCost),
            (9,  AW.listPrice),
            (13, AW.weight),
        ]:
            v = val(row, col_idx)
            if v:
                try:
                    g.add((subject, predicate, Literal(float(v), datatype=XSD.decimal)))
                except ValueError:
                    pass

        # Relationship triples — foreign keys become graph edges
        subcat_id = val(row, 18)
        if subcat_id:
            g.add((subject, AW.belongsToSubcategory, uri("subcategory", subcat_id)))

        model_id = val(row, 19)
        if model_id:
            g.add((subject, AW.hasModel, uri("model", model_id)))

        count += 1
    print(f"   → {count} Product nodes")


def map_bom(df):
    print("\n[5/5] Mapping BillOfMaterials...")
    count = 0
    for idx, row in df.iterrows():
        assembly_id  = val(row, 0)
        component_id = val(row, 1)
        bom_id       = str(idx + 1)   # row index as surrogate ID

        subject = uri("bom", bom_id)
        g.add((subject, RDF.type, AW.BillOfMaterials))

        unit = val(row, 4)
        if unit:
            g.add((subject, AW.unitMeasureCode, Literal(unit, datatype=XSD.string)))

        qty = val(row, 6)
        if qty:
            try:
                g.add((subject, AW.perAssemblyQty, Literal(float(qty), datatype=XSD.decimal)))
            except ValueError:
                pass

        if assembly_id:
            try:
                # Handle cases like '778.0' by converting to float then int
                assembly_id = int(float(assembly_id))
            except (ValueError, TypeError):
                pass
            g.add((subject, AW.hasAssembly,  uri("product", assembly_id)))
            
        if component_id:
            try:
                # Handle cases like '778.0' by converting to float then int
                component_id = int(float(component_id))
            except (ValueError, TypeError):
                pass
            g.add((subject, AW.hasComponent, uri("product", component_id)))

        count += 1
    print(f"   → {count} BillOfMaterials nodes")


# ═════════════════════════════════════════════════════════════════
#  MAIN
# ═════════════════════════════════════════════════════════════════

def main():
    print("=" * 55)
    print("  AdventureWorks Knowledge Graph Builder")
    print("  Method: Python + rdflib (production pattern)")
    print("=" * 55)
    print("\nLoading CSVs...")

    cat_df  = load_tsv(DATA_DIR / "productcategory.csv",    ncols=4)
    sub_df  = load_tsv(DATA_DIR / "productsubcategory.csv", ncols=5)
    mod_df  = load_productmodel(DATA_DIR / "productmodel.csv")
    prod_df = load_tsv(DATA_DIR / "product.csv",            ncols=20)
    bom_df  = load_tsv(DATA_DIR / "billofmaterials.csv",    ncols=8)

    print("\nBuilding RDF graph...")
    map_categories(cat_df)
    map_subcategories(sub_df)
    map_models(mod_df)
    map_products(prod_df)
    map_bom(bom_df)

    output_path = OUTPUT_DIR / "aw-kg.ttl"
    print(f"\nSerializing to Turtle...")
    g.serialize(destination=str(output_path), format="turtle")

    print(f"\n{'='*55}")
    print(f"  Done!")
    print(f"  Total triples  : {len(g):,}")
    print(f"  Output file    : {output_path}")
    print(f"{'='*55}")
    print(f"\nNext: load into GraphDB at http://localhost:7200")
    print(f"  1. Create repository 'adventureworks'")
    print(f"  2. Import → ontology/aw-product-ontology.ttl")
    print(f"  3. Import → output/aw-kg.ttl")


if __name__ == "__main__":
    main()