"""
build_ontology.py
=================
Programmatically builds the AdventureWorks Product Ontology
and writes it to ontology/aw-product-ontology.ttl

Why generate the ontology in code rather than hand-writing it?
  - It lives in version control alongside your data pipeline
  - Changes are tracked as code diffs, not file diffs
  - It's self-documenting — the code IS the documentation
  - You can add validation, unit tests, and CI checks to it
  - No manual file to copy, lose, or forget to update

Run:
  python build_ontology.py

What it produces:
  ontology/aw-product-ontology.ttl
"""

from rdflib import Graph, Namespace, Literal, RDF, RDFS, OWL, XSD
from pathlib import Path

# ─────────────────────────────────────────────────────────────────
#  Namespaces — same as build_kg.py, must match exactly
#  If these URIs change here, they must change in build_kg.py too
# ─────────────────────────────────────────────────────────────────
AW   = Namespace("http://adventureworks.com/ontology#")
AWD  = Namespace("http://adventureworks.com/data/")

# ─────────────────────────────────────────────────────────────────
#  Output path
# ─────────────────────────────────────────────────────────────────
ONTOLOGY_DIR  = Path("ontology")
ONTOLOGY_DIR.mkdir(exist_ok=True)
OUTPUT_PATH   = ONTOLOGY_DIR / "aw-product-ontology.ttl"

# ─────────────────────────────────────────────────────────────────
#  Build the ontology graph
# ─────────────────────────────────────────────────────────────────
g = Graph()
g.bind("aw",   AW)
g.bind("awd",  AWD)
g.bind("owl",  OWL)
g.bind("rdf",  RDF)
g.bind("rdfs", RDFS)
g.bind("xsd",  XSD)


# ═════════════════════════════════════════════════════════════════
#  ONTOLOGY DECLARATION
#
#  Every OWL ontology starts with this header triple.
#  It declares the ontology itself as a named resource.
# ═════════════════════════════════════════════════════════════════
ONTOLOGY_URI = AW[""]   # http://adventureworks.com/ontology#
g.add((ONTOLOGY_URI, RDF.type,    OWL.Ontology))
g.add((ONTOLOGY_URI, RDFS.label,  Literal("AdventureWorks Product Ontology", datatype=XSD.string)))
g.add((ONTOLOGY_URI, RDFS.comment,Literal(
    "OWL ontology for the AdventureWorks manufacturing knowledge graph. "
    "Covers Products, Categories, Models, and Bill of Materials.",
    datatype=XSD.string
)))


# ═════════════════════════════════════════════════════════════════
#  HELPER FUNCTIONS
#
#  These reduce repetition. Every class and every property
#  follows the same pattern — these helpers enforce that.
# ═════════════════════════════════════════════════════════════════

def add_class(uri, label, comment):
    """
    Declares an OWL class.
    owl:Class is what makes something a "type" in the graph.
    Without this, GraphDB won't know that aw:Product is a class —
    it would just be an untyped URI.
    """
    g.add((uri, RDF.type,     OWL.Class))
    g.add((uri, RDFS.label,   Literal(label,   datatype=XSD.string)))
    g.add((uri, RDFS.comment, Literal(comment, datatype=XSD.string)))


def add_object_property(uri, label, comment, domain=None, range_=None, inverse_of=None):
    """
    Declares an OWL ObjectProperty — a relationship between two nodes.
    The object (range) is always another URI, never a literal value.
    Example: aw:belongsToCategory links a Subcategory node to a Category node.

    domain = the class this property applies to (the subject)
    range_ = the class this property points to (the object)
    inverse_of = the reverse property (optional but useful for bidirectional traversal)
    """
    g.add((uri, RDF.type,     OWL.ObjectProperty))
    g.add((uri, RDFS.label,   Literal(label,   datatype=XSD.string)))
    g.add((uri, RDFS.comment, Literal(comment, datatype=XSD.string)))
    if domain:
        g.add((uri, RDFS.domain, domain))
    if range_:
        g.add((uri, RDFS.range,  range_))
    if inverse_of:
        g.add((uri, OWL.inverseOf, inverse_of))


