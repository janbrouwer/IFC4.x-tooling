# IFC in bSDD and Crowdin: scope and transformations

`generators/bsdd.py` reads the IFC UML schema once and writes two things:

| Output | For | Scope |
|---|---|---|
| `IFC.json` | bSDD import | dictionary scope: the anchor classes below |
| `pot/*.pot` | Crowdin translation sources | the same as bSDD; written by `generators/pot.py` |

## The scope in plain words

The bSDD dictionary holds the things a project specifies: elements, spaces, systems, processes, actors, materials and the project setup. It leaves out how IFC stores geometry, presentation, relationships and the IFC kernel.

The exporter does not keep an exclusion list. It picks a few **anchor** entities and publishes:

1. every anchor,
2. every subtype of an anchor, and
3. every supertype of an anchor, so the inheritance chain in bSDD stays unbroken.

Everything else is out of scope by construction.

## The anchor cone (IFC 4.3)

```mermaid
flowchart LR
  Rest["<span style='display:inline-block;width:250px'>Other roots<br/>profiles, units, people, ...</span>"]:::out
  MDef["<span style='display:inline-block;width:250px'>IfcMaterialDefinition<br/>parent of IfcMaterial</span>"]:::spine --> Mat["<span style='display:inline-block;width:250px'>IfcMaterial<br/>anchor, ClassType Material</span>"]:::anchor
  MDef --> MSets["<span style='display:inline-block;width:250px'>IfcMaterialLayerSet, ...<br/>layer and profile sets</span>"]:::out
  COp["<span style='display:inline-block;width:250px'>IfcCoordinateOperation<br/>anchor</span>"]:::anchor --> COpC["<span style='display:inline-block;width:250px'>IfcMapConversion, ...<br/>3 subtypes</span>"]:::child
  CRS["<span style='display:inline-block;width:250px'>IfcCoordinateReferenceSystem<br/>anchor</span>"]:::anchor --> CRSC["<span style='display:inline-block;width:250px'>IfcProjectedCRS<br/>IfcGeographicCRS</span>"]:::child
  SL["<span style='display:inline-block;width:250px'>IfcStructuralLoad<br/>anchor</span>"]:::anchor --> SLC["<span style='display:inline-block;width:250px'>IfcStructuralLoadStatic, ...<br/>11 subtypes</span>"]:::child
  RItem["<span style='display:inline-block;width:250px'>IfcRepresentationItem<br/>not a class</span>"]:::out --> GItem["<span style='display:inline-block;width:250px'>IfcGeometricRepresentationItem<br/>geometry, not a class</span>"]:::out
  GItem --> LS["<span style='display:inline-block;width:250px'>IfcLightSource<br/>excluded: rendering only</span>"]:::out

  Root["<span style='display:inline-block;width:250px'>IfcRoot<br/>top of the chain</span>"]:::spine --> ObjDef["<span style='display:inline-block;width:250px'>IfcObjectDefinition<br/>parent of the anchors</span>"]:::spine
  Root --> Rel["<span style='display:inline-block;width:250px'>IfcRelationship<br/>not a class</span>"]:::out
  Root --> PDef["<span style='display:inline-block;width:250px'>IfcPropertyDefinition<br/>not a class</span>"]:::out --> PSD["<span style='display:inline-block;width:250px'>IfcPropertySetDefinition<br/>not a class</span>"]:::out
  PSD --> PSet["<span style='display:inline-block;width:250px'>IfcPropertySet, ...<br/>not a class</span>"]:::out -. template .-> Psets["<span style='display:inline-block;width:250px'>GroupOfProperties classes<br/>HasReference to classes they apply to</span>"]:::child
  ObjDef --> TObj["<span style='display:inline-block;width:250px'>IfcTypeObject<br/>not a class</span>"]:::out --> TProd["<span style='display:inline-block;width:250px'>IfcTypeProduct, ...<br/>merged into occurrences</span>"]:::out
  ObjDef --> Obj["<span style='display:inline-block;width:250px'>IfcObject<br/>anchor</span>"]:::anchor
  ObjDef --> Ctx["<span style='display:inline-block;width:250px'>IfcContext<br/>anchor</span>"]:::anchor
  Obj --> Prod["<span style='display:inline-block;width:250px'>IfcProduct<br/>213 subtypes</span>"]:::child
  Prod --> Built["<span style='display:inline-block;width:250px'>IfcWall, IfcSlab, ...<br/>built elements</span>"]:::child --> PT["<span style='display:inline-block;width:250px'>IfcWallSOLIDWALL, ...<br/>predefined types</span>"]:::child
  Prod --> Spat["<span style='display:inline-block;width:250px'>IfcSite, IfcBuilding, ...<br/>spatial elements</span>"]:::child
  Prod --> Lin["<span style='display:inline-block;width:250px'>IfcAlignmentSegment, ...<br/>linear elements</span>"]:::child
  Obj --> Others["<span style='display:inline-block;width:250px'>IfcProcess, IfcControl, ...<br/>actors, groups, resources</span>"]:::child
  Ctx --> Prj["<span style='display:inline-block;width:250px'>IfcProject<br/>IfcProjectLibrary</span>"]:::child

  classDef anchor fill:#c62828,color:#fff,stroke:#7f0000,stroke-width:2px
  classDef child fill:#ef8a17,color:#000,stroke:#a85a00
  classDef spine fill:#f6d55c,color:#000,stroke:#a88b00
  classDef out fill:#ffffff,color:#555,stroke:#888,stroke-dasharray:4 3
```

