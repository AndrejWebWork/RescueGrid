import type { ExpressionSpecification, Map } from "maplibre-gl";

export type MapQuality = "high" | "medium" | "low";

const TERRAIN_TILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png";
const TERRAIN_ATTRIBUTION =
  "Terrain mesh: Mapzen/AWS terrarium tiles (SRTM and other public DEMs). Not a Copernicus GLO-30 mesh.";

const HEIGHT = [
  "case",
  [">", ["to-number", ["coalesce", ["get", "render_height"], 0]], 0],
  ["to-number", ["get", "render_height"]],
  [">", ["to-number", ["coalesce", ["get", "height"], 0]], 0],
  ["to-number", ["get", "height"]],
  [">", ["to-number", ["coalesce", ["get", "levels"], 0]], 0],
  ["*", ["to-number", ["get", "levels"]], 3.1],
  10,
] as unknown as ExpressionSpecification;

function paint(map: Map, id: string, name: string, value: unknown) {
  if (map.getLayer(id)) map.setPaintProperty(id, name, value as never);
}

function layout(map: Map, id: string, name: string, value: unknown) {
  if (map.getLayer(id)) map.setLayoutProperty(id, name, value as never);
}

function qualityBits(quality: MapQuality) {
  if (quality === "low") {
    return { terrain: false, sky: false, woods: false, lanes: false, labelsFrom: 16, buildingMin: 15, exaggeration: 0 };
  }
  if (quality === "medium") {
    return { terrain: true, sky: false, woods: false, lanes: false, labelsFrom: 15, buildingMin: 14, exaggeration: 1.05 };
  }
  return { terrain: true, sky: true, woods: false, lanes: true, labelsFrom: 14, buildingMin: 14, exaggeration: 1.12 };
}

export function terrainCredit(): string {
  return TERRAIN_ATTRIBUTION;
}

export function applyCity3d(
  map: Map,
  options: { enabled: boolean; day: boolean; quality: MapQuality },
) {
  if (!map.getStyle()) return;
  const bits = qualityBits(options.quality);
  const live = options.enabled && bits.terrain;
  ensureTerrainSource(map);
  ensureSky(map, options.day);
  ensureHillshade(map);
  ensureWoods(map, options.day);
  ensureLanes(map, options.day);
  ensureBuildings(map, options.day, bits.buildingMin);
  try {
    map.setTerrain(live ? { source: "terrain-dem", exaggeration: bits.exaggeration } : null);
  } catch {
    /* raster-dem can fail on the canvas fallback style */
  }
  map.setMaxPitch(options.enabled ? 75 : 0);
  layout(map, "sky", "visibility", options.enabled && bits.sky ? "visible" : "none");
  layout(map, "terrain-hillshade", "visibility", "none");
  layout(map, "woods-3d", "visibility", "none");
  layout(map, "lane-center", "visibility", options.enabled && bits.lanes ? "visible" : "none");
  layout(map, "buildings-3d", "visibility", options.enabled ? "visible" : "none");
  layout(map, "building", "visibility", options.enabled ? "none" : "visible");
  paintLight(map, options.day, options.enabled);
  paintBuildings(map, options.day);
  paintWoods(map, options.day);
  paintHillshade(map, options.day);
  paintSky(map, options.day);
  paintLanes(map, options.day);
  paintWater(map, options.day, options.enabled);
  applyLandmarkLabels(map, options.enabled, bits.labelsFrom);
}

function ensureTerrainSource(map: Map) {
  if (map.getSource("terrain-dem")) return;
  try {
    map.addSource("terrain-dem", {
      type: "raster-dem",
      tiles: [TERRAIN_TILES],
      encoding: "terrarium",
      tileSize: 256,
      maxzoom: 12,
      attribution: TERRAIN_ATTRIBUTION,
    });
  } catch {
    /* canvas fallback has no raster-dem */
  }
}

