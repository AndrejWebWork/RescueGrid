import { useEffect, useRef, useState } from "react";
import maplibregl, { type GeoJSONSource, type Map } from "maplibre-gl";
import type { FeatureCollection } from "./api";
import { applyCity3d, type MapQuality } from "./city3d";
import { mapGlyphs } from "./mapGlyphs";
import { indexEdges, moverFeatures, type MotionClock } from "./motion";
import type { EventIncident, WindSnap } from "./events3d";
import { attachVehicles, followPose, VEHICLE_CREDIT, type VehicleOverlay } from "./vehicles3d";
import { translate, type Lang } from "./i18n";

export type MapLayers = {
  roads: boolean;
  access: boolean;
  demand: boolean;
  shelters: boolean;
  hazards: boolean;
  water: boolean;
  hospitals: boolean;
  osmPois?: boolean;
  cityHazards?: boolean;
  quakes?: boolean;
  sensors?: boolean;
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
  context?: FeatureCollection | null;
  onSelectHospital?: (hospitalId: string) => void;
  posts?: FeatureCollection | null;
  units?: FeatureCollection | null;
  marks?: FeatureCollection | null;
  signals?: FeatureCollection | null;
  className?: string;
  motion?: MotionClock | null;
  plainLabel?: string;
  theme?: "night" | "day";
  view3d?: boolean;
  quality?: MapQuality;
  onSelectUnit?: (unitId: string) => void;
  onSelectSignal?: (signalId: string) => void;
  onMapMark?: (lng: number, lat: number, edgeId: string | null) => void;
  incidents?: EventIncident[];
  wind?: WindSnap;
  lang?: Lang;
};

const empty: FeatureCollection = { type: "FeatureCollection", features: [] };
const clicksWired = new WeakSet<Map>();
const BASEMAP = "https://tiles.openfreemap.org/styles/positron";