Each tree starts at its own root, read left to right. Legend: **red** anchor, **orange** published class, **yellow** published supertype of an anchor, **white (dashed)** not a bSDD class, drawn to show where the boundary lies. A solid arrow means "is a subtype of". The dotted `template` arrow is not inheritance, and the property set classes are published with a `HasReference` relation to each class they apply to: `Pset_*`/`Qto_*` are instantiated as `IfcPropertySet` or `IfcElementQuantity`.

Predefined types follow their entity: `IfcWallSOLIDWALL` is published, and the types of `IfcAlignmentCantSegment` (`BLOSSCURVE`, ...) are not, because that entity is geometry.

### Property sets per diagram node

Every pset is a `GroupOfProperties` class, also when it applies to no published class (then it has no relations). On each published class it applies to it also appears as the `PropertySet` attribute.

| Diagram node | Psets | Examples |
|---|---|---|
| `IfcProduct` subtypes | 711 | `Pset_WallCommon`, `Qto_WallBaseQuantities`, `Pset_SpaceHVACDesign` |
| `IfcProcess`, `IfcControl`, ... | 41, of which 15 also apply to products | `Pset_Risk`, `Pset_Permit`, `Pset_ActorCommon` |
| `IfcContext` | 1 | `Pset_ProjectCommon` |
| `IfcMaterial` | 19 | `Pset_MaterialCommon`, `Pset_MaterialConcrete` |
| `IfcCoordinateOperation`, `IfcCoordinateReferenceSystem`, `IfcStructuralLoad` | 0 | attributes only |
| Other roots (profiles) | **3 without relations** | `Pset_ProfileMechanical`, `Pset_ProfileArbitraryDoubleT`, `Pset_ProfileArbitraryHollowCore`: they apply only to `IfcProfileDef`, which is not published |
| **Total** | **760 emitted, 3 without relations** | 115 of the 760 are `Qto_` sets |

| Anchor | Why it is in |
|---|---|
| `IfcObject` | all occurrences: products, processes, controls, actors, groups, resources |
| `IfcContext` | project setup: `IfcProject`, `IfcProjectLibrary` |
| `IfcMaterial` | the material class other dictionaries relate to; published as ClassType `Material` |
| `IfcCoordinateOperation`, `IfcCoordinateReferenceSystem` | global positioning is project specification, not geometry |
| `IfcStructuralLoad` | the mandatory `AppliedLoad` of structural actions; transitional |

Result for IFC 4.3: 279 schema entities, **1,507 bSDD classes** after predefined-type expansion plus **760 property-set classes**, **2,624 properties**. 597 entities are out of scope.

