# Acknowledgments

MagPI exists because of the people and open-source projects below. Thank you.

### Christopher B. Hanni, creator and maintainer
GIS analyst and architect of MagPI. Chris set the vision, designed the analyst workflows, the Python geoprocessing
back end and the orchestration logic, and reviewed and directed every change. The goal: sovereign, open geospatial
tooling that any agency can run on its own Linux servers.

### AI pair-programmers
- **Google Gemini (Antigravity):** wrote most of the code under Chris's direction, including the React Flow
  Visual IDE, the local Python daemon and the visual node pipelines.
- **Claude (Anthropic):** the honesty pass (`MagPINotImplemented`, no mock outputs) and `magpi.indices`.

Every AI-written change is reviewed and run by a human before it is merged.

### The open-source foundation
MagPI is a translation layer. The heavy lifting is done by GDAL/OGR, GeoPandas, Shapely, Rasterio, NumPy, SciPy,
pyproj, Fiona, PyTorch and React Flow. Thanks also to the OSGeo community, and to the Copernicus programme and
Element 84 Earth Search for open Sentinel-2 data.

See [CONTRIBUTORS.md](./CONTRIBUTORS.md) for how to be credited, and [CITATION.cff](./CITATION.cff) to cite MagPI.

---
*"Full freedoms forever."*