function canvasStyle(): maplibregl.StyleSpecification {
  return {
    version: 8,
    sources: {},
    layers: [{ id: "background", type: "background", paint: { "background-color": "#f7f8fa" } }],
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
  context,
  onSelectHospital,
  posts,
  className,
  motion,
  plainLabel,
  theme = "day",
  quality = "high",
  units,
  marks,
  signals,
  view3d = false,
  onSelectUnit,
  onSelectSignal,
  onMapMark,
  incidents = [],
  wind = { speed: 0, fromDeg: 0 },
  lang = "en",
}: Props) {
  const host = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<Map | null>(null);
  const fitted = useRef("");
  const flown = useRef<string | null>(null);
  const onSelectRef = useRef(onSelect);
  const onWaterRef = useRef(onSelectWater);
  const onHospitalRef = useRef(onSelectHospital);
  const onUnitRef = useRef(onSelectUnit);
  const onSignalRef = useRef(onSelectSignal);
  const onMarkRef = useRef(onMapMark);
  const [plain, setPlain] = useState(false);
  const [fps, setFps] = useState<number | null>(null);
  const [followId, setFollowId] = useState<string | null>(null);
  const edgeIndex = useRef(indexEdges([]));
  const motionRef = useRef(motion);
  const unitsRef = useRef(units);
  const closedRef = useRef(closed);
  const incidentsRef = useRef(incidents);
  const signalsRef = useRef(signals);
  const postsRef = useRef(posts);
  const windRef = useRef(wind);
  const overlayRef = useRef<VehicleOverlay | null>(null);
  const followRef = useRef<string | null>(null);
  const paintRef = useRef<(() => void) | null>(null);
  const basemapHold = useRef(false);
  const themeRef = useRef(theme);
  const view3dRef = useRef(view3d);
  const qualityRef = useRef(quality);
  const langRef = useRef(lang);
  themeRef.current = theme;
  view3dRef.current = view3d;
  qualityRef.current = quality;
  langRef.current = lang;
  onSelectRef.current = onSelect;
  onWaterRef.current = onSelectWater;
  onHospitalRef.current = onSelectHospital;
  onUnitRef.current = onSelectUnit;
  onSignalRef.current = onSelectSignal;
  onMarkRef.current = onMapMark;
  motionRef.current = motion;
  unitsRef.current = units;
  closedRef.current = closed;
  incidentsRef.current = incidents;
  signalsRef.current = signals;
  postsRef.current = posts;
  windRef.current = wind;
  followRef.current = followId;

  useEffect(() => {
    if (!host.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: host.current,
      style: BASEMAP,
      center: [21.43, 41.997],
      zoom: 12,
      pitch: 0,
      maxPitch: 75,
      fadeDuration: 0,
      antialias: false,
      pixelRatio: Math.min(window.devicePixelRatio || 1, 1.25),
      refreshExpiredTiles: false,
      maxTileCacheZoomLevels: 8,
      attributionControl: {
        customAttribution: translate(langRef.current, "mapAttribution", { vehicles: VEHICLE_CREDIT }),
      },
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), "top-right");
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
          dressCity(map, themeRef.current === "day");
          applyBasemapNames(map, langRef.current);
          applyCity3d(map, {
            enabled: view3dRef.current,
            day: themeRef.current === "day",
            quality: qualityRef.current,
          });
        } catch {
          /* keep the loaded city style if one paint update is rejected */
        }
        dressed = true;
      }
      if (mounting || !map.getStyle() || map.getLayer("hospitals")) return;
      mounting = true;
      void mountOverlay(map, {
        day: () => themeRef.current === "day",
        onReady: () => paintRef.current?.(),
        onSelect: (id) => onSelectRef.current(id),
        onWater: (id) => onWaterRef.current?.(id),
        onHospital: (id) => onHospitalRef.current?.(id),
        onUnit: (id) => {
          onUnitRef.current?.(id);
          if (view3dRef.current) setFollowId(id);
        },
        onSignal: (id) => onSignalRef.current?.(id),
        onMark: (lng, lat, edgeId) => onMarkRef.current?.(lng, lat, edgeId),
      }).finally(() => {
        mounting = false;
      });
    };
    map.on("load", () => {
      overlayRef.current?.remove();
      try {
        overlayRef.current = attachVehicles(map, (id) => {
          if (!id) return;
          setFollowId(id);
          overlayRef.current?.setFollow(id);
          onUnitRef.current?.(id);
        });
      } catch {
        overlayRef.current = null;
      }
      restoreOverlay();
    });
    map.on("dragstart", () => setFollowId(null));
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
      overlayRef.current?.remove();
      overlayRef.current = null;
      map.remove();
      mapRef.current = null;
      fitted.current = "";
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    map.easeTo({ pitch: view3d ? 58 : 0, bearing: view3d ? map.getBearing() : 0, duration: 500 });
    try {
      applyCity3d(map, { enabled: view3d, day: theme === "day", quality });
    } catch {
      /* canvas fallback has no terrain */
    }
  }, [view3d, theme, quality]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map?.getStyle()) return;
    const day = theme === "day";
    try {
      dressCity(map, day);
      applyBasemapNames(map, lang);
    } catch {
      /* ignore a rejected paint id while the style is swapping */
    }
    applyOverlayPaints(map, day);
    try {
      applyCity3d(map, { enabled: view3d, day, quality });
    } catch {
      /* keep 2D paints if 3D extras are missing */
    }
  }, [theme, view3d, quality]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map?.getStyle()) return;
    try {
      applyBasemapNames(map, lang);
    } catch {
      /* style may still be swapping */
    }
  }, [lang]);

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
      show("context-osm", Boolean(layers.osmPois));
      show("context-osm-label", Boolean(layers.osmPois));
      show("context-hazards", Boolean(layers.cityHazards));
      show("context-quakes", Boolean(layers.quakes));
      show("context-sensors", Boolean(layers.sensors));
      show("posts", layers.hazards);
      show("posts-dot", layers.hazards && !(view3d && quality !== "low"));
      show("units", layers.roads && !(view3d && quality !== "low"));
      show("marks", layers.hazards && !(view3d && quality !== "low"));
      show("signals", layers.roads && !(view3d && quality !== "low"));
      const postSource = map.getSource("posts") as GeoJSONSource | undefined;
      postSource?.setData((posts ?? empty) as unknown as GeoJSON.FeatureCollection);
      (map.getSource("units") as GeoJSONSource | undefined)?.setData((units ?? empty) as unknown as GeoJSON.FeatureCollection);
      (map.getSource("marks") as GeoJSONSource | undefined)?.setData((marks ?? empty) as unknown as GeoJSON.FeatureCollection);
      (map.getSource("signals") as GeoJSONSource | undefined)?.setData((signals ?? empty) as unknown as GeoJSON.FeatureCollection);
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
      (map.getSource("context") as GeoJSONSource | undefined)?.setData((context ?? empty) as unknown as GeoJSON.FeatureCollection);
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
  }, [data, closed, selected, networkId, layers, water, selectedWater, hospitals, context, posts, units, marks, signals, view3d, quality]);

  useEffect(() => {
    let frame = 0;
    let started = performance.now();
    let anchor = Number.NaN;
    let fpsFrames = 0;
    let fpsLast = performance.now();
    let motion3d = false;
    let filter3d: boolean | null = null;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const loop = (now: number) => {
      fpsFrames += 1;
      if (now - fpsLast >= 500) {
        setFps(Math.round((fpsFrames * 1000) / (now - fpsLast)));
        fpsFrames = 0;
        fpsLast = now;
      }
      const map = mapRef.current;
      const source = map?.getSource("motion") as GeoJSONSource | undefined;
      const clock = motionRef.current;
      const threeD = view3dRef.current && qualityRef.current !== "low";
      if (map?.getLayer("motion") && filter3d !== threeD) {
        filter3d = threeD;
        map.setFilter("motion", threeD ? ["==", ["get", "kind"], "helicopter"] : true);
      }
      if (source && clock) {
        if (clock.timeS !== anchor) {
          anchor = clock.timeS;
          started = now;
        }
        const span = Math.max(0, clock.nextTimeS - clock.timeS);
        const extra = clock.playing && !reduce ? Math.min(span, ((now - started) / Math.max(clock.speedMs, 40)) * span) : 0;
        const timeS = clock.timeS + extra;
        if (threeD) {
          if (!motion3d) {
            source.setData({ type: "FeatureCollection", features: [] });
            motion3d = true;
          }
        } else {
          motion3d = false;
          source.setData(moverFeatures(timeS, clock.movers, edgeIndex.current));
        }
        const overlay = overlayRef.current;
        if (overlay && map) {
          const poses = overlay.update({
            clock,
            units: unitsRef.current ?? null,
            edges: edgeIndex.current,
            closed: closedRef.current,
            incidents: incidentsRef.current,
            signals: signalsRef.current ?? null,
            posts: postsRef.current ?? null,
            wind: windRef.current,
            timeS,
            enabled: view3dRef.current,
            quality: qualityRef.current,
            zoom: map.getZoom(),
            reduce,
          });
          if (followRef.current) followPose(map, poses.find((pose) => pose.id === followRef.current));
        }
      } else if (source) {
        source.setData({ type: "FeatureCollection", features: [] });
      }
      frame = requestAnimationFrame(loop);
    };
    frame = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(frame);
  }, []);

  return (
    <div className={className ? `map ${className}` : "map"}>
      <div
        ref={host}
        className="map-engine"
        role="application"
        aria-label={translate(lang, "ariaMap")}
      />
      <div className="map-hud">
        <span aria-hidden="true">{translate(lang, "hudFps", { n: fps ?? "—" })}</span>
        {view3d ? <span aria-hidden="true">{translate(lang, "hud3d", { quality })}</span> : <span aria-hidden="true">{translate(lang, "hud2d")}</span>}
        {followId ? (
          <button type="button" className="map-hud-follow" onClick={() => setFollowId(null)}>
            {translate(lang, "following", { id: followId })}
          </button>
        ) : null}
      </div>
      {plain && plainLabel ? <p className="muted map-note">{plainLabel}</p> : null}
    </div>
  );
}

