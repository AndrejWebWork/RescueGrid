import { useEffect, useRef, useState } from "react";
import maplibregl, { type GeoJSONSource, type Map } from "maplibre-gl";
import type { FeatureCollection } from "./api";
import { mapGlyphs } from "./mapGlyphs";
import { indexEdges, moverFeatures, type MotionClock } from "./motion";

export type MapLayers = {
  roads: boolean;
  access: boolean;
  demand: boolean;
  shelters: boolean;
  hazards: boolean;
  water: boolean;
  hospitals: boolean;
};

type Props = {
  networkId: string;
  data: FeatureCollection | null;
  closed: string[];
  selected: string | null;
  layers: MapLayers;
  onSelect: (edgeId: string) => void;
  water?: FeatureCollection | null;
  selectedWater?: string | null;
  onSelectWater?: (sourceId: string) => void;
  hospitals?: FeatureCollection | null;
  onSelectHospital?: (hospitalId: string) => void;
  posts?: FeatureCollection | null;
  className?: string;
  motion?: MotionClock | null;
  plainLabel?: string;
  theme?: "night" | "day";
};

const empty: FeatureCollection = { type: "FeatureCollection", features: [] };
const clicksWired = new WeakSet<Map>();
const CITY = "https://tiles.openfreemap.org/styles/dark";
const BASEMAP = { night: CITY, day: CITY };

function canvasStyle(): maplibregl.StyleSpecification {
  const day = document.documentElement.dataset.theme === "day";
  return {
    version: 8,
    sources: {},
    layers: [{ id: "background", type: "background", paint: { "background-color": day ? "#f3f0e8" : "#000000" } }],
  };
}

function memberIds(properties: Record<string, unknown>): string[] {
  const raw = properties.members;
  if (typeof raw === "string" && raw.length) return raw.split(",");
  const id = properties.id;
  return id ? [String(id)] : [];
}

