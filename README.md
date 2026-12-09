# 🧭 **MagPI (Magnetic & Planetary Integrations)**
An open-source Python translation matrix designed to liberate geospatial workflows from proprietary dependencies.

**Change one line:** `import arcpy` → `import magpi as arcpy`. Your script runs on Linux, on top of GeoPandas, Shapely, Rasterio and NumPy.

| | |
|---|---|
| 🗺️ **See it in use** | [atlas.nexavision.tech](https://atlas.nexavision.tech): Nexa Atlas, a free public map built on the same open stack |
| 📦 **Atlas source** | [github.com/NexaVisionTech/nexa-atlas](https://github.com/NexaVisionTech/nexa-atlas) |
| ⚖️ **License** | GNU GPLv3 ([LICENSE](./LICENSE)) |
| 📝 **Cite / credit** | [CITATION.cff](./CITATION.cff) · [CONTRIBUTORS.md](./CONTRIBUTORS.md) |

## 🌍 **The Mission**
The modern geospatial industry is heavily reliant on proprietary, closed-source ecosystems (e.g., ESRI's `arcpy`). These systems mandate expensive licenses, lock users into Windows environments, and introduce massive computational bottlenecks by resisting native Linux deployment and vectorized array processing.

### 💰 The Economics of the Monopoly
The economic case for an open-source alternative is staggering. Federal agencies spend an estimated **$750M–$1B annually** on ESRI products. Per analyst, that's $10,000–$16,000/year just in software licensing. GIS analysts make $67K–$91K on average. If MagPI can cut even half that licensing burden, we're talking hundreds of millions freed up — for better pay, more hires, or direct taxpayer savings.

MagPI is strictly licensed under the **GNU GPLv3**, ensuring it remains free and open for the community forever. For agencies looking to transition off proprietary ecosystems, NexaVision offers honest, paid consulting and enterprise support.

### **MagPI is a Trojan Horse for open-source freedom.** It operates on two fronts:

1. **The Translation Matrix:** It acts as an intercept layer. By simply changing one line of legacy code from import arcpy to import magpi as arcpy, users can execute their existing geospatial scripts natively on Linux servers. MagPI intercepts the legacy commands and routes them through lightning-fast, open-source libraries like geopandas, rasterio, and shapely.

2. **The Visual IDE:** A fully integrated, browser-based node editor that allows analysts to build topological processing pipelines via drag-and-drop, and execute them natively on the host OS via a local Python Daemon.

## 🚀 Quick Start (Conceptual)
### The goal of MagPI is zero-friction adoption for legacy GIS analysts. 

#### - Before: `import arcpy`
#### - Now: `import magpi as arcpy`
### **Training over for arcpy users!**

**Before** (Requires a Windows machine and an expensive Spatial Analyst license):
```python
import arcpy
arcpy.analysis.Buffer("roads.shp", "roads_buf.shp", "50 METERS")
```

**After** (Executes natively on an Ubuntu server using pure vectorized Python arrays):
```python
import magpi as arcpy
arcpy.analysis.Buffer("roads.shp", "roads_buf.shp", "50 METERS")
```

### 🧰 Rosetta Stone: same calls, open engines underneath

```python
import magpi as arcpy

arcpy.analysis.Buffer("roads.shp", "roads_buf.shp", "50 METERS")      # GeoPandas / Shapely
arcpy.analysis.Clip("parcels.shp", "city_limits.shp", "parcels_city.shp")
arcpy.analysis.SpatialJoin("schools.shp", "tracts.shp", "schools_tracts.shp")
arcpy.analysis.Near("hydrants.shp", "buildings.shp")
```

`arcpy.analysis` today covers `Buffer, Clip, Intersect, Erase, SpatialJoin, Select, Union, Identity, SymDiff, Near, GenerateNearTable`.

## 🛰️ Spectral indices (Sentinel-2)

`magpi.indices` is plain NumPy. Nodata stays `NaN` (never a fake 0), so a cloud or an edge can't pass as "no water" or "no vegetation".

```python
import numpy as np
from magpi import indices as ix

# Sentinel-2 L2A bands as arrays (B02 blue, B03 green, B04 red, B08 NIR, B11 SWIR1, B12 SWIR2)
blue, green, red, nir = (ix.to_reflectance(b) for b in (b02, b03, b04, b08))
swir1, swir2 = ix.to_reflectance(b11), ix.to_reflectance(b12)   # 20 m bands, resampled to 10 m

ndvi  = ix.ndvi(nir, red)                     # vegetation
ndwi  = ix.ndwi(green, nir)                   # open water (McFeeters 1996)
mndwi = ix.mndwi(green, swir1)                # water, better in built-up areas (Xu 2006)
awei  = ix.awei_sh(blue, green, nir, swir1, swir2)  # water with shadow suppression (Feyisa 2014)

clear = ix.scl_clear(scl)                     # drop cloud / shadow / snow pixels using the SCL band
water = ix.threshold(np.where(clear, mndwi, np.nan), 0.0)
```

[`scripts/s2_habitat_sandbox.py`](./scripts/s2_habitat_sandbox.py) runs this end to end on free Earth Search Sentinel-2 L2A COGs. It uses windowed reads and checks itself against known water and the SCL mask.

## 🚫 No silent fakes

If MagPI can't really do something yet, it says so. It never returns a made-up file or number.

- Any `arcpy` name MagPI doesn't have raises `MagPINotImplemented`. That error is both an `AttributeError` and a `NotImplementedError`, so `hasattr()` and `try/except` behave as you'd expect.
- Tools that are still drafts carry `@not_implemented("reason")` and raise with that reason. The draft code is kept for contributors.
- Today: about **160 public functions and classes across 34 modules**, of which **11 raise `MagPINotImplemented`** (6 in `geoai`, 3 in `plenum`, 2 in `photogrammetry`). "Present" does not mean full argument-for-argument parity with ArcGIS. Please open an issue when a signature or result differs.

```python
import magpi as arcpy
from magpi._honest import MagPINotImplemented

try:
    arcpy.SomeToolWeDontHaveYet()
except MagPINotImplemented as e:
    print(e)   # tells you it's missing; nothing is faked
```

## 🖥️ Quick Start (The Visual IDE)

### To launch the drag-and-drop Model Builder:

1. Launch the Matrix Daemon (The Execution Engine)
```
python -c "import magpi.ui; magpi.ui.LaunchCanvas()"
```

2. Launch the Web UI (In a new terminal)
```
cd magpi/gui
npm install
npm run dev
```

Navigate to http://localhost:5173 to access the IDE.


## 🌐 The MagPI Reference System (MRS) & Cellular Transcription
Traditional GIS engines attempt to load massive 50GB vector files into system memory all at once, leading to crashes and computational bottlenecks. MagPI resolves this using the **MagPI Reference System (MRS)**—a scalable, dynamic cellular architecture inspired by the military grid reference system (MGRS).

- **Hybrid Cellular Transcription**: MagPI never brute-forces rendering. Massive datasets are first visualized as glassmorphism "footprints". Users generate an MRS grid (a "Fishnet") over the footprint, and interactively transcribe specific grid cells to trigger high-resolution spatial queries on-demand.
- **Surgical Grid Parsing & Topological Routing**: Users can surgically define grid dimensions (Rows/Columns) via the UI. MagPI guarantees data lineage by topologically auto-routing new Fishnet nodes to their parent vector inputs with physical bezier edges.
- **Adaptive Seamline Buffers & Centroid Ownership**: To prevent building polygons from being split in half across grid lines, MagPI utilizes centroid-based ownership and adaptive seamline buffers. This ensures complete structural integrity for Computer Vision and Deep Learning pipelines.
- **Tensor Brew Integration**: By breaking massive regions into standardized MRS cells, MagPI can pipe perfectly standardized data chunks directly into the PyTorch-powered **Tensor Brew** engine for parallel processing and object detection.

## 🔐 Optimistic Spatial Checkouts (Serverless Collaboration)
A major innovation within MagPI is how it handles multi-user collaboration without the overhead of a massive Spatial Database Engine (SDE) like PostGIS or Enterprise Geodatabases. 

By leveraging the **MRS Fishnet Grid**, MagPI enables "Optimistic Spatial Checkouts":
1. **Centroid-Based Locking**: Users can select a specific Fishnet grid cell on the map.
2. **Sidecar Generation**: MagPI generates a lightweight `.lock` sidecar file for that specific grid ID.
3. **Local Editing**: The specific chunk of the parent GeoJSON/Shapefile is checked out into a local edit session. Other users are warned that the grid is "locked".
4. **DNA Splicing**: Once edits are complete, the user "zips" the chunk back up, and MagPI automatically splices the delta back into the master dataset and releases the lock.


## 🏗️ Architecture & Routing
MagPI operates by mapping proprietary modules to their open-source C-backed equivalents.

``` mermaid
graph TD
    %% Styling
    classDef ui fill:#0f172a,stroke:#10b981,stroke-width:2px,color:#f1f5f9
    classDef daemon fill:#1e293b,stroke:#3b82f6,stroke-width:2px,color:#f1f5f9
    classDef engine fill:#334155,stroke:#8b5cf6,stroke-width:2px,color:#f1f5f9
    classDef disk fill:#020617,stroke:#64748b,stroke-width:2px,color:#94a3b8
    classDef airflow fill:#4338ca,stroke:#818cf8,stroke-width:2px,color:#f1f5f9
    classDef lock fill:#7f1d1d,stroke:#f87171,stroke-width:2px,color:#fef2f2

    %% Nodes
    subgraph UI["Web Browser (React/Vite)"]
        Canvas[Node Canvas IDE]:::ui
        Script[Code Generator]:::ui
        AirflowExport[Airflow DAG Generator]:::ui
        FishnetUI[Spatial Checkout UI]:::ui
    end

    subgraph DAEMON["Local Python Server (Port 8080)"]
        API[MagPI HTTP POST/GET]:::daemon
        Interpreter[Conda Python Environment]:::daemon
        Registry[Academic Registry API]:::daemon
    end

    subgraph ENGINE["MagPI Translation Matrix"]
        ArcpyBridge[import magpi as arcpy]:::engine
        GeoPandas[Vector Engine: geopandas/shapely]:::engine
        Rasterio[Raster Engine: rasterio/scipy]:::engine
        Community[Community Plugins]:::engine
        CheckoutLogic[MRS Lock Manager]:::engine
    end

    subgraph OS["Linux File System"]
        Inputs[(Raw Imagery / Shp)]:::disk
        Outputs[(Clipped / GeoAI Chips)]:::disk
        Locks[(".lock Sidecar Files")]:::lock
    end

    %% Connections
    Canvas -->|Compiles Pipeline| Script
    Canvas -->|Exports Pipeline| AirflowExport
    Canvas -->|Requests Grid Lock| FishnetUI
    FishnetUI -->|POST /api/lock| API
    
    AirflowExport -->|Deploys to| Airflow[Apache Airflow Orchestration]:::airflow
    Script -->|POST /api/run| API
    Canvas -->|Fetches Citations| Registry
    
    API -->|Executes Payload| Interpreter
    Interpreter --> ArcpyBridge
    Interpreter --> Community
    Interpreter --> CheckoutLogic
    
    ArcpyBridge --> GeoPandas
    ArcpyBridge --> Rasterio
    CheckoutLogic -->|Generates/Releases| Locks
    
    Inputs -->|Read| Rasterio
    Inputs -->|Read| GeoPandas
    GeoPandas -->|Write| Outputs
    Rasterio -->|Write| Outputs
    
    API -->|Live Console Logs| Canvas
```
###

# 📚 **The MagPI Spatial Lexicon**
To ensure precision across engine workflows and the visual IDE, MagPI standardizes the following spatial terminology:
- **Extent**: Universal spatial bounding coordinates (the universal frame of reference).
- **Footprint**: The coverage area of a sensor collection, or specific discrete geometries (e.g., building footprints, satellite swath).
- **AOI (Area of Interest)**: A user-defined polygon/extent explicitly used for clipping, filtering, and defining the bounds of an analytical workflow. Also referred to as Study Area, Area of Project Focus, or Processing Focus.

# 🗺️ **Project Roadmap (honest status)**
This table is counted from the code: public functions and classes per module, and how many of them raise `MagPINotImplemented`.

| Module | Engine underneath | Public | Not yet (raises) |
|---|---|---:|---:|
| `management` | GeoPandas, Fiona | 19 | 0 |
| `messaging` / `messages` | stdlib logging | 13 / 4 | 0 |
| `wfs` | STAC (Earth Search / Copernicus) | 12 | 0 |
| `analysis` | Shapely, GeoPandas | 11 | 0 |
| `da` | cursors over GeoPandas | 9 | 0 |
| `parameters` | toolbox parameter objects | 9 | 0 |
| `indices` | NumPy (Sentinel-2 indices) | 8 | 0 |
| `geoai` | HuggingFace / PyTorch | 8 | 6 |
| `sa` / `ia` | Rasterio, NumPy, SciPy | 7 / 7 | 0 |
| `core` / `classes` | shared types | 7 / 6 | 0 |
| `conversion`, `server` | GDAL / OGR, HTTP | 5 / 5 | 0 |
| `ui` | Visual IDE canvas | 4 | 0 |
| `plenum` | MRS / Fishnet research | 3 | 3 |
| `photogrammetry` | research | 2 | 2 |
| others (`db`, `ml`, `lr`, `mp`, `na`, `ga`, `ddd`, …) | small shims | 1–4 each | 0 |

Also in the repo: the **Community Plugin Engine**, the **Apache Airflow export** and the **Academic Registry**. Progress is tracked in GitHub Projects (Kanban).

# 📖 **The MagPI Doctrine**
Before contributing or building complex pipelines, please review our official operating semantics:
👉 **[Read the MAGPI DOCTRINE](./MAGPI_DOCTRINE.md)**

# 🤝 Contributing
MagPI is an initiative of The NexaVision and the Tech Union. We welcome pull requests from data scientists, GIS developers, and open-source advocates who want to help translate specific modules.

Please review our translation philosophy before submitting a PR:
1. Speed: Always prioritize vectorized numpy/pandas operations over row-by-row iteration.
2. Parity: Function signatures (arguments) must match the legacy system exactly to prevent user-side refactoring.
3. Format Freedom: Encourage the conversion of proprietary formats (File Geodatabases) to open standards (GeoPackage, PostGIS).
Contributors are credited in [CONTRIBUTORS.md](./CONTRIBUTORS.md). To cite MagPI, use [CITATION.cff](./CITATION.cff) (GitHub shows a "Cite this repository" button).

### Built with intent by Christopher B. Hanni and the Gaian Mind.