function osmNameField(lang: Lang): maplibregl.ExpressionSpecification {
  if (lang === "mk") {
    return [
      "coalesce",
      ["get", "name:mk"],
      ["get", "name_mk"],
      ["get", "name:nonlatin"],
      ["get", "name"],
      ["get", "name:en"],
      ["get", "name_en"],
      ["get", "name:latin"],
    ];
  }
  return [
    "coalesce",
    ["get", "name:en"],
    ["get", "name_en"],
    ["get", "name:latin"],
    ["get", "name"],
    ["get", "name:mk"],
    ["get", "name_mk"],
  ];
}

function applyBasemapNames(map: Map, lang: Lang) {
  const expr = osmNameField(lang);
  for (const layer of map.getStyle()?.layers ?? []) {
    if (layer.type !== "symbol") continue;
    const id = layer.id;
    if (id.includes("shield") || id.includes("ref") || id.includes("housenumber")) continue;
    if (id.startsWith("city-places")) {
      try {
        map.setLayoutProperty(id, "text-field", ["step", ["zoom"], "", 15, expr]);
      } catch {
        /* layer may omit text */
      }
      continue;
    }
    const source = "source" in layer ? layer.source : "";
    if (source === "openmaptiles" && (id.includes("name") || id.startsWith("place_") || id.includes("poi"))) {
      try {
        map.setLayoutProperty(id, "text-field", expr);
      } catch {
        /* skip layers without a text field */
      }
    }
  }
  if (map.getLayer("posts")) {
    try {
      map.setLayoutProperty("posts", "text-field", translate(lang, "police"));
    } catch {
      /* overlay not mounted yet */
    }
  }
  const inner = map.getContainer().querySelector(".maplibregl-ctrl-attrib-inner");
  if (inner) inner.textContent = translate(lang, "mapAttribution", { vehicles: VEHICLE_CREDIT });
}