export function MapView({
  networkId,
  data,
  closed,
  selected,
  layers,
  onSelect,
  water,
  selectedWater,
  onSelectWater,
  hospitals,
  onSelectHospital,
  posts,
  className,
  motion,
  plainLabel,
  theme = "night",
}: Props) {
  const host = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<Map | null>(null);
  const fitted = useRef("");
  const flown = useRef<string | null>(null);
  const onSelectRef = useRef(onSelect);
  const onWaterRef = useRef(onSelectWater);
  const onHospitalRef = useRef(onSelectHospital);
  const [plain, setPlain] = useState(false);
  const edgeIndex = useRef(indexEdges([]));
  const motionRef = useRef(motion);
  const paintRef = useRef<(() => void) | null>(null);
  const themeReady = useRef(false);
  const basemapHold = useRef(false);
  onSelectRef.current = onSelect;
  onWaterRef.current = onSelectWater;
  onHospitalRef.current = onSelectHospital;
  motionRef.current = motion; // latest motion clock for the animation loop

  useEffect(() => {
    if (!host.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: host.current,
      style: BASEMAP[document.documentElement.dataset.theme === "day" ? "day" : "night"],
      center: [21.43, 41.997],
      zoom: 12,
      attributionControl: { customAttribution: "City streets © OpenStreetMap. Exercise overlay is not live traffic." },
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    const fellBack = { current: false };
    const useCanvas = () => {
      if (fellBack.current || basemapHold.current) return;
      fellBack.current = true;
      setPlain(true);
      map.setStyle(canvasStyle());
    };
    let mounting = false;
    let dressed = false;
    map.on("style.load", () => {
      dressed = false;
    });
    const restoreOverlay = () => {
      if (!dressed && map.getLayer("background")) {
        try {
          dressCity(map);
        } catch {
          /* keep the loaded city style if one paint update is rejected */
        }
        dressed = true;
      }
      if (mounting || !map.getStyle() || map.getLayer("hospitals")) return;
      mounting = true;
      void mountOverlay(map, {
        onReady: () => paintRef.current?.(),
        onSelect: (id) => onSelectRef.current(id),
        onWater: (id) => onWaterRef.current?.(id),
        onHospital: (id) => onHospitalRef.current?.(id),
      }).finally(() => {
        mounting = false;
      });
    };
    map.on("load", restoreOverlay);
    map.on("styledata", restoreOverlay);
    map.on("error", (event) => {
      if (map.getLayer("background")) return;
      const message = String(event.error?.message ?? "");
      if (/style|ajaxError/i.test(message) && !/tile/i.test(message)) useCanvas();
    });
    const giveUp = window.setTimeout(() => {
      if (!map.getLayer("background")) useCanvas();
    }, 8000);
    mapRef.current = map;
    const observer = new ResizeObserver(() => map.resize());
    observer.observe(host.current);
    return () => {
      window.clearTimeout(giveUp);
      observer.disconnect();
      map.remove();
      mapRef.current = null;
      fitted.current = "";
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (!themeReady.current) {
      themeReady.current = true;
      return;
    }
    basemapHold.current = true;
    setPlain(false);
    map.setStyle(BASEMAP[theme], { diff: false });
    map.once("style.load", () => {
      basemapHold.current = false;
    });
  }, [theme]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const closedSet = new Set(closed);
    const sourceData: FeatureCollection = {
      type: "FeatureCollection",
      features: (data?.features ?? []).map((feature) => {
        const members = memberIds(feature.properties);
        return {
          ...feature,
          properties: {
            ...feature.properties,
            closed: members.some((id) => closedSet.has(id)) ? 1 : 0,
            selected: members.includes(String(selected ?? "")) || feature.properties.id === selected ? 1 : 0,
            accessible: Number(feature.properties.accessible ?? 0),
          },
        };
      }),
    };
    const apply = () => {
      paintRef.current = apply;
      if (!map.getSource("net")) return;
      (map.getSource("net") as GeoJSONSource).setData(sourceData as unknown as GeoJSON.FeatureCollection);
      if (fitted.current !== networkId && sourceData.features.length) {
        const bounds = new maplibregl.LngLatBounds();
        for (const feature of sourceData.features) {
          const coords = feature.geometry.coordinates;
          if (feature.geometry.type === "Point") bounds.extend(coords as [number, number]);
          else if (feature.geometry.type === "LineString") {
            for (const pair of coords as number[][]) bounds.extend(pair as [number, number]);
          }
        }
        if (!bounds.isEmpty()) map.fitBounds(bounds, { padding: 48, duration: 600 });
        fitted.current = networkId;
      }
      const show = (id: string, visible: boolean) => {
        if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
      };
      show("roads", layers.roads);
      show("roads-bridge", layers.roads);
      show("roads-access", layers.access);
      show("roads-closed", layers.hazards);
      show("roads-closed-mark", layers.hazards);
      show("demand", layers.demand);
      show("shelters", layers.shelters);
      show("water-points", layers.water);
      show("hospitals", layers.hospitals);
      show("posts", layers.hazards);
      show("posts-dot", layers.hazards);
      const postSource = map.getSource("posts") as GeoJSONSource | undefined;
      postSource?.setData((posts ?? empty) as unknown as GeoJSON.FeatureCollection);
      const waterSource = map.getSource("water") as GeoJSONSource | undefined;
      const waterData: FeatureCollection = {
        type: "FeatureCollection",
        features: (water?.features ?? []).map((feature) => ({
          ...feature,
          properties: { ...feature.properties, selected: feature.properties.id === selectedWater ? 1 : 0 },
        })),
      };
      waterSource?.setData(waterData as unknown as GeoJSON.FeatureCollection);
      const hospitalSource = map.getSource("hospitals") as GeoJSONSource | undefined;
      hospitalSource?.setData((hospitals ?? empty) as unknown as GeoJSON.FeatureCollection);
      if (selectedWater && flown.current !== selectedWater) {
        const chosen = waterData.features.find((feature) => feature.properties.id === selectedWater);
        if (chosen && chosen.geometry.type === "Point") {
          flown.current = selectedWater;
          map.flyTo({ center: chosen.geometry.coordinates as [number, number], zoom: Math.max(map.getZoom(), 12) });
        }
      }
    };
    paintRef.current = apply;
    if (map.isStyleLoaded() && map.getSource("net")) apply();
    else map.once("idle", apply);
    edgeIndex.current = indexEdges(data?.features ?? []);
  }, [data, closed, selected, networkId, layers, water, selectedWater, hospitals, posts]);

  useEffect(() => {
    let frame = 0;
    let started = performance.now();
    let anchor = Number.NaN;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const loop = (now: number) => {
      const map = mapRef.current;
      const source = map?.getSource("motion") as GeoJSONSource | undefined;
      const clock = motionRef.current;
      if (source && clock) {
        if (clock.timeS !== anchor) {
          anchor = clock.timeS;
          started = now;
        }
        const span = Math.max(0, clock.nextTimeS - clock.timeS);
        const extra = clock.playing && !reduce ? Math.min(span, ((now - started) / Math.max(clock.speedMs, 40)) * span) : 0;
        source.setData(moverFeatures(clock.timeS + extra, clock.movers, edgeIndex.current));
      } else if (source) {
        source.setData({ type: "FeatureCollection", features: [] });
      }
      frame = requestAnimationFrame(loop);
    };
    frame = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(frame);
  }, []);

  return (
    <>
      <div
        ref={host}
        className={className ? `map ${className}` : "map"}
        role="application"
        aria-label="Night city map of Skopje with the simulated road network. Not a live traffic picture."
      />
      {plain && plainLabel ? <p className="muted map-note">{plainLabel}</p> : null}
    </>
  );
}

function dressCity(map: Map) {
  const paint = (id: string, name: string, value: unknown) => {
    if (map.getLayer(id)) map.setPaintProperty(id, name, value as never);
  };
  paint("background", "background-color", "#000000");
  paint("water", "fill-color", "#07131c");
  paint("waterway", "line-color", "#1a4a68");
  paint("landuse_park", "fill-color", "#0c2418");
  paint("landcover_wood", "fill-color", "#0a1a12");
  paint("landuse_residential", "fill-color", "#050505");
  paint("landuse_residential", "fill-opacity", 0.95);
  paint("building", "fill-color", "#141b24");
  paint("building", "fill-outline-color", "#314052");
  paint("highway_path", "line-color", "#2c3846");
  paint("highway_minor", "line-color", "#6d7d90");
  paint("highway_minor", "line-opacity", 1);
  paint("highway_minor", "line-width", ["interpolate", ["exponential", 1.4], ["zoom"], 11, 0.4, 13, 1.6, 16, 6, 18, 14]);
  paint("highway_major_casing", "line-color", "#000000");
  paint("highway_major_subtle", "line-opacity", 0);
  paint("highway_motorway_subtle", "line-opacity", 0);
  paint("highway_major_inner", "line-color", [
    "match",
    ["get", "class"],
    "trunk",
    "#f0c14a",
    "primary",
    "#f4f7fb",
    "secondary",
    "#d5dee8",
    "tertiary",
    "#9aabbd",
    "#d5dee8",
  ]);
  paint("highway_major_inner", "line-width", ["interpolate", ["exponential", 1.3], ["zoom"], 10, 1.1, 13, 3, 16, 8, 18, 16]);
  paint("highway_motorway_casing", "line-color", "#6e5520");
  paint("highway_motorway_inner", "line-color", "#f0c14a");
  paint("highway_name_other", "text-color", "#e8eef6");
  paint("highway_name_other", "text-halo-color", "#000000");
  paint("highway_name_other", "text-halo-width", 1.4);
  paint("highway_name_motorway", "text-color", "#ffe7a3");
  paint("highway_name_motorway", "text-halo-color", "#000000");
  paint("highway_name_motorway", "text-halo-width", 1.4);
  paint("water_name", "text-color", "#8eb4cc");
  paint("water_name", "text-halo-color", "#000000");
  for (const id of ["place_city", "place_city_large", "place_town", "place_suburb", "place_village"]) {
    paint(id, "text-color", id.startsWith("place_city") ? "#ffffff" : "#d5e0ec");
    paint(id, "text-halo-color", "#000000");
    paint(id, "text-halo-width", 1.3);
  }
  if (!map.getLayer("buildings-3d") && map.getSource("openmaptiles")) {
    map.addLayer(
      {
        id: "buildings-3d",
        type: "fill-extrusion",
        source: "openmaptiles",
        "source-layer": "building",
        minzoom: 14,
        paint: {
          "fill-extrusion-color": "#1c2633",
          "fill-extrusion-height": ["interpolate", ["linear"], ["zoom"], 14, 0, 15.2, ["coalesce", ["get", "render_height"], 12]],
          "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
          "fill-extrusion-opacity": 0.92,
        },
      },
      map.getLayer("highway_path") ? "highway_path" : undefined,
    );
  }
  const places = (id: string, classes: string[], minzoom: number) => {
    if (map.getLayer(id) || !map.getSource("openmaptiles")) return;
    map.addLayer(
      {
        id,
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "poi",
        minzoom,
        filter: ["match", ["get", "class"], classes, true, false],
        layout: {
          "icon-image": ["get", "class"],
          "icon-size": ["interpolate", ["linear"], ["zoom"], 12, 0.7, 16, 1.05],
          "text-field": ["step", ["zoom"], "", 15, ["coalesce", ["get", "name:latin"], ["get", "name_en"], ["get", "name"]]],
          "text-font": ["Noto Sans Regular"],
          "text-size": 11,
          "text-offset": [0, 1.05],
          "text-anchor": "top",
          "text-optional": true,
        },
        paint: {
          "text-color": "#e7eef8",
          "text-halo-color": "#000000",
          "text-halo-width": 1.1,
        },
      },
      map.getLayer("roads") ? "roads" : undefined,
    );
  };
  places("city-places", ["police", "fire_station", "railway", "town_hall", "library"], 12);
  places("city-places-local", ["school", "college", "fuel", "pharmacy", "place_of_worship"], 14);
  places("city-places-parking", ["parking"], 16);
}

async function mountOverlay(
  map: Map,
  hooks: {
    onReady: () => void;
    onSelect: (id: string) => void;
    onWater?: (id: string) => void;
    onHospital?: (id: string) => void;
  },
) {
  if (!map.getStyle() || map.getLayer("hospitals")) return;
  const blank = empty as unknown as GeoJSON.FeatureCollection;
  const ensureSources = () => {
    if (!map.getSource("net")) map.addSource("net", { type: "geojson", data: blank });
    if (!map.getSource("water")) map.addSource("water", { type: "geojson", data: blank });
    if (!map.getSource("hospitals")) map.addSource("hospitals", { type: "geojson", data: blank });
    if (!map.getSource("motion")) map.addSource("motion", { type: "geojson", data: blank });
    if (!map.getSource("posts")) map.addSource("posts", { type: "geojson", data: blank });
  };
  ensureSources();
  const glyphs = await mapGlyphs();
  if (!map.getStyle() || map.getLayer("hospitals")) return;
  ensureSources();
  for (const [name, image] of Object.entries(glyphs)) {
    if (!map.hasImage(name)) map.addImage(name, image, { pixelRatio: 2 });
  }
  const addLayer = (layer: maplibregl.LayerSpecification) => {
    if (!map.getLayer(layer.id)) map.addLayer(layer);
  };
  addLayer({
    id: "roads",
    type: "line",
    source: "net",
    filter: ["all", ["==", ["get", "kind"], "road"], ["!=", ["get", "closed"], 1]],
    paint: {
      "line-color": ["case", ["==", ["get", "bridge"], true], "#f0c14a", ["==", ["get", "selected"], 1], "#ffffff", "#7ec8ff"],
      "line-width": ["interpolate", ["linear"], ["zoom"], 11, ["case", ["==", ["get", "bridge"], true], 2.4, 1.1], 14, ["case", ["==", ["get", "selected"], 1], 6, ["==", ["get", "bridge"], true], 5, 2.4]],
      "line-opacity": 0.92,
    },
  });
  addLayer({
    id: "roads-closed",
    type: "line",
    source: "net",
    filter: ["all", ["==", ["get", "kind"], "road"], ["==", ["get", "closed"], 1]],
    paint: {
      "line-color": "#ff5d5d",
      "line-width": ["interpolate", ["linear"], ["zoom"], 11, 2.2, 14, 5],
      "line-dasharray": [1.2, 0.8],
    },
  });
  addLayer({
    id: "roads-bridge",
    type: "symbol",
    source: "net",
    filter: ["all", ["==", ["get", "kind"], "road"], ["==", ["get", "bridge"], true], ["!=", ["get", "closed"], 1]],
    layout: {
      "symbol-placement": "line",
      "symbol-spacing": 220,
      "icon-image": "mark-bridge",
      "icon-size": 0.55,
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });
  addLayer({
    id: "roads-closed-mark",
    type: "symbol",
    source: "net",
    filter: ["all", ["==", ["get", "kind"], "road"], ["==", ["get", "closed"], 1]],
    layout: {
      "symbol-placement": "line-center",
      "icon-image": "mark-closure",
      "icon-size": 0.62,
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });
  addLayer({
    id: "roads-access",
    type: "line",
    source: "net",
    filter: ["all", ["==", ["get", "kind"], "road"], ["==", ["get", "accessible"], 1], ["!=", ["get", "closed"], 1]],
    paint: { "line-color": "#79b8ff", "line-width": 1.6, "line-opacity": 0.35 },
  });
  addLayer({
    id: "demand",
    type: "symbol",
    source: "net",
    filter: ["==", ["get", "kind"], "demand"],
    layout: {
      "icon-image": "mark-demand",
      "icon-size": ["interpolate", ["linear"], ["zoom"], 10, 0.72, 14, 1.05],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });
  addLayer({
    id: "shelters",
    type: "symbol",
    source: "net",
    filter: ["==", ["get", "kind"], "shelter"],
    layout: {
      "icon-image": "mark-shelter",
      "icon-size": ["interpolate", ["linear"], ["zoom"], 10, 0.72, 14, 1.05],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });
  addLayer({
    id: "water-points",
    type: "symbol",
    source: "water",
    layout: {
      "icon-image": ["match", ["get", "status"], "low", "mark-water-low", "dry", "mark-water-dry", "contaminated", "mark-water-dry", "mark-water-available"],
      "icon-size": ["interpolate", ["linear"], ["zoom"], 10, ["case", ["==", ["get", "selected"], 1], 0.96, 0.72], 14, ["case", ["==", ["get", "selected"], 1], 1.28, 1.05]],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });
  addLayer({
    id: "motion",
    type: "symbol",
    source: "motion",
    layout: {
      "icon-image": ["get", "icon"],
      "icon-size": ["match", ["get", "kind"], "helicopter", 1.05, "ambulance", 0.98, 0.86],
      "icon-rotate": ["case", ["==", ["get", "kind"], "people"], 0, ["get", "bearing"]],
      "icon-rotation-alignment": "map",
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });
  addLayer({
    id: "hospitals",
    type: "symbol",
    source: "hospitals",
    layout: {
      "icon-image": ["match", ["get", "ownership"], "private", "mark-hospital-private", "mark-hospital-public"],
      "icon-size": ["interpolate", ["linear"], ["zoom"], 10, 0.78, 14, 1.08],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });
  addLayer({
    id: "posts-dot",
    type: "circle",
    source: "posts",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 7, 14, 11],
      "circle-color": "#3d8bff",
      "circle-stroke-width": 2,
      "circle-stroke-color": "#f4f8ff",
    },
  });
  addLayer({
    id: "posts",
    type: "symbol",
    source: "posts",
    layout: {
      "icon-image": "mark-cordon",
      "icon-size": ["interpolate", ["linear"], ["zoom"], 10, 1.15, 14, 1.45],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
      "text-field": "Police",
      "text-size": 11,
      "text-offset": [0, 1.35],
      "text-anchor": "top",
      "text-allow-overlap": true,
    },
    paint: {
      "text-color": "#d6e8ff",
      "text-halo-color": "#0b111a",
      "text-halo-width": 1.2,
    },
  });
  const hit = (event: maplibregl.MapMouseEvent, layerIds: string[]) => {
    const present = layerIds.filter((id) => map.getLayer(id));
    if (!present.length) return [];
    const pad = 10;
    return map.queryRenderedFeatures(
      [
        [event.point.x - pad, event.point.y - pad],
        [event.point.x + pad, event.point.y + pad],
      ],
      { layers: present },
    );
  };
  if (!clicksWired.has(map)) {
    clicksWired.add(map);
    map.on("click", (event) => {
    const hospital = hit(event, ["hospitals"])[0]?.properties?.id;
    if (hospital) {
      hooks.onHospital?.(String(hospital));
      return;
    }
    const waterId = hit(event, ["water-points"])[0]?.properties?.id;
    if (waterId) {
      hooks.onWater?.(String(waterId));
      return;
    }
    const road = hit(event, ["roads", "roads-closed", "roads-access"])[0]?.properties?.id;
    if (road) hooks.onSelect(String(road));
    });
  }
  map.on("mouseenter", "roads", () => {
    map.getCanvas().style.cursor = "pointer";
  });
  map.on("mouseleave", "roads", () => {
    map.getCanvas().style.cursor = "";
  });
  hooks.onReady();
}