def add_datatype_property(uri, label, comment, domain=None, range_=None):
    """
    Declares an OWL DatatypeProperty — a property whose value is a literal.
    Example: aw:listPrice has a value like 1431.50 (xsd:decimal).

    The difference from ObjectProperty:
      ObjectProperty  → subject --- predicate --→ another node (URI)
      DatatypeProperty → subject --- predicate --→ a value (Literal)
    """
    g.add((uri, RDF.type,     OWL.DatatypeProperty))
    g.add((uri, RDFS.label,   Literal(label,   datatype=XSD.string)))
    g.add((uri, RDFS.comment, Literal(comment, datatype=XSD.string)))
    if domain:
        g.add((uri, RDFS.domain, domain))
    if range_:
        g.add((uri, RDFS.range,  range_))


# ═════════════════════════════════════════════════════════════════
#  CLASSES
#
#  These are the "types" in your knowledge graph.
#  Every node created by build_kg.py gets one of these as its type.
# ═════════════════════════════════════════════════════════════════
print("Declaring classes...")

add_class(
    AW.ProductCategory,
    "Product Category",
    "Top-level grouping of products (e.g. Bikes, Clothing, Components)."
)

add_class(
    AW.ProductSubcategory,
    "Product Subcategory",
    "Second-level grouping within a category (e.g. Road Bikes, Handlebars)."
)

add_class(
    AW.Product,
    "Product",
    "A manufactured or purchased item sold by AdventureWorks."
)

add_class(
    AW.ProductModel,
    "Product Model",
    "A design template shared by one or more product variants."
)

add_class(
    AW.BillOfMaterials,
    "Bill of Materials",
    "A reified relationship between an assembly product and a component part. "
    "Reified means the relationship itself is a node, so we can attach "
    "quantity and unit of measure directly to it."
)

print(f"  → 5 classes declared")


# ═════════════════════════════════════════════════════════════════
#  OBJECT PROPERTIES
#
#  These are the relationships — the edges in your graph.
#  Each one links a node of one class to a node of another class.
#
#  Why declare these in the ontology?
#  GraphDB uses them for:
#    - SPARQL query validation and autocompletion
#    - Reasoning (inferring inverse relationships automatically)
#    - Visual graph exploration — knowing what connects to what
# ═════════════════════════════════════════════════════════════════
print("Declaring object properties...")

add_object_property(
    AW.belongsToCategory,
    "belongs to category",
    "Links a ProductSubcategory to its parent ProductCategory.",
    domain=AW.ProductSubcategory,
    range_=AW.ProductCategory
)

add_object_property(
    AW.hasSubcategory,
    "has subcategory",
    "Inverse of belongsToCategory. Links a Category to its Subcategories.",
    domain=AW.ProductCategory,
    range_=AW.ProductSubcategory,
    inverse_of=AW.belongsToCategory
)

add_object_property(
    AW.belongsToSubcategory,
    "belongs to subcategory",
    "Links a Product to its ProductSubcategory.",
    domain=AW.Product,
    range_=AW.ProductSubcategory
)

add_object_property(
    AW.hasProduct,
    "has product",
    "Inverse of belongsToSubcategory. Links a Subcategory to its Products.",
    domain=AW.ProductSubcategory,
    range_=AW.Product,
    inverse_of=AW.belongsToSubcategory
)

add_object_property(
    AW.hasModel,
    "has model",
    "Links a Product to its ProductModel (design template).",
    domain=AW.Product,
    range_=AW.ProductModel
)

add_object_property(
    AW.hasAssembly,
    "has assembly",
    "Links a BillOfMaterials record to the parent assembly Product.",
    domain=AW.BillOfMaterials,
    range_=AW.Product
)