function dressCity(map: Map, day: boolean) {
  const paint = (id: string, name: string, value: unknown) => {
    if (map.getLayer(id)) map.setPaintProperty(id, name, value as never);
  };
  if (day) {
    paint("background", "background-color", "#f7f8fa");
    paint("water", "fill-color", "#d4e2ee");
    paint("waterway", "line-color", "#b7c9d8");
    paint("landuse_park", "fill-color", "#e4eedd");
    paint("landcover_wood", "fill-color", "#dce8d4");
    paint("landuse_residential", "fill-color", "#f4f5f7");
    paint("landuse_residential", "fill-opacity", 0.35);
    paint("building", "fill-color", "#dce1e6");
    paint("building", "fill-outline-color", "#c5ccd3");
    paint("highway_path", "line-color", "#cfd4da");
    paint("highway_minor", "line-color", "#b8bec6");
    paint("highway_minor", "line-opacity", 0.85);
    paint("highway_major_casing", "line-color", "#ffffff");
    paint("highway_major_subtle", "line-opacity", 0);
    paint("highway_motorway_subtle", "line-opacity", 0);
    paint("highway_major_inner", "line-color", [
      "match",
      ["get", "class"],
      "trunk",
      "#8b95a3",
      "primary",
      "#7a8492",
      "secondary",
      "#8d96a2",
      "#9aa3ae",
    ]);
    paint("highway_motorway_casing", "line-color", "#d9dde3");
    paint("highway_motorway_inner", "line-color", "#8b95a3");
    paint("highway_name_other", "text-color", "#2a3340");
    paint("highway_name_other", "text-halo-color", "#ffffff");
    paint("highway_name_motorway", "text-color", "#3a4350");
    paint("highway_name_motorway", "text-halo-color", "#ffffff");
    paint("water_name", "text-color", "#4a6578");
    paint("water_name", "text-halo-color", "#ffffff");
    for (const id of ["place_city", "place_city_large", "place_town", "place_suburb", "place_village"]) {
      paint(id, "text-color", "#1b2430");
      paint(id, "text-halo-color", "#ffffff");
      paint(id, "text-halo-width", 1.4);
    }
  } else {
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
    paint("highway_motorway_casing", "line-color", "#6e5520");
    paint("highway_motorway_inner", "line-color", "#f0c14a");
    paint("highway_name_other", "text-color", "#e8eef6");
    paint("highway_name_other", "text-halo-color", "#000000");
    paint("highway_name_motorway", "text-color", "#ffe7a3");
    paint("highway_name_motorway", "text-halo-color", "#000000");
    paint("water_name", "text-color", "#8eb4cc");
    paint("water_name", "text-halo-color", "#000000");
    for (const id of ["place_city", "place_city_large", "place_town", "place_suburb", "place_village"]) {
      paint(id, "text-color", id.startsWith("place_city") ? "#ffffff" : "#d5e0ec");
      paint(id, "text-halo-color", "#000000");
      paint(id, "text-halo-width", 1.3);
    }
  }
  paint("highway_minor", "line-width", ["interpolate", ["exponential", 1.4], ["zoom"], 11, 0.4, 13, 1.6, 16, 6, 18, 14]);
  paint("highway_major_inner", "line-width", ["interpolate", ["exponential", 1.3], ["zoom"], 10, 1.1, 13, 3, 16, 8, 18, 16]);
  paint("highway_name_other", "text-halo-width", 1.4);
  paint("highway_name_motorway", "text-halo-width", 1.4);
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
          "text-field": ["step", ["zoom"], "", 15, osmNameField("en")],
          "text-font": ["Noto Sans Regular"],
          "text-size": 11,
          "text-offset": [0, 1.05],
          "text-anchor": "top",
          "text-optional": true,
        },
        paint: {
          "text-color": day ? "#1a1e24" : "#e7eef8",
          "text-halo-color": day ? "#ffffff" : "#000000",
          "text-halo-width": 1.1,
        },
      },
      map.getLayer("roads") ? "roads" : undefined,
    );
  };
  places("city-places", ["police", "fire_station", "railway", "town_hall", "library"], 12);
  places("city-places-local", ["school", "college", "fuel", "pharmacy", "place_of_worship"], 14);
  places("city-places-parking", ["parking"], 16);
  for (const id of ["city-places", "city-places-local", "city-places-parking"]) {
    paint(id, "text-color", day ? "#1a1e24" : "#e7eef8");
    paint(id, "text-halo-color", day ? "#ffffff" : "#000000");
  }
}