function ensureHillshade(map: Map) {
  if (map.getLayer("terrain-hillshade") || !map.getSource("terrain-dem")) return;
  const before = map.getLayer("water") ? "water" : map.getLayer("landcover_wood") ? "landcover_wood" : undefined;
  map.addLayer(
    {
      id: "terrain-hillshade",
      type: "hillshade",
      source: "terrain-dem",
      maxzoom: 15,
      layout: { visibility: "none" },
      paint: {
        "hillshade-exaggeration": 0.38,
        "hillshade-illumination-anchor": "viewport",
        "hillshade-illumination-direction": 246,
      },
    },
    before,
  );
}

function ensureSky(map: Map, day: boolean) {
  if (map.getLayer("sky")) {
    paintSky(map, day);
    return;
  }
  try {
    map.addLayer({
      id: "sky",
      type: "sky",
      layout: { visibility: "none" },
      paint: {
        "sky-type": "atmosphere",
        "sky-atmosphere-sun": day ? [0.72, 0.12] : [0.92, 0.04],
        "sky-atmosphere-sun-intensity": day ? 14 : 4,
      },
    } as never);
  } catch {
    /* older styles reject sky */
  }
}

function ensureWoods(map: Map, day: boolean) {
  if (map.getLayer("woods-3d") || !map.getSource("openmaptiles")) return;
  try {
  map.addLayer(
    {
      id: "woods-3d",
      type: "fill-extrusion",
      source: "openmaptiles",
      "source-layer": "landcover",
      minzoom: 13,
      filter: ["match", ["get", "class"], ["wood", "grass"], true, false],
      layout: { visibility: "none" },
      paint: {
        "fill-extrusion-color": day ? "#9bb784" : "#173322",
        "fill-extrusion-height": ["match", ["get", "class"], "wood", 9, 1.2],
        "fill-extrusion-opacity": 0.38,
        "fill-extrusion-vertical-gradient": true,
      },
    },
    map.getLayer("highway_path") ? "highway_path" : undefined,
  );
  } catch {
    /* landcover may be absent on the canvas fallback */
  }
}

function ensureLanes(map: Map, day: boolean) {
  if (map.getLayer("lane-center") || !map.getSource("openmaptiles")) return;
  try {
  map.addLayer({
    id: "lane-center",
    type: "line",
    source: "openmaptiles",
    "source-layer": "transportation",
    minzoom: 16,
    filter: ["all", ["match", ["get", "class"], ["motorway", "trunk", "primary", "secondary"], true, false], ["!=", ["get", "brunnel"], "tunnel"]],
    layout: { visibility: "none" },
    paint: {
      "line-color": day ? "#f7fafc" : "#d7e3f0",
      "line-width": ["interpolate", ["linear"], ["zoom"], 16, 0.6, 18, 1.4],
      "line-dasharray": [2, 6],
      "line-opacity": 0.75,
    },
  });
  } catch {
    /* transportation layer ids vary by style */
  }
}

function ensureBuildings(map: Map, day: boolean, minzoom: number) {
  if (!map.getSource("openmaptiles")) return;
  if (!map.getLayer("buildings-3d")) {
    map.addLayer(
      {
        id: "buildings-3d",
        type: "fill-extrusion",
        source: "openmaptiles",
        "source-layer": "building",
        minzoom,
        paint: {
          "fill-extrusion-color": day ? "#d5dbe2" : "#1a2430",
          "fill-extrusion-height": HEIGHT,
          "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], ["get", "min_height"], 0],
          "fill-extrusion-opacity": 0.9,
          "fill-extrusion-vertical-gradient": false,
        },
      },
      map.getLayer("highway_path") ? "highway_path" : undefined,
    );
  } else {
    map.setLayerZoomRange("buildings-3d", minzoom, 24);
    paintBuildings(map, day);
  }
}