add_object_property(
    AW.hasComponent,
    "has component",
    "Links a BillOfMaterials record to the child component Product.",
    domain=AW.BillOfMaterials,
    range_=AW.Product
)

print(f"  → 7 object properties declared")


# ═════════════════════════════════════════════════════════════════
#  DATATYPE PROPERTIES
#
#  These attach literal values (strings, numbers, dates) to nodes.
#  Each one declares:
#    domain → which class has this property
#    range  → what XSD datatype the value is
#
#  Why the range matters:
#  Without xsd:decimal on listPrice, SPARQL treats the value as a
#  plain string. FILTER(?price > 100) silently returns nothing.
#  With xsd:decimal, numeric comparisons, sorting, and aggregation
#  all work correctly.
# ═════════════════════════════════════════════════════════════════
print("Declaring datatype properties...")

# ── ProductCategory ───────────────────────────────────────────────
add_datatype_property(
    AW.categoryId,
    "category ID",
    "The original integer primary key from the AdventureWorks database.",
    domain=AW.ProductCategory,
    range_=XSD.integer
)

# ── ProductSubcategory ────────────────────────────────────────────
add_datatype_property(
    AW.subcategoryId,
    "subcategory ID",
    "The original integer primary key from the AdventureWorks database.",
    domain=AW.ProductSubcategory,
    range_=XSD.integer
)

# ── ProductModel ──────────────────────────────────────────────────
add_datatype_property(
    AW.modelId,
    "model ID",
    "The original integer primary key from the AdventureWorks database.",
    domain=AW.ProductModel,
    range_=XSD.integer
)

# ── Product ───────────────────────────────────────────────────────
add_datatype_property(
    AW.productId,
    "product ID",
    "The original integer primary key from the AdventureWorks database.",
    domain=AW.Product,
    range_=XSD.integer
)

add_datatype_property(
    AW.productNumber,
    "product number",
    "The unique alphanumeric product code (e.g. BK-R93R-62).",
    domain=AW.Product,
    range_=XSD.string
)

add_datatype_property(
    AW.color,
    "color",
    "The product color as a string (e.g. Black, Red, Silver).",
    domain=AW.Product,
    range_=XSD.string
)

add_datatype_property(
    AW.size,
    "size",
    "The product size as a string (e.g. 58, L, XL).",
    domain=AW.Product,
    range_=XSD.string
)

add_datatype_property(
    AW.standardCost,
    "standard cost",
    "The manufacturing cost of the product in USD.",
    domain=AW.Product,
    range_=XSD.decimal
)

add_datatype_property(
    AW.listPrice,
    "list price",
    "The retail selling price of the product in USD.",
    domain=AW.Product,
    range_=XSD.decimal
)

add_datatype_property(
    AW.weight,
    "weight",
    "The product weight in the unit defined by weightUnitMeasureCode.",
    domain=AW.Product,
    range_=XSD.decimal
)

# ── BillOfMaterials ───────────────────────────────────────────────
add_datatype_property(
    AW.perAssemblyQty,
    "per assembly quantity",
    "The quantity of the component required per assembly unit.",
    domain=AW.BillOfMaterials,
    range_=XSD.decimal
)

add_datatype_property(
    AW.unitMeasureCode,
    "unit measure code",
    "The unit of measure for the assembly quantity (e.g. EA, LB, IN).",
    domain=AW.BillOfMaterials,
    range_=XSD.string
)

print(f"  → 12 datatype properties declared")


# ═════════════════════════════════════════════════════════════════
#  SERIALIZE
# ═════════════════════════════════════════════════════════════════
g.serialize(destination=str(OUTPUT_PATH), format="turtle")

print(f"\n{'='*55}")
print(f"  Ontology built!")
print(f"  Total triples : {len(g):,}")
print(f"  Output file   : {OUTPUT_PATH}")
print(f"{'='*55}")