### Anchors and their supertypes

An anchor brings everything below it and its supertypes above it: `IfcObject` brings `IfcObjectDefinition` and `IfcRoot`, `IfcMaterial` brings `IfcMaterialDefinition`. Nothing else above is published. Anchoring `IfcRoot` itself would publish all relationships, property definitions and type objects.

## How the dictionary differs from the schema

bSDD is not a 1:1 copy of IFC. The exporter applies these transformations:

| IFC schema | bSDD dictionary |
|---|---|
| Type objects (`IfcWallType`) | not published; their attributes merge onto the occurrence class (`IfcWall`) |
| `PredefinedType` enum literals | child classes `IfcWall` + `SOLIDWALL` = `IfcWallSOLIDWALL`, pinned to that value; the name carries the entity name ("Solid Wall", "Hollow Core Beam") |
| `USERDEFINED`, `NOTDEFINED` literals | dropped; they say nothing about the object |
| Property sets, quantity sets | classes of ClassType `GroupOfProperties` (`Pset_WallCommon`) with `HasReference` relations to the classes they apply to; each class property also carries `PropertySet = "Pset_WallCommon"` |
| Entity attributes (`OverallHeight`) | properties in the pseudo-set `Attributes` |
| Inherited psets and attributes | repeated on every subclass, so each class is complete on its own |
| Property code with different value lists in different places (`Status`, `OperationType`, 9 more) | the list sits on each class property, the shared property carries none |
| Deprecated entities and properties | published with Status `Inactive`, not deleted |
| `IfcMaterial`, `IfcConstructionMaterialResource` | ClassType `Material` |
| Identifier `CONSTRUCTEDONSITE` | name "Constructed On-Site" (see Names) |
| Definition text | first part of the documentation, markup cleaned, IFC terms linked as `[[IfcWall]]` |

Not represented as classes, by design: objectified relationships, geometry, presentation, units (measurement infrastructure, not dictionary classes), administrative records (`IfcPerson`, `IfcOwnerHistory`).

## Names and definitions

- **Names** come from `generators/util/name_improve.py`: split the identifier, render tokens, apply `generators/util/name_corrections.json`. That file is the one place to fix a bad name:
  - `input_corrections` replaces a substring of the raw identifier (`"FISHPLATE": "Fishplate"`, `"ONSITE": "On-Site"`).
  - `token_render` fixes the rendering of one token (`"rms": "RMS"`).
  - `tests/test_name_improve.py` holds example rows for the main kinds of fix.
- **Predefined-type names** keep the literal's name when it already contains the entity name ("Solid Wall" under `IfcWall`), otherwise the entity name is appended ("Hollow Core Beam"). Codes stay as in the standard. Corrections for names that read wrong ("Junction Road") will arrive as a per-code list once the manual pass in the review workbook is done.
- **Hyphenation and compounds** follow `name_corrections.json`, curated with the translation owner. The IFC definition spelling is used where it exists ("Sunblind", "Backfill", "Fishplate"). Source typos (`SYMETRIC`, `COMMERICAL`) are corrected in the name only; the code stays as in the schema.
- **`[[Term]]` links** in definitions mark another IFC term. Plain single words (Length, Type, Water) are not linked, even when they are also a property code; identifiers (`[[IfcStair]]`, `[[OverallHeight]]`, enum literals) are.
- **Allowed-value labels** are plain text. bSDD shows brackets literally.

## Version note

The tests in `tests/test_to_bsdd.py` are version-general: scope and markup invariants run on any schema, the pinned counts (`EXPECTED_COUNTS`) are kept per version, and the count test is skipped for a version without an entry. IFC 4.3 is pinned. Anchors missing from a schema (`IfcContext` and the CRS entities in IFC 2x3) are skipped with a log line.

## Run it

```bash
cd code
python -m generators ../schemas/ifc4x3_add2.uml --output ../output --only bsdd pot   # IFC.json and pot/*.pot
python -m pytest tests/test_to_bsdd.py tests/test_name_improve.py
```