function paintBuildings(map: Map, day: boolean) {
  paint(map, "buildings-3d", "fill-extrusion-color", [
    "interpolate",
    ["linear"],
    ["coalesce", ["get", "render_height"], 10],
    8,
    day ? "#e4e8ed" : "#151c26",
    24,
    day ? "#c5ccd4" : "#243040",
    50,
    day ? "#b7c0ca" : "#2c3a4c",
  ]);
  paint(map, "buildings-3d", "fill-extrusion-height", HEIGHT);
}

function paintWoods(map: Map, day: boolean) {
  paint(map, "woods-3d", "fill-extrusion-color", day ? "#9bb784" : "#173322");
}

function paintHillshade(map: Map, day: boolean) {
  paint(map, "terrain-hillshade", "hillshade-shadow-color", day ? "#5c5348" : "#02050a");
  paint(map, "terrain-hillshade", "hillshade-highlight-color", day ? "#fff4dc" : "#8aa6c4");
  paint(map, "terrain-hillshade", "hillshade-accent-color", day ? "#8a7a62" : "#1b2836");
  paint(map, "terrain-hillshade", "hillshade-exaggeration", day ? 0.42 : 0.28);
}

function paintSky(map: Map, day: boolean) {
  paint(map, "sky", "sky-atmosphere-sun", day ? [0.72, 0.12] : [0.92, 0.04]);
  paint(map, "sky", "sky-atmosphere-sun-intensity", day ? 14 : 4);
  paint(map, "sky", "sky-atmosphere-color", day ? "#7eafd6" : "#081018");
  paint(map, "sky", "sky-atmosphere-halo-color", day ? "#f3e0bc" : "#1c334c");
}

function paintLanes(map: Map, day: boolean) {
  paint(map, "lane-center", "line-color", day ? "#f7fafc" : "#c5d3e2");
}

function paintWater(map: Map, day: boolean, enabled: boolean) {
  paint(map, "water", "fill-color", day ? (enabled ? "#b9d4e8" : "#d4e2ee") : enabled ? "#062033" : "#07131c");
  paint(map, "waterway", "line-color", day ? "#8fb4cc" : "#1a4a68");
  paint(map, "waterway", "line-width", enabled ? ["interpolate", ["linear"], ["zoom"], 10, 1.2, 14, 3.4, 17, 8] : 1);
  paint(map, "landuse_park", "fill-color", day ? "#d5e6c8" : "#0c2418");
  paint(map, "landcover_wood", "fill-color", day ? "#c5d8b4" : "#0a1a12");
}

function paintLight(map: Map, day: boolean, enabled: boolean) {
  try {
    map.setLight({
      anchor: "viewport",
      color: day ? "#fff3e0" : "#7f9ab8",
      intensity: enabled ? (day ? 0.46 : 0.24) : 0.35,
      position: [1.15, 210, enabled ? 28 : 15],
    });
  } catch {
    /* light is optional on the canvas fallback */
  }
}

function applyLandmarkLabels(map: Map, enabled: boolean, fromZoom: number) {
  const field = (keys: string[]) =>
    [
      "step",
      ["zoom"],
      "",
      fromZoom,
      ["coalesce", ...keys.map((key) => ["get", key]), ""],
    ] as unknown as ExpressionSpecification;
  layout(map, "hospitals", "text-field", field(["name", "label"]));
  layout(map, "hospitals", "text-size", 12);
  layout(map, "hospitals", "text-offset", [0, 1.45]);
  layout(map, "hospitals", "text-anchor", "top");
  layout(map, "hospitals", "text-optional", true);
  layout(map, "shelters", "text-field", enabled ? field(["name", "label"]) : "");
  layout(map, "city-places", "text-size", enabled ? 12 : 11);
}

export function startFpsLoop(onFps: (fps: number) => void): () => void {
  let frames = 0;
  let last = performance.now();
  let raf = 0;
  const tick = (now: number) => {
    frames += 1;
    if (now - last >= 500) {
      onFps(Math.round((frames * 1000) / (now - last)));
      frames = 0;
      last = now;
    }
    raf = requestAnimationFrame(tick);
  };
  raf = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(raf);
}