function applyOverlayPaints(map: Map, day: boolean) {
  const paint = (id: string, name: string, value: unknown) => {
    if (map.getLayer(id)) map.setPaintProperty(id, name, value as never);
  };
  paint("roads", "line-color", [
    "case",
    ["==", ["get", "bridge"], true],
    day ? "#a67c12" : "#f0c14a",
    ["==", ["get", "selected"], 1],
    day ? "#0d47a1" : "#ffffff",
    day ? "#243447" : "#7ec8ff",
  ]);
  paint("roads", "line-opacity", day ? 0.58 : 0.92);
  paint("roads-closed", "line-color", day ? "#c62828" : "#ff5d5d");
  paint("roads-access", "line-color", day ? "#1565c0" : "#79b8ff");
  paint("roads-access", "line-width", day ? 1.1 : 1.6);
  paint("roads-access", "line-opacity", day ? 0.28 : 0.45);
  paint("posts", "text-color", day ? "#123a6b" : "#d6e8ff");
  paint("posts", "text-halo-color", day ? "#ffffff" : "#0b111a");
  paint("units", "text-color", day ? "#1a1e24" : "#e8eef6");
  paint("units", "text-halo-color", day ? "#ffffff" : "#000000");
  paint("marks", "circle-stroke-color", day ? "#ffffff" : "#0b111a");
  paint("signals", "circle-stroke-color", day ? "#1a1e24" : "#ffffff");
}

