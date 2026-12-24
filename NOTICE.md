# Notice

The bundled networks in `backend/app/ingestion/toy.py` and `backend/app/ingestion/skopje.py` are original schematic graphs. Neighborhood names in the Skopje twin are ordinary geographic labels. The centerlines are straight segments drawn for the simulator. They are not copied from OpenStreetMap.

`scripts/prepare_skopje_osm.py` can download a bounded Centar extract from Overpass. That download and any graph derived from it are OpenStreetMap data © OpenStreetMap contributors, licensed under ODbL. They are written under gitignored `data/raw` and `data/processed` and are not part of the committed tree. Attribution and share-alike obligations are described at https://www.openstreetmap.org/copyright. The file `data/synthetic/osm/mini_district.osm` is an original fixture, not an OSM extract. WorldPop, GHSL and Copernicus EMS each have their own terms and are not bundled here.

Python dependencies include FastAPI, Pydantic, NetworkX, NumPy and OR-Tools. Their licenses stay with those projects. OR-Tools is used as the CP-SAT solver for the assignment stages.

Cached Skopje context layers (see Data sources in the app) cite OpenStreetMap (ODbL), the State Statistical Office / MakStat, City of Skopje tables on data.gov.mk (CC0), Open-Meteo (CC BY 4.0), pulse.eco, USGS, EMSC, and JRC WMS snapshots. OSM points are tagged objects, not a city inventory.

3D vehicle and pedestrian meshes in the command map are original Rescue Grid low-poly geometry, released as CC0. They are not scans of real people or fleet vehicles. One pedestrian figure stands for a group (default 500 people). Terrain mesh tiles are Mapzen/AWS terrarium (SRTM and other public DEMs).