async function mountOverlay(
  map: Map,
  hooks: {
    day: () => boolean;
    onReady: () => void;
    onSelect: (id: string) => void;
    onWater?: (id: string) => void;
    onHospital?: (id: string) => void;
    onUnit?: (id: string) => void;
    onSignal?: (id: string) => void;
    onMark?: (lng: number, lat: number, edgeId: string | null) => void;
  },
) {
  if (!map.getStyle() || map.getLayer("hospitals")) return;
  const day = hooks.day();
  const blank = empty as unknown as GeoJSON.FeatureCollection;
  const ensureSources = () => {
    if (!map.getSource("net")) map.addSource("net", { type: "geojson", data: blank });
    if (!map.getSource("water")) map.addSource("water", { type: "geojson", data: blank });
    if (!map.getSource("hospitals")) map.addSource("hospitals", { type: "geojson", data: blank });
    if (!map.getSource("motion")) map.addSource("motion", { type: "geojson", data: blank });
    if (!map.getSource("posts")) map.addSource("posts", { type: "geojson", data: blank });
    if (!map.getSource("units")) map.addSource("units", { type: "geojson", data: blank });
    if (!map.getSource("marks")) map.addSource("marks", { type: "geojson", data: blank });
    if (!map.getSource("signals")) map.addSource("signals", { type: "geojson", data: blank });
    if (!map.getSource("context")) map.addSource("context", { type: "geojson", data: blank });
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
      "line-color": [
        "case",
        ["==", ["get", "bridge"], true],
        day ? "#a67c12" : "#f0c14a",
        ["==", ["get", "selected"], 1],
        day ? "#0d47a1" : "#ffffff",
        day ? "#243447" : "#7ec8ff",
      ],
      "line-width": [
        "interpolate",
        ["linear"],
        ["zoom"],
        11,
        ["case", ["==", ["get", "bridge"], true], 2.2, day ? 0.7 : 1.1],
        14,
        ["case", ["==", ["get", "selected"], 1], 6, ["==", ["get", "bridge"], true], 4.4, day ? 1.6 : 2.4],
      ],
      "line-opacity": day ? 0.58 : 0.92,
    },
  });
  addLayer({
    id: "roads-closed",
    type: "line",
    source: "net",
    filter: ["all", ["==", ["get", "kind"], "road"], ["==", ["get", "closed"], 1]],
    paint: {
      "line-color": day ? "#c62828" : "#ff5d5d",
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
    paint: { "line-color": day ? "#1565c0" : "#79b8ff", "line-width": day ? 1.1 : 1.6, "line-opacity": day ? 0.28 : 0.45 },
  });
  addLayer({
    id: "demand",
    type: "symbol",
    source: "net",
    filter: ["==", ["get", "kind"], "demand"],
    layout: {
      "icon-image": "mark-demand",
      "icon-size": ["interpolate", ["linear"], ["zoom"], 10, day ? 0.55 : 0.72, 14, day ? 0.82 : 1.05],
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
      "icon-size": ["interpolate", ["linear"], ["zoom"], 10, day ? 0.55 : 0.72, 14, day ? 0.82 : 1.05],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
      "text-field": ["step", ["zoom"], "", 13, ["coalesce", ["get", "name"], ["get", "label"], ""]],
      "text-size": 11,
      "text-offset": [0, 1.35],
      "text-anchor": "top",
      "text-optional": true,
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
      "icon-size": ["interpolate", ["linear"], ["zoom"], 10, day ? 0.58 : 0.78, 14, day ? 0.86 : 1.08],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
      "text-field": ["step", ["zoom"], "", 13, ["coalesce", ["get", "name"], ""]],
      "text-size": 11,
      "text-offset": [0, 1.4],
      "text-anchor": "top",
      "text-optional": true,
    },
  });
  addLayer({
    id: "context-osm",
    type: "circle",
    source: "context",
    filter: ["in", ["get", "kind"], ["literal", ["fire_station", "police", "school", "hydrant"]]],
    paint: {
      "circle-radius": ["match", ["get", "kind"], "hydrant", 3, 6],
      "circle-color": ["match", ["get", "kind"], "fire_station", "#d35400", "police", "#1f4e79", "school", "#2e7d32", "#7b1fa2"],
      "circle-stroke-width": 1,
      "circle-stroke-color": day ? "#ffffff" : "#0b111a",
    },
  });
  addLayer({
    id: "context-osm-label",
    type: "symbol",
    source: "context",
    minzoom: 13,
    filter: ["in", ["get", "kind"], ["literal", ["fire_station", "police", "school"]]],
    layout: {
      "text-field": ["coalesce", ["get", "name"], ["get", "name_mk"], ["get", "kind"]],
      "text-size": 11,
      "text-offset": [0, 1.15],
      "text-anchor": "top",
      "text-optional": true,
      "text-font": ["Noto Sans Regular"],
    },
    paint: {
      "text-color": day ? "#1a1e24" : "#e7eef8",
      "text-halo-color": day ? "#ffffff" : "#0b111a",
      "text-halo-width": 1.1,
    },
  });
  addLayer({
    id: "context-hazards",
    type: "circle",
    source: "context",
    filter: ["in", ["get", "kind"], ["literal", ["landslide", "torrent", "well"]]],
    paint: {
      "circle-radius": 5,
      "circle-color": ["match", ["get", "kind"], "landslide", "#8d6e63", "torrent", "#0277bd", "#4db6ac"],
      "circle-stroke-width": 1,
      "circle-stroke-color": day ? "#ffffff" : "#0b111a",
    },
  });
  addLayer({
    id: "context-quakes",
    type: "circle",
    source: "context",
    filter: ["==", ["get", "kind"], "earthquake"],
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["coalesce", ["get", "mag"], 4], 4, 5, 6, 11],
      "circle-color": "#b71c1c",
      "circle-opacity": 0.55,
      "circle-stroke-width": 1,
      "circle-stroke-color": "#ffcdd2",
    },
  });
  addLayer({
    id: "context-sensors",
    type: "circle",
    source: "context",
    filter: ["==", ["get", "kind"], "pulse-eco"],
    paint: {
      "circle-radius": 4,
      "circle-color": "#6a1b9a",
      "circle-stroke-width": 1,
      "circle-stroke-color": day ? "#ffffff" : "#0b111a",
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
      "text-field": translate("en", "police"),
      "text-size": 11,
      "text-offset": [0, 1.35],
      "text-anchor": "top",
      "text-allow-overlap": true,
    },
    paint: {
      "text-color": day ? "#123a6b" : "#d6e8ff",
      "text-halo-color": day ? "#ffffff" : "#0b111a",
      "text-halo-width": 1.2,
    },
  });
  addLayer({
    id: "units",
    type: "symbol",
    source: "units",
    layout: {
      "icon-image": ["match", ["get", "kind"], "fire", "mark-fire", "ambulance", "mover-ambulance", "mark-cordon"],
      "icon-size": ["interpolate", ["linear"], ["zoom"], 10, 0.9, 14, 1.2],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
      "text-field": ["get", "label"],
      "text-size": 11,
      "text-offset": [0, 1.25],
      "text-anchor": "top",
      "text-allow-overlap": true,
    },
    paint: {
      "text-color": day ? "#1a1e24" : "#e8eef6",
      "text-halo-color": day ? "#ffffff" : "#000000",
      "text-halo-width": 1.2,
    },
  });
  addLayer({
    id: "marks",
    type: "circle",
    source: "marks",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 6, 14, 10],
      "circle-color": ["match", ["get", "severity"], "high", "#c62828", "medium", "#ef6c00", "#f9a825"],
      "circle-stroke-width": 2,
      "circle-stroke-color": day ? "#ffffff" : "#0b111a",
    },
  });
  addLayer({
    id: "signals",
    type: "circle",
    source: "signals",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, 4, 15, 7],
      "circle-color": ["match", ["get", "mode"], "failed", "#c62828", "priority", "#2e7d32", "#f9a825"],
      "circle-stroke-width": 1.5,
      "circle-stroke-color": day ? "#1a1e24" : "#ffffff",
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
    const unitId = hit(event, ["units"])[0]?.properties?.id;
    if (unitId) {
      hooks.onUnit?.(String(unitId));
      return;
    }
    const signalId = hit(event, ["signals"])[0]?.properties?.id;
    if (signalId) {
      hooks.onSignal?.(String(signalId));
      return;
    }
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
    if (road) {
      hooks.onSelect(String(road));
      hooks.onMark?.(event.lngLat.lng, event.lngLat.lat, String(road));
      return;
    }
    hooks.onMark?.(event.lngLat.lng, event.lngLat.lat, null);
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
