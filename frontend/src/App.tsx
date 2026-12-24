import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  Activity,
  Ambulance,
  Bell,
  BookOpen,
  Clock3,
  CarFront,
  Droplet,
  Helicopter,
  Hospital,
  Languages,
  Layers3,
  ChartColumn,
  ChevronDown,
  FlaskConical,
  House,
  LayoutDashboard,
  LoaderCircle,
  MapPin,
  Play,
  Sparkles,
  Square,
  UserRound,
  X,
  Moon,
  PersonStanding,
  Route,
  Settings as SettingsIcon,
  SlidersHorizontal,
  Sun,
  Tent,
  Users,
  type LucideIcon,
} from "lucide-react";
import { api, ApiError, type FeatureCollection, type Frame, type Plan, type RunPayload, type ScenarioSummary } from "./api";
import { apiErrorKey, formatClock, formatDateTime, formatNumber, plural, scenarioLabel, translate, type Key, type Lang, type Params } from "./i18n";
import { HospitalStatus, MedicalTransfers, ResourceAlerts } from "./Medical";
import { MapView, type MapLayers } from "./MapView";
import type { MapQuality } from "./city3d";
import { PEOPLE_PER_FIGURE } from "./motion";
import { buildMotion } from "./motion";
import { catalogIsUsable, patchCatalog, readCatalog, type CatalogRecord } from "./catalogCache";
import { cordonPlan } from "./cordon";
import { OPEN_FILTERS, WaterPanel, keepSource, waterGeojson, type WaterFilters, type WaterSource } from "./Water";
import { SourcesPanel } from "./Sources";


type Screen =
  | "overview"
  | "twin"
  | "builder"
  | "live"
  | "planner"
  | "shelters"
  | "access"
  | "hospitals"
  | "transfers"
  | "alerts"
  | "settings"
  | "sources";

type Group = { id: string; label: string; count: number; assistance: boolean; origin_node: string; zone: string };
type Shelter = {
  id: string;
  name: string;
  total_capacity: number;
  accessible_capacity: number;
  occupancy: number;
  note: string;
  node: string;
};
type Incident = {
  id: string;
  type: string;
  edge_ids?: string[];
  shelter_id?: string | null;
  effective_at_s: number;
  report_at_s: number;
  confidence: number;
  capacity_factor?: number;
  note?: string;
  lon?: number;
  lat?: number;
  radius_m?: number | null;
  polygon?: [number, number][];
};
type Scenario = {
  id: string;
  name: string;
  version: number;
  description: string;
  assumptions: string[];
  content_hash: string;
  network_id: string;
  family: string;
  seed: number;
  horizon_s: number;
  tick_s: number;
  weights: { alpha_exposure_min: number; beta_uncertainty_min: number; gamma_congestion_min: number; candidate_k: number };
  resources?: { accessible_seats: number; notes: string };
  groups: Group[];
  shelters: Shelter[];
  incidents: Incident[];
  rescue_units?: Array<{ id: string; kind: string; label_en: string; label_mk: string; base_node: string }>;
};

const MARK_TYPES = ["blocked_road", "damaged_bridge", "collapsed_building", "fire_area", "flood_area"] as const;

const DEFAULT_LAYERS: MapLayers = {
  roads: true,
  access: true,
  demand: true,
  shelters: true,
  hazards: true,
  water: true,
  hospitals: true,
  osmPois: true,
  cityHazards: false,
  quakes: false,
  sensors: false,
};

function savedTheme(): "night" | "day" {
  try {
    const saved = JSON.parse(localStorage.getItem("rescue-grid-settings") || "{}") as { theme?: string };
    if (saved.theme === "day" || saved.theme === "night") return saved.theme;
  } catch {
    /* keep the light map when storage cannot be read */
  }
  return "day";
}

const DASH_NAV: Array<{ id: Screen; label: Key; icon: LucideIcon }> = [
  { id: "overview", label: "navOverview", icon: House },
  { id: "planner", label: "navEvacuation", icon: Users },
  { id: "live", label: "navRescue", icon: Ambulance },
  { id: "hospitals", label: "navMedical", icon: Hospital },
  { id: "shelters", label: "navShelters", icon: Tent },
  { id: "alerts", label: "navResources", icon: Layers3 },
  { id: "builder", label: "navLab", icon: FlaskConical },
  { id: "sources", label: "navSources", icon: BookOpen },
  { id: "settings", label: "navReports", icon: ChartColumn },
];

function selectedMembers(geo: FeatureCollection | null, selected: string | null): string[] {
  if (!selected) return [];
  const feature = geo?.features.find((item) => item.properties.id === selected || String(item.properties.members ?? "").split(",").includes(selected));
  const members = feature?.properties.members;
  if (typeof members === "string" && members.length) return members.split(",");
  return [selected];
}

function roadChoices(geo: FeatureCollection | null) {
  const roads = (geo?.features ?? []).filter((feature) => feature.properties.kind === "road");
  const bridges = roads.filter((feature) => feature.properties.bridge === true);
  return bridges.length && roads.length > 80 ? bridges : roads;
}

function hospitalGeo(catalog: Array<{ id: string; name: string; lon?: number | null; lat?: number | null; ownership?: string }>): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: catalog
      .filter((row) => typeof row.lon === "number" && typeof row.lat === "number")
      .map((row) => ({
        type: "Feature" as const,
        geometry: { type: "Point", coordinates: [row.lon as number, row.lat as number] },
        properties: { id: row.id, name: row.name, kind: "hospital", ownership: row.ownership ?? "unspecified" },
      })),
  };
}

function nodePoint(geo: FeatureCollection | null, nodeId: string): [number, number] | null {
  const feature = geo?.features.find((item) => item.properties.id === nodeId && item.geometry.type === "Point");
  if (feature && Array.isArray(feature.geometry.coordinates)) {
    const pair = feature.geometry.coordinates as number[];
    if (pair.length >= 2) return [pair[0], pair[1]];
  }
  return null;
}

function unitsGeojson(frame: Frame | undefined, scenario: Scenario | null, geo: FeatureCollection | null, lang: Lang): FeatureCollection {
  if (frame?.rescue_units?.length) {
    return {
      type: "FeatureCollection",
      features: frame.rescue_units.map((unit) => ({
        type: "Feature" as const,
        geometry: { type: "Point", coordinates: [unit.lon, unit.lat] },
        properties: { id: unit.id, kind: unit.kind, label: lang === "mk" ? unit.label_mk : unit.label_en, phase: unit.phase },
      })),
    };
  }
  const specs = scenario?.rescue_units ?? [];
  return {
    type: "FeatureCollection",
    features: specs.flatMap((unit) => {
      const xy = nodePoint(geo, unit.base_node);
      if (!xy) return [];
      return [{
        type: "Feature" as const,
        geometry: { type: "Point", coordinates: xy },
        properties: { id: unit.id, kind: unit.kind, label: lang === "mk" ? unit.label_mk : unit.label_en, phase: "idle" },
      }];
    }),
  };
}

function marksGeojson(scenario: Scenario | null, geo: FeatureCollection | null): FeatureCollection {
  const kinds = new Set<string>(MARK_TYPES);
  return {
    type: "FeatureCollection",
    features: (scenario?.incidents ?? []).flatMap((incident) => {
      if (!kinds.has(incident.type) && !incident.lon) return [];
      if (incident.lon != null && incident.lat != null) {
        return [{
          type: "Feature" as const,
          geometry: { type: "Point", coordinates: [incident.lon, incident.lat] },
          properties: { id: incident.id, kind: "mark", severity: incident.confidence >= 0.85 ? "high" : "medium" },
        }];
      }
      const edgeId = incident.edge_ids?.[0];
      const road = geo?.features.find((item) => item.properties.id === edgeId || String(item.properties.members ?? "").split(",").includes(String(edgeId)));
      if (!road || road.geometry.type !== "LineString") return [];
      const line = road.geometry.coordinates as number[][];
      const mid = line[Math.floor(line.length / 2)];
      return [{
        type: "Feature" as const,
        geometry: { type: "Point", coordinates: mid },
        properties: { id: incident.id, kind: "mark", severity: "medium" },
      }];
    }),
  };
}

function signalsGeojson(frame: Frame | undefined, geo: FeatureCollection | null): FeatureCollection {
  if (frame?.traffic_signals?.length) {
    return {
      type: "FeatureCollection",
      features: frame.traffic_signals.map((signal) => ({
        type: "Feature" as const,
        geometry: { type: "Point", coordinates: [signal.lon, signal.lat] },
        properties: { id: signal.id, kind: "signal", mode: signal.mode },
      })),
    };
  }
  const fromNet = (geo?.features ?? []).filter((item) => item.properties.kind === "signal");
  return { type: "FeatureCollection", features: fromNet };
}

const PLANNERS = ["ahea", "b1", "b2", "b3", "b4"];

function stamp(): string {
  return new Date().toISOString();
}

export function App() {
  const [lang, setLang] = useState<Lang>("en");
  const [theme, setTheme] = useState<"night" | "day">(savedTheme);
  const t = (key: Key, params?: Params) => translate(lang, key, params);
  const showError = (err: unknown) => {
    if (err instanceof ApiError) return t(apiErrorKey(err.code), err.params);
    if (err && typeof err === "object" && "key" in err) {
      const keyed = err as { key: Key; params?: Params };
      return t(keyed.key, keyed.params);
    }
    if (typeof err === "string") return err;
    if (err instanceof Error) return err.message;
    return t("err_generic");
  };
  const [screen, setScreen] = useState<Screen>("overview");
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [scenarioId, setScenarioId] = useState("skopje-s02-s1");
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [geo, setGeo] = useState<FeatureCollection | null>(null);
  const [limitations, setLimitations] = useState<string[]>([]);
  const [critical, setCritical] = useState<Array<Record<string, unknown>>>([]);
  const [planner, setPlanner] = useState("ahea");
  const [run, setRun] = useState<RunPayload | null>(null);
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(450);
  const [units, setUnits] = useState<"seconds" | "minutes">("seconds");
  const [layers, setLayers] = useState<MapLayers>(DEFAULT_LAYERS);
  const [waterSources, setWaterSources] = useState<WaterSource[]>([]);
  const [waterFilters, setWaterFilters] = useState<WaterFilters>(OPEN_FILTERS);
  const [drought, setDrought] = useState(false);
  const [selectedWater, setSelectedWater] = useState<string | null>(null);
  const [waterTips, setWaterTips] = useState<Array<{ source_id: string; name: string; distance_km: number; status: string; capacity_class: string; reason: string }>>([]);
  const [waterMetrics, setWaterMetrics] = useState<{
    radius_km: number;
    available_in_radius: number;
    suitable_in_radius: number;
    mean_distance_km: number | null;
    nearest_suitable_km: number | null;
    dry_or_unusable: number;
  } | null>(null);
  const [loadedAt, setLoadedAt] = useState("");
  const [dbBackend, setDbBackend] = useState<"memory" | "postgres">("memory");
  const [catalog, setCatalog] = useState<
    Array<{ id: string; name: string; status: string; failure_mode: string; beds?: number; city?: string; country?: string; trauma_level?: string; specialties?: Array<{ specialty: string } | string>; lon?: number | null; lat?: number | null; ownership?: string; beds_published?: boolean; capacity_source?: string; note?: string }>
  >([]);
  const [settingsNote, setSettingsNote] = useState("");
  const [hospitalId, setHospitalId] = useState<string | null>(null);
  const [shelterId, setShelterId] = useState<string | null>(null);
  const [showUnits, setShowUnits] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [sourceRows, setSourceRows] = useState<Array<{
    id: string;
    title_en: string;
    title_mk: string;
    source: string;
    url: string;
    license: string;
    retrieved_at: string;
    sha256: string;
    kind: string;
    note_en: string;
    note_mk: string;
    feature_count: number;
    status: string;
  }>>([]);
  const [cityContext, setCityContext] = useState<Awaited<ReturnType<typeof api.context>> | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const runAbort = useRef<AbortController | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [link, setLink] = useState<"local" | "cache" | "replay">("local");
  const offline = link !== "local";
  const [loading, setLoading] = useState(true);
  const [view3d, setView3d] = useState(false);
  const [quality, setQuality] = useState<MapQuality>("high");
  const [selectedUnit, setSelectedUnit] = useState<string | null>(null);
  const [selectedSignal, setSelectedSignal] = useState<string | null>(null);
  const [instructorTool, setInstructorTool] = useState<string | null>(null);
  const [liveRunId, setLiveRunId] = useState<string | null>(null);

  useEffect(() => {
    const raw = localStorage.getItem("rescue-grid-settings");
    if (!raw) return;
    try {
      const saved = JSON.parse(raw) as { lang?: Lang; speed?: number; units?: "seconds" | "minutes"; layers?: MapLayers; theme?: "night" | "day"; quality?: MapQuality; view3d?: boolean };
      if (saved.lang === "en" || saved.lang === "mk") setLang(saved.lang);
      if (saved.theme === "night" || saved.theme === "day") setTheme(saved.theme);
      if (typeof saved.speed === "number") setSpeed(saved.speed);
      if (saved.units === "seconds" || saved.units === "minutes") setUnits(saved.units);
      if (saved.layers) setLayers({ ...DEFAULT_LAYERS, ...saved.layers });
      if (saved.quality === "high" || saved.quality === "medium" || saved.quality === "low") setQuality(saved.quality);
      if (typeof saved.view3d === "boolean") setView3d(saved.view3d);
    } catch {
      /* ignore a damaged local settings record */
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = translate(lang, "pageTitle");
    try {
      const raw = localStorage.getItem("rescue-grid-settings");
      const saved = raw ? (JSON.parse(raw) as Record<string, unknown>) : {};
      localStorage.setItem("rescue-grid-settings", JSON.stringify({ ...saved, lang }));
    } catch {
      /* ignore quota errors */
    }
  }, [lang]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      const raw = localStorage.getItem("rescue-grid-settings");
      const saved = raw ? (JSON.parse(raw) as Record<string, unknown>) : {};
      localStorage.setItem("rescue-grid-settings", JSON.stringify({ ...saved, theme }));
    } catch {
      localStorage.setItem("rescue-grid-settings", JSON.stringify({ theme }));
    }
  }, [theme]);

  useEffect(() => {
    try {
      const raw = localStorage.getItem("rescue-grid-settings");
      const saved = raw ? (JSON.parse(raw) as Record<string, unknown>) : {};
      localStorage.setItem("rescue-grid-settings", JSON.stringify({ ...saved, quality, view3d }));
    } catch {
      /* ignore quota errors */
    }
  }, [quality, view3d]);

  function applyCached(cached: CatalogRecord) {
    const stored = cached.scenario as Scenario;
    setScenarios(cached.scenarios as ScenarioSummary[]);
    setScenario(stored);
    setGeo(cached.geojson as FeatureCollection);
    setLimitations(cached.limitations ?? []);
    setCatalog(cached.hospitals as typeof catalog);
    setWaterSources((cached.water ?? []) as WaterSource[]);
    setRun((cached.run as RunPayload | null) ?? null);
    setScenarioId(stored.id);
    setLoadedAt(cached.savedAt);
    setPlaying(false);
    setIndex(0);
  }

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const health = await api.health();
        if (!cancelled) setDbBackend(health.database?.backend === "postgres" ? "postgres" : "memory");
        const listed = await api.scenarios();
        if (cancelled) return;
        setScenarios(listed.scenarios);
        const preferred = ["skopje-quake-centar", "skopje-quiet", "skopje-s02-s1", "skopje-s00-s1"].find((id) =>
          listed.scenarios.some((item) => item.id === id),
        );
        if (preferred) setScenarioId(preferred);
        setLink("local");
        void patchCatalog({ scenarios: listed.scenarios });
        const [listedSources, context] = await Promise.all([api.sources().catch(() => null), api.context().catch(() => null)]);
        if (!cancelled && listedSources) setSourceRows(listedSources.sources);
        if (!cancelled && context) setCityContext(context);
      } catch {
        const cached = await readCatalog();
        if (cancelled) return;
        if (catalogIsUsable(cached)) {
          applyCached(cached);
          setLink("cache");
        } else {
          try {
            const replay = await fetch("/fixtures/replay.json").then((response) => response.json());
            if (cancelled) return;
            setLink("replay");
            setScenarios(replay.scenarios);
            setScenario(replay.scenario);
            setLoadedAt(stamp());
            setGeo(replay.geojson);
            setLimitations(replay.network.limitations ?? []);
            setRun(replay.run);
            setScenarioId(replay.scenario.id);
          } catch (replayError) {
            if (!cancelled) setError(replayError instanceof ApiError ? replayError : { key: "catalogUnavailable" });
          }
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (loading) return;
    const timer = window.setInterval(() => {
      api
        .health()
        .then(() => setLink((current) => (current === "local" ? current : "local")))
        .catch(() => setLink((current) => (current === "local" ? "cache" : current)));
    }, 20000);
    return () => window.clearInterval(timer);
  }, [loading]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [listed, pickups] = await Promise.all([api.waterSources(drought), api.waterPickups("wf-vodno", drought)]);
        if (cancelled) return;
        setWaterSources(listed.sources);
        setWaterTips(pickups.recommendations);
        setWaterMetrics(pickups.metrics);
        void patchCatalog({ water: listed.sources });
      } catch {
        /* the road twin still loads when this catalogue is absent */
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [drought]);

  useEffect(() => {
    if (loading || link !== "local" || !scenarioId) return;
    let cancelled = false;
    (async () => {
      try {
        const detail = await api.scenario(scenarioId);
        const raw = detail.scenario as unknown as Scenario;
        if (cancelled) return;
        setScenario(raw);
        setLoadedAt(stamp());
        const medical = await api.medical(raw.id).catch(() => null);
        if (cancelled) return;
        const hospitals = medical?.medical?.hospitals ?? [];
        setCatalog(hospitals);
        const net = await api.network(raw.network_id);
        if (cancelled) return;
        setGeo(net.geojson);
        const notes = (net.network.limitations as string[]) ?? [];
        setLimitations(notes);
        const bottlenecks = await api.critical(raw.network_id);
        if (!cancelled) setCritical(bottlenecks.edges);
        void patchCatalog({
          scenarios,
          scenario: raw,
          geojson: net.geojson,
          limitations: notes,
          hospitals,
        });
      } catch (loadError) {
        if (cancelled) return;
        const cached = await readCatalog();
        if (catalogIsUsable(cached)) {
          applyCached(cached);
          setLink("cache");
          return;
        }
        setError(loadError instanceof ApiError ? loadError : { key: "loadFailed" });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [scenarioId, link, loading]);

  useEffect(() => {
    if (!playing || !run?.frames?.length) return;
    const timer = window.setInterval(() => {
      setIndex((current) => {
        const last = (run.frames?.length ?? 1) - 1;
        if (current >= last) {
          setPlaying(false);
          return current;
        }
        return current + 1;
      });
    }, speed);
    return () => window.clearInterval(timer);
  }, [playing, speed, run]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName)) return;
      if (event.code === "Space") {
        event.preventDefault();
        setPlaying((value) => !value);
      }
      if (event.key >= "1" && event.key <= "9") {
        const next = DASH_NAV[Number(event.key) - 1];
        if (next) setScreen(next.id);
      }
      if (event.key === "0") setScreen("settings");
      if (event.key === "ArrowRight") setIndex((value) => Math.min((run?.frames?.length ?? 1) - 1, value + 1));
      if (event.key === "ArrowLeft") setIndex((value) => Math.max(0, value - 1));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [run]);

  const frame = run?.frames?.[index];
  const closed = frame?.closed_edges ?? [];
  const plan = useMemo(() => {
    const plans = run?.plans ?? [];
    if (!plans.length) return null;
    const time = frame?.time_s ?? 0;
    return [...plans].reverse().find((item) => item.snapshot_time_s <= time) ?? plans[0];
  }, [run, frame]);
  const cordon = useMemo(
    () => cordonPlan(scenario, geo, frame?.time_s ?? 0, t("closedStreet")),
    [scenario, geo, frame, lang],
  );
  const motion = useMemo(
    () => buildMotion(run, index, playing, speed, geo?.features, scenarioId, waterSources),
    [run, index, playing, speed, geo, scenarioId, waterSources],
  );
  const unitGeo = useMemo(() => unitsGeojson(frame, scenario, geo, lang), [frame, scenario, geo, lang]);
  const markGeo = useMemo(() => marksGeojson(scenario, geo), [scenario, geo]);
  const signalGeo = useMemo(() => signalsGeojson(frame, geo), [frame, geo]);
  const liveRun = Boolean(liveRunId) && !offline;
  const contextGeo = useMemo<FeatureCollection>(() => ({
    type: "FeatureCollection",
    features: [
      ...(cityContext?.osm_pois?.features ?? []),
      ...(cityContext?.landslides?.features ?? []),
      ...(cityContext?.torrents?.features ?? []),
      ...(cityContext?.wells?.features ?? []),
      ...(cityContext?.earthquakes?.features ?? []),
      ...(cityContext?.pulse_eco?.sites?.features ?? []),
    ],
  }), [cityContext]);
  const mapShared = {
    lang,
    theme,
    view3d,
    quality,
    context: contextGeo,
    units: unitGeo,
    marks: markGeo,
    signals: signalGeo,
    incidents: scenario?.incidents ?? [],
    wind: {
      speed: Number(cityContext?.weather?.current?.wind_speed_10m ?? 0),
      fromDeg: Number(cityContext?.weather?.current?.wind_direction_10m ?? 0),
    },
    onSelectUnit: setSelectedUnit,
    onSelectSignal: setSelectedSignal,
    onMapMark: async (lng: number, lat: number, edgeId: string | null) => {
      if (!instructorTool) return;
      if (!liveRun) {
        setNotice(t("liveOnly"));
        return;
      }
      const incident: Incident = {
        id: `mark_${Date.now()}`,
        type: instructorTool,
        edge_ids: edgeId ? selectedMembers(geo, edgeId) : [],
        effective_at_s: 0,
        report_at_s: 0,
        confidence: 0.9,
        note: t("simOnly"),
        lon: lng,
        lat,
      };
      await injectLive(incident);
      setInstructorTool(null);
    },
  };

  async function execute(extra: Incident[] = [], seekTime?: number) {
    if (!scenario || offline) return;
    runAbort.current?.abort();
    const controller = new AbortController();
    runAbort.current = controller;
    setBusy(true);
    setError(null);
    setScreen("live");
    try {
      const sync = window.location.hostname !== "127.0.0.1" && window.location.hostname !== "localhost";
      const payload = await api.run(
        { scenario_id: scenario.id, planner, sync, speed_ms: speed, extra_incidents: extra },
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setRun(payload);
      const frames = payload.frames ?? [];
      if (frames.length) {
        if (seekTime != null) {
          const at = frames.findIndex((item) => item.time_s >= seekTime);
          setIndex(at < 0 ? frames.length - 1 : at);
        } else {
          setIndex(sync ? 0 : frames.length - 1);
        }
      } else {
        setIndex(0);
      }
      if (sync || ["completed", "failed", "cancelled"].includes(payload.status)) {
        setLiveRunId(null);
        setPlaying(sync && payload.status === "completed");
        if (payload.status === "completed") void patchCatalog({ run: payload });
        return;
      }
      setLiveRunId(payload.id);
      setPlaying(false);
      while (!controller.signal.aborted) {
        const detail = await api.runDetail(payload.id);
        if (controller.signal.aborted) return;
        setRun(detail);
        const next = detail.frames ?? [];
        if (next.length) {
          if (seekTime != null) {
            const at = next.findIndex((item) => item.time_s >= seekTime);
            setIndex(at < 0 ? next.length - 1 : at);
          } else {
            setIndex(next.length - 1);
          }
        }
        if (["completed", "failed", "cancelled"].includes(detail.status)) {
          void patchCatalog({ run: detail });
          break;
        }
        await new Promise((resolve) => window.setTimeout(resolve, Math.max(120, Math.min(speed, 600))));
      }
    } catch (runError) {
      if (controller.signal.aborted) return;
      setError(runError instanceof ApiError ? runError : { key: "runFailed" });
    } finally {
      if (runAbort.current === controller) setBusy(false);
    }
  }

  function stopSimulation() {
    runAbort.current?.abort();
    runAbort.current = null;
    if (liveRunId && !offline) void api.control(liveRunId, { action: "cancel" }).catch(() => undefined);
    setLiveRunId(null);
    setPlaying(false);
    setIndex(0);
    setRun(null);
    setBusy(false);
    setError(null);
  }

  function injected(type: string, extra: Partial<Incident>): Incident {
    const at = frame?.time_s ?? 180;
    return {
      id: `ui_${Date.now()}`,
      type,
      edge_ids: selectedMembers(geo, selected),
      effective_at_s: at,
      report_at_s: at + (scenario?.tick_s ?? 60),
      confidence: 0.9,
      note: "Injected in the exercise. Simulated only.",
      ...extra,
    };
  }

  async function injectLive(incident: Incident) {
    if (offline) return;
    if (liveRunId && (run?.status === "running" || run?.status === "paused" || busy)) {
      await api.injectIncident(liveRunId, incident);
      return;
    }
    await execute([incident], incident.effective_at_s);
  }

  async function injectClosure() {
    if (!selected) return;
    const incident = injected("road_closure", {});
    await injectLive(incident);
  }

  async function injectCapacity() {
    if (!selected) return;
    const incident = injected("capacity_reduction", { confidence: 0.85, capacity_factor: 0.4 });
    await injectLive(incident);
  }

  async function injectOpenReport() {
    if (!selected) return;
    const at = frame?.time_s ?? 180;
    await injectLive({
      id: `ui_open_${Date.now()}`,
      type: "contradictory_open",
      edge_ids: selectedMembers(geo, selected),
      effective_at_s: at,
      report_at_s: at,
      confidence: 0.55,
      note: "Contradictory open report. The physical closure is not reversed.",
    });
  }

  const people = scenario?.groups.reduce((sum, group) => sum + group.count, 0) ?? 0;
  const arrived = frame?.arrived ?? 0;
  const unserved = run?.frames?.length ? people - (run.frames[run.frames.length - 1]?.arrived ?? 0) : people;
  const displaced = people - arrived;
  const activeHazards = (scenario?.incidents ?? []).filter((incident) => incident.effective_at_s <= (frame?.time_s ?? 0));

  function adopt(next: Scenario) {
    setScenario(next);
    setLoadedAt(stamp());
    setScenarios((current) => {
      const summary = {
        id: next.id,
        name: next.name,
        family: next.family,
        network_id: next.network_id,
        seed: next.seed,
        horizon_s: next.horizon_s,
        tick_s: next.tick_s,
        people: next.groups.reduce((sum, group) => sum + group.count, 0),
        description: next.description,
        version: next.version,
        content_hash: next.content_hash,
      };
      const without = current.filter((item) => item.id !== next.id);
      return [...without, summary].sort((a, b) => a.id.localeCompare(b.id));
    });
    setScenarioId(next.id);
  }

  const shownHospital = catalog.find((item) => item.id === hospitalId) ?? catalog[0] ?? null;
  const shownShelter = scenario?.shelters.find((item) => item.id === shelterId) ?? null;
  const openShelters = scenario?.shelters.filter((item) => item.occupancy < item.total_capacity).length ?? 0;
  const shelterCount = scenario?.shelters.length ?? 0;
  const etaHours = Math.floor((scenario?.horizon_s ?? 0) / 3600);
  const etaMinutes = Math.round(((scenario?.horizon_s ?? 0) % 3600) / 60);
  const evacuatedShare = people ? Math.round((arrived / people) * 100) : 0;
  const nowLabel = formatDateTime(lang, new Date());

  return (
    <>
      <a className="skip" href="#content">{t("skipToContent")}</a>
      <header className="topbar">
        <button className="icon-button mobile-menu" type="button" aria-label={t("toggleNav")} onClick={() => setMenuOpen((value) => !value)}>
          <LayoutDashboard size={18} />
        </button>
        <a className="brand" href="#content" onClick={(event) => { event.preventDefault(); setScreen("overview"); }}>
          <svg className="logo" viewBox="0 0 44 44" aria-hidden="true">
            <path d="M17 3h10v14h14v10H27v14H17V27H3V17h14z" fill="var(--danger)" />
            <path d="M5 22h9l4-10 7 20 5-10h9" fill="none" stroke="#101721" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span>
            <strong>RESCUE GRID</strong>
            <small>{t("brandTag")}</small>
          </span>
        </a>
        <button className="header-control location" type="button" onClick={() => setNotice(t("regionNotice"))}>
          <MapPin size={18} />
          <span>{t("regionShort")}</span>
          <ChevronDown className="chevron" size={16} />
        </button>
        {scenario && (
          <div className="incident-chip">
            <Activity size={28} />
            <div>
              <b>{incidentTitle(scenario.id, t)}</b>
              <small>{scenarioLabel(lang,scenario.id, scenario.name)}</small>
            </div>
          </div>
        )}
        <div className="mode"><i />{t("simModeFull")}</div>
        <div className="header-spacer" />
        <div className="header-time">
          <Clock3 size={16} />
          <span>{frame ? formatClock(lang,frame.time_s, units) : nowLabel}</span>
        </div>
        <button className="icon-button bell" type="button" aria-label={t("notifications")} onClick={() => setNotice(link === "cache" ? t("cacheNote") : link === "replay" ? t("offline") : t("bannerSub"))}>
          <Bell size={18} />
          <i />
        </button>
        <button className="header-control role" type="button" onClick={() => setScreen("settings")}>
          <UserRound size={18} />
          <span>{t("commandCenter")}</span>
          <ChevronDown className="chevron" size={16} />
        </button>
      </header>
      <div className="app-shell">
        <aside className={menuOpen ? "sidebar open" : "sidebar"} id="sidebar">
          <nav className="navigation" aria-label={t("mainNav")}>
            {DASH_NAV.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  className="nav-item"
                  type="button"
                  aria-current={screen === item.id ? "page" : undefined}
                  onClick={() => { setScreen(item.id); setMenuOpen(false); }}
                >
                  <Icon size={20} />
                  {t(item.label)}
                </button>
              );
            })}
          </nav>
          <section className="layers">
            <h2><Layers3 size={18} /> {t("mapLayers")}</h2>
            <LayerCheck label={t("layerRoutes")} swatch="route" checked={layers.access} onChange={(checked) => setLayers({ ...layers, access: checked })} />
            <LayerCheck label={t("layerBlocked")} swatch="blocked" mark="×" checked={layers.hazards} onChange={(checked) => setLayers({ ...layers, hazards: checked })} />
            <LayerCheck label={t("layerHospitals")} swatch="hospital" mark="H" checked={layers.hospitals} onChange={(checked) => setLayers({ ...layers, hospitals: checked })} />
            <LayerCheck label={t("layerShelters")} swatch="shelter" checked={layers.shelters} onChange={(checked) => setLayers({ ...layers, shelters: checked })} />
            <LayerCheck label={t("layerHazard")} swatch="hazard" checked={layers.roads} onChange={(checked) => setLayers({ ...layers, roads: checked })} />
            <LayerCheck label={t("layerAffected")} swatch="affected" checked={layers.demand} onChange={(checked) => setLayers({ ...layers, demand: checked })} />
            <LayerCheck label={t("layerUnits")} swatch="unit" checked={showUnits} onChange={setShowUnits} />
            <LayerCheck label={t("osmPois")} swatch="hospital" checked={Boolean(layers.osmPois)} onChange={(checked) => setLayers({ ...layers, osmPois: checked })} />
            <LayerCheck label={t("cityHazards")} swatch="hazard" checked={Boolean(layers.cityHazards)} onChange={(checked) => setLayers({ ...layers, cityHazards: checked })} />
            <LayerCheck label={t("quakes")} swatch="blocked" checked={Boolean(layers.quakes)} onChange={(checked) => setLayers({ ...layers, quakes: checked })} />
            <LayerCheck label={t("sensors")} swatch="affected" checked={Boolean(layers.sensors)} onChange={(checked) => setLayers({ ...layers, sensors: checked })} />
          </section>
          <div className="sidebar-foot">
            <span className="status-dot" /> {t("localExercise")}
            <small>{t("allSimulated")}</small>
            <button type="button" onClick={() => setScreen("access")}>{t("access")}</button>
            <button type="button" onClick={() => setScreen("transfers")}>{t("transfers")}</button>
          </div>
        </aside>
        <main id="content" className={["workspace", screen === "overview" ? "fit" : "", screen === "twin" || screen === "live" || screen === "planner" ? "stage" : ""].filter(Boolean).join(" ")}>
          {loading && <p>{t("loading")}</p>}
          {error ? <p className="error">{showError(error)}</p> : null}
          {scenario && screen !== "overview" && (
            <div className="row command">
              <label>
                {t("scenario")}
                <select
                  value={scenarioId}
                  onChange={(event) => {
                    setScenarioId(event.target.value);
                    setRun(null);
                    setPlaying(false);
                  }}
                  disabled={offline}
                >
                  {scenarios.map((item) => (
                    <option key={item.id} value={item.id}>
                      {scenarioLabel(lang,item.id, item.name)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {t("plannerLabel")}
                <select value={planner} onChange={(event) => setPlanner(event.target.value)} disabled={offline}>
                  {PLANNERS.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
              <div className="run-controls">
                <button className="go" type="button" disabled={busy || offline} onClick={() => execute()}>
                  {busy ? <LoaderCircle size={16} className="spin" /> : <Play size={16} />}
                  <span>{t("run")}</span>
                </button>
                <button className="halt" type="button" disabled={!busy && !playing && !run} onClick={stopSimulation}>
                  <Square size={13} />
                  <span>{t("stop")}</span>
                </button>
              </div>
            </div>
          )}

          {screen === "overview" && scenario && (
            <>
              <section className="kpi-row" aria-label={t("indicators")}>
                <Kpi tone="red" icon={<Users size={22} />} label={t("kpiPeople")} value={formatNumber(lang, people)} sub={t("kpiDisplaced")} subClass="red-text" />
                <Kpi tone="green" icon={<Users size={22} />} label={t("kpiEvacuated")} value={formatNumber(lang, arrived)} sub={`${evacuatedShare}%`} subClass="green-text" />
                <Kpi tone="red" icon={<Activity size={22} />} label={t("kpiZones")} value={String(activeHazards.length)} sub={t("kpiActive")} />
                <Kpi tone="blue" icon={<Hospital size={22} />} label={t("kpiHospitalLoad")} value="—" sub={t("kpiUnpublished")} subClass="muted" />
                <Kpi tone="green" icon={<House size={22} />} label={t("kpiSheltersAvail")} value={`${openShelters} / ${shelterCount}`} sub={shelterCount ? `${Math.round((openShelters / shelterCount) * 100)}%` : "—"} subClass="green-text" />
                <Kpi tone="red" icon={<Route size={22} />} label={t("kpiBlocked")} value={String(closed.length)} sub={t("kpiScenario")} />
                <Kpi tone="blue" icon={<Ambulance size={22} />} label={t("kpiUnits")} value={String(motion?.movers.length ?? 0)} sub={t("kpiExercise")} />
                <Kpi tone="amber" icon={<Clock3 size={22} />} label={t("kpiEta")} value={t("etaValue", { hours: etaHours, minutes: etaMinutes })} sub={t("kpiHorizon")} subClass="green-text" time />
              </section>
              <section className="primary-grid">
                <div className="map panel">
                  <MapView
                    {...mapShared}
                    networkId={scenario.network_id}
                    data={geo}
                    closed={closed}
                    selected={selected}
                    layers={layers}
                    onSelect={setSelected}
                    water={waterGeojson(waterSources.filter((source) => keepSource(source, waterFilters)))}
                    selectedWater={selectedWater}
                    onSelectWater={setSelectedWater}
                    hospitals={hospitalGeo(catalog)}
                    onSelectHospital={setHospitalId}
                    posts={cordon.geo}
                    motion={showUnits ? motion : null}
                    plainLabel={t("basemapCanvas")}
                    lang={lang}
                  />
                  <div className="map-tag"><i /> {t("scenarioMap")} <span>· {t("policePosts", { n: cordon.posts.length })}</span></div>
                  <div className="map-footer">{t("mapNotNav")}</div>
                </div>
                <aside className="panel detail-panel" aria-live="polite">
                  {shownShelter ? (
                    <ShelterDetail shelter={shownShelter} onClose={() => setShelterId(null)} t={t} lang={lang} />
                  ) : shownHospital ? (
                    <HospitalDetail
                      hospital={shownHospital}
                      t={t}
                      onClose={() => setHospitalId(null)}
                      onPreview={() => setNotice(t("destinationNotice", { name: shownHospital.name }))}
                    />
                  ) : (
                    <div className="detail-empty">
                      <Hospital size={36} />
                      <h2>{t("selectFeature")}</h2>
                      <p>{t("selectFeatureHint")}</p>
                    </div>
                  )}
                </aside>
              </section>
              <section className="bottom-grid">
                <article className="panel recommendations">
                  <h2><Sparkles className="blue-text" size={18} /> {cordon.posts.length ? t("cordonPlan") : t("systemRecommendations")}</h2>
                  <div className="recommendation-list">
                    {(cordon.posts.length
                      ? cordon.posts.map((post) => t("cordonPostLine", {
                          status: post.holding ? t("holding") : t("standBy"),
                          place: post.place,
                          minute: t("minuteN", { n: post.minute }),
                          streets: plural(lang, "streetLinks", post.streets),
                        }))
                      : (scenario.assumptions.length ? scenario.assumptions : [scenario.description]).slice(0, 4)
                    ).map((line, index) => (
                      <button key={line} className={index === 0 ? "recommendation red" : "recommendation"} type="button" onClick={() => setNotice(t("exerciseCordonNotice", { line }))}>
                        <span className="number">{index + 1}</span>
                        <span>{line}</span>
                      </button>
                    ))}
                  </div>
                </article>
                <article className="panel hospital-list">
                  <h2><span className="square-h">H</span> {t("hospitalsCount", { n: catalog.length })}</h2>
                  <div className="table-label">{t("record")}</div>
                  <div>
                    {catalog.slice(0, 4).map((item) => (
                      <button key={item.id} className="list-row" type="button" onClick={() => { setHospitalId(item.id); setShelterId(null); }}>
                        <Hospital size={18} />
                        <span className="row-name">{item.name}</span>
                        <span className="status-pill amber">{item.beds_published === false ? "—" : (item.beds ?? "—")}</span>
                      </button>
                    ))}
                  </div>
                </article>
                <article className="panel shelter-list">
                  <h2><House className="green-text" size={18} /> {t("sheltersCount", { n: shelterCount })}</h2>
                  <div className="table-label">{t("occupancy")}</div>
                  <div>
                    {scenario.shelters.slice(0, 4).map((item) => {
                      const pct = item.total_capacity ? Math.round((item.occupancy / item.total_capacity) * 100) : 0;
                      return (
                        <button key={item.id} className="list-row shelter-row" type="button" onClick={() => { setShelterId(item.id); setHospitalId(null); }}>
                          <House size={18} />
                          <span className="row-name">{item.name}</span>
                          <span className={`status-pill ${pct >= 85 ? "red" : pct >= 65 ? "amber" : "green"}`}>{pct}%</span>
                        </button>
                      );
                    })}
                  </div>
                </article>
                <article className="panel simulation">
                  <h2><FlaskConical className="blue-text" size={18} /> Simulation Lab</h2>
                  <label className="sr-only" htmlFor="scenario">Scenario</label>
                  <select
                    id="scenario"
                    value={scenarioId}
                    disabled={offline}
                    onChange={(event) => { setScenarioId(event.target.value); setRun(null); setPlaying(false); }}
                  >
                    {scenarios.map((item) => (
                      <option key={item.id} value={item.id}>{scenarioLabel(lang,item.id, item.name)}</option>
                    ))}
                  </select>
                  <div className="simulation-actions">
                    <button className="primary-button" type="button" disabled={busy || offline} onClick={() => execute()}>
                      {busy ? <LoaderCircle size={18} className="spin" /> : <Play size={18} />}
                      {busy ? t("updating") : t("runSimulation")}
                    </button>
                    <button className="icon-button outlined" type="button" aria-label={t("stop")} disabled={!busy && !playing && !run} onClick={stopSimulation}>
                      <Square size={16} />
                    </button>
                  </div>
                  <small className="simulation-note">{t("simNoteDisplaced", { displaced, unserved: run ? unserved : people })}</small>
                </article>
              </section>
            </>
          )}

          {(screen === "twin" || screen === "live" || screen === "planner") && (
            <section className="split">
              <div>
                <MapView
                  {...mapShared}
                  networkId={scenario?.network_id ?? ""}
                  data={geo}
                  closed={closed}
                  selected={selected}
                  layers={layers}
                  onSelect={setSelected}
                  water={waterGeojson(waterSources.filter((source) => keepSource(source, waterFilters)))}
                  selectedWater={selectedWater}
                  onSelectWater={setSelectedWater}
                  hospitals={hospitalGeo(catalog)}
                  posts={cordon.geo}
                  motion={motion}
                  plainLabel={t("basemapCanvas")}
                />
                <div className="legend">
                  <span><i className="swatch road" /> {t("legendRoad")}</span>
                  <span><i className="swatch bridge" /> {t("legendBridge")}</span>
                  <span><i className="swatch closed" /> {t("legendClosed")}</span>
                  <span className="key shelter"><Tent size={14} /> {t("legendShelter")}</span>
                  <span className="key demand"><Users size={14} /> {t("legendDemand")}</span>
                  <span><i className="swatch access" /> {t("legendAccess")}</span>
                  <span className="key water-ok"><Droplet size={14} /> {t("legendWaterOk")}</span>
                  <span className="key water-low"><Droplet size={14} /> {t("legendWaterLow")}</span>
                  <span className="key water-dry"><Droplet size={14} /> {t("legendWaterDry")}</span>
                  <span className="key hospital-public"><Hospital size={14} /> {t("legendHospitalPublic")}</span>
                  <span className="key hospital-private"><Hospital size={14} /> {t("legendHospitalPrivate")}</span>
                  <span className="key car"><CarFront size={14} /> {t("legendCar")}</span>
                  <span className="key people"><PersonStanding size={14} /> {t("peopleFigure", { n: formatNumber(lang, PEOPLE_PER_FIGURE) })}</span>
                  <span className="key queue">{t("peopleQueue")}</span>
                  <span className="key ambulance">{t("eventFire")}</span>
                  <span className="muted">{t("eventSmoke")}</span>
                  <span className="key water-ok">{t("eventFlood")}</span>
                  <span className="muted">{t("eventDebris")}</span>
                  <span className="key heli">{t("eventCordon")}</span>
                  <span className="muted">{t("eventLights")}</span>
                  <span className="key ambulance"><Ambulance size={14} /> {t("legendAmbulance")}</span>
                  <span className="key heli"><Helicopter size={14} /> {t("legendHeli")}</span>
                  <span className="muted">{t("osmCredit")}</span>
                </div>
              </div>
              <aside className="stack">
                {screen === "live" && (
                  <div className="panel">
                    <div className="clock">{formatClock(lang, frame?.time_s ?? 0, units)}</div>
                    <div className="actions">
                      <div className="run-controls">
                        <button className="go" type="button" disabled={busy || offline} onClick={() => execute()}>
                          {busy ? <LoaderCircle size={16} className="spin" /> : <Play size={16} />}
                          <span>{t("run")}</span>
                        </button>
                        <button className="halt" type="button" disabled={!busy && !playing && !run} onClick={stopSimulation}>
                          <Square size={13} />
                          <span>{t("stop")}</span>
                        </button>
                      </div>
                      <button type="button" onClick={() => setPlaying((value) => !value)}>{playing ? t("pause") : t("play")}</button>
                      <button type="button" onClick={() => setIndex((value) => Math.max(0, value - 1))}>←</button>
                      <button type="button" onClick={() => setIndex((value) => Math.min((run?.frames?.length ?? 1) - 1, value + 1))}>{t("step")}</button>
                    </div>
                    <label>
                      {t("speed")}
                      <input type="number" min={0} max={2000} value={speed} onChange={(event) => setSpeed(Number(event.target.value))} />
                    </label>
                    <p className="muted">{t("keys")}</p>
                    <label>
                      {t("selectRoad")}
                      <select value={selected ?? ""} onChange={(event) => setSelected(event.target.value || null)}>
                        <option value="">{t("selectRoad")}</option>
                        {roadChoices(geo).map((feature) => (
                            <option key={String(feature.properties.id)} value={String(feature.properties.id)}>
                              {String(feature.properties.name || feature.properties.id)}
                            </option>
                          ))}
                      </select>
                    </label>
                    <div className="actions">
                      <button className="danger" type="button" disabled={!selected || offline || busy} onClick={injectClosure}>
                        {t("closeRoad")}
                      </button>
                      <button type="button" disabled={!selected || offline || busy} onClick={() => injectCapacity()}>
                        {t("reduceCapacity")}
                      </button>
                      <button type="button" disabled={!selected || offline || busy} onClick={() => injectOpenReport()}>
                        {t("reportOpen")}
                      </button>
                    </div>
                    <p className="muted">{t("reportOpenNote")}</p>
                    <p className="muted">{frame?.plan_status ?? "not started"}</p>
                    <h2>{t("closedAt")}</h2>
                    {closed.length ? (
                      <ul className="list">{closed.map((edgeId) => <li key={edgeId}>{edgeId}</li>)}</ul>
                    ) : (
                      <p className="muted">{t("noneClosed")}</p>
                    )}
                    <h2>{t("timeline")}</h2>
                    <Timeline incidents={scenario?.incidents ?? []} time={frame?.time_s ?? 0} units={units} t={t} lang={lang} />
                    <h2>{t("exerciseUnits")}</h2>
                    {!liveRun && <p className="muted">{t("liveOnly")}</p>}
                    <p className="muted">{t("simOnly")}</p>
                    {(frame?.rescue_units ?? []).map((unit) => (
                      <button key={unit.id} className="list-row" type="button" onClick={() => setSelectedUnit(unit.id)}>
                        <span className="row-name">{lang === "mk" ? unit.label_mk : unit.label_en}</span>
                        <span className="status-pill">{unit.phase}</span>
                      </button>
                    ))}
                    {selectedUnit && liveRun && (
                      <div className="actions">
                        <button type="button" disabled={!liveRun} onClick={() => void api.unitOrder(liveRunId!, selectedUnit, { action: "hold" })}>{t("orderHold")}</button>
                        <button type="button" disabled={!liveRun} onClick={() => void api.unitOrder(liveRunId!, selectedUnit, { action: "release" })}>{t("orderRelease")}</button>
                        <button type="button" disabled={!liveRun} onClick={() => void api.unitOrder(liveRunId!, selectedUnit, { action: "return" })}>{t("orderReturn")}</button>
                        <button type="button" disabled={!liveRun || !selected} onClick={() => void api.unitOrder(liveRunId!, selectedUnit, { action: "cordon-on", edge_ids: selectedMembers(geo, selected) })}>{t("orderCordonOn")}</button>
                        <button type="button" disabled={!liveRun || !selected} onClick={() => void api.unitOrder(liveRunId!, selectedUnit, { action: "cordon-off", edge_ids: selectedMembers(geo, selected) })}>{t("orderCordonOff")}</button>
                      </div>
                    )}
                    <h2>{t("instructorMarks")}</h2>
                    <div className="actions">
                      {MARK_TYPES.map((kind) => (
                        <button key={kind} type="button" aria-pressed={instructorTool === kind} disabled={!liveRun} onClick={() => setInstructorTool(instructorTool === kind ? null : kind)}>
                          {t(kind === "blocked_road" ? "markBlocked" : kind === "damaged_bridge" ? "markBridge" : kind === "collapsed_building" ? "markCollapse" : kind === "fire_area" ? "markFire" : "markFlood")}
                        </button>
                      ))}
                    </div>
                    <h2>{t("signals")}</h2>
                    {(frame?.traffic_signals ?? []).slice(0, 8).map((signal) => (
                      <button key={signal.id} className="list-row" type="button" onClick={() => setSelectedSignal(signal.id)}>
                        <span className="row-name">{signal.id}</span>
                        <span className="status-pill">{signal.mode}</span>
                      </button>
                    ))}
                    {selectedSignal && liveRun && (
                      <div className="actions">
                        <button type="button" onClick={() => void api.setSignal(liveRunId!, selectedSignal, "cycle")}>{t("signalCycle")}</button>
                        <button type="button" onClick={() => void api.setSignal(liveRunId!, selectedSignal, "priority")}>{t("signalPriority")}</button>
                        <button type="button" onClick={() => void api.setSignal(liveRunId!, selectedSignal, "failed")}>{t("signalFailed")}</button>
                      </div>
                    )}
                    <h2>{t("actionLog")}</h2>
                    <ul className="list">
                      {(run?.action_log ?? run?.final?.action_log ?? []).slice(-12).map((entry, i) => (
                        <li key={`${entry.time_s}-${i}`}>{formatClock(lang, entry.time_s, units)} · {formatActor(entry.actor, t)} · {formatLog(entry.action, t)}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {screen === "planner" && <PlanCard plan={plan} units={units} lang={lang} t={t} empty={t("noPlan")} validated={t("validated")} rejected={t("rejected")} />}
                {screen === "twin" && (
                  <div className="panel stack">
                    <h2>{t("layers")}</h2>
                    <LayerToggles layers={layers} setLayers={setLayers} t={t} />
                    <p className="muted">{t("mapSourceNote")}</p>
                    <WaterPanel
                      t={t}
                      lang={lang}
                      sources={waterSources.filter((source) => keepSource(source, waterFilters))}
                      filters={waterFilters}
                      setFilters={setWaterFilters}
                      drought={drought}
                      setDrought={setDrought}
                      recommendations={waterTips}
                      metrics={waterMetrics}
                      selectedId={selectedWater}
                      onSelect={setSelectedWater}
                      disabled={offline || busy}
                      onAdd={async (draft) => {
                        const created = await api.addWater(draft);
                        const [listed, pickups] = await Promise.all([
                          api.waterSources(drought),
                          api.waterPickups("wf-vodno", drought),
                        ]);
                        setWaterSources(listed.sources);
                        setWaterTips(pickups.recommendations);
                        setWaterMetrics(pickups.metrics);
                        setSelectedWater(created.source.id);
                      }}
                    />
                    <h2>{t("graphNotes")}</h2>
                    <ul className="list">{limitations.map((item) => <li key={item}>{item}</li>)}</ul>
                    <h2>{t("highBetweenness")}</h2>
                    <ul className="list">
                      {critical.slice(0, 5).map((edge) => (
                        <li key={String(edge.edge_id)}>{String(edge.edge_id)} · {String(edge.betweenness)}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <div className="panel">
                  <Counts frame={frame} people={people} t={t} />
                </div>
              </aside>
            </section>
          )}

          {screen === "builder" && scenario && (
            <Builder scenario={scenario} disabled={offline} units={units} t={t} lang={lang} onSaved={adopt} onError={setError} />
          )}
          {screen === "shelters" && scenario && (
            <Shelters scenario={scenario} frame={frame} disabled={offline} t={t} onSaved={adopt} onError={setError} />
          )}
          {screen === "access" && scenario && <Access scenario={scenario} run={run} geo={geo} t={t} lang={lang} />}
          {screen === "hospitals" && (
            <section className="stack">
              <MapView
                {...mapShared}
                className="compact"
                networkId={scenario?.network_id ?? ""}
                data={geo}
                closed={closed}
                selected={selected}
                layers={layers}
                onSelect={setSelected}
                hospitals={hospitalGeo(catalog)}
                posts={cordon.geo}
                motion={motion}
                plainLabel={t("basemapCanvas")}
              />
              <p className="legend"><span className="muted">{t("hospitalLegendNote")}</span></p>
              <HospitalStatus medical={run?.medical} catalog={catalog} t={t} />
            </section>
          )}
          {screen === "transfers" && <MedicalTransfers medical={run?.medical} t={t} />}
          {screen === "alerts" && <ResourceAlerts medical={run?.medical} t={t} />}
          {screen === "sources" && (
            <SourcesPanel
              lang={lang}
              sources={sourceRows}
              age={cityContext?.age_bands ?? {}}
              buildings={cityContext?.osm_buildings}
              weather={cityContext?.weather}
            />
          )}
          {screen === "settings" && scenario && (
            <Settings
              speed={speed}
              setSpeed={setSpeed}
              units={units}
              setUnits={setUnits}
              lang={lang}
              setLang={setLang}
              theme={theme}
              setTheme={setTheme}
              view3d={view3d}
              setView3d={setView3d}
              quality={quality}
              setQuality={setQuality}
              layers={layers}
              setLayers={setLayers}
              scenario={scenario}
              note={settingsNote}
              disabled={offline}
              t={t}
              onSaved={adopt}
              onRemember={(message) => setSettingsNote(message)}
              onError={setError}
            />
          )}
          <footer className="workspace-footer">
            <span>{t("researchPrototype")}</span>
            <span>{t("footerStatus", { store: dbBackend === "postgres" ? t("dbConnected") : t("cachedCatalog"), loaded: loadedAt ? formatDateTime(lang, new Date(loadedAt)) : t("notLoaded") })}</span>
          </footer>
        </main>
      </div>
      {notice && (
        <dialog open>
          <button className="icon-button modal-close" type="button" aria-label={t("closeDialog")} onClick={() => setNotice(null)}><X size={18} /></button>
          <h2>{t("simNote")}</h2>
          <p>{notice}</p>
        </dialog>
      )}
    </>
  );
}

function incidentTitle(id: string, t: (key: Key) => string): string {
  if (id.includes("quake")) return t("titleQuake");
  if (id.includes("fire")) return t("titleFire");
  if (id.includes("flood")) return t("titleFlood");
  if (id.includes("quiet") || id.includes("normal")) return t("titleQuiet");
  return t("titleExercise");
}

function formatLog(action: string, t: (key: Key, params?: Params) => string): string {
  const mark = action.match(/^mark (\S+) (\S+)/);
  if (mark) return t("logMark", { type: mark[1], id: mark[2] });
  const withdraw = action.match(/^withdraw (\S+)/);
  if (withdraw) return t("logWithdraw", { id: withdraw[1] });
  const signal = action.match(/^signal (\S+) (\S+)/);
  if (signal) return t("logSignal", { id: signal[1], mode: signal[2] });
  return action;
}

function formatActor(actor: string, t: (key: Key) => string): string {
  if (actor === "instructor") return t("logActorInstructor");
  if (actor === "system") return t("logActorSystem");
  return actor;
}

function explainNote(item: { code: string; en: string; params?: Record<string, string | number> }, t: (key: Key, params?: Params) => string): string {
  const key = `explain_${item.code}` as Key;
  const params = { flag: item.en, ...item.params };
  const text = t(key, params);
  return text === key ? item.en : text;
}

function incidentKind(type: string, t: (key: Key) => string): string {
  if (type === "road_closure") return t("typeRoadClosure");
  if (type === "capacity_reduction") return t("typeCapacityReduction");
  if (type === "shelter_closure") return t("typeShelterClosure");
  return type;
}

function Kpi({ tone, icon, label, value, sub, subClass, time }: { tone: string; icon: ReactNode; label: string; value: string; sub: string; subClass?: string; time?: boolean }) {
  return (
    <article className={`kpi ${tone}`}>
      {icon}
      <div>
        <small>{label}</small>
        <strong className={time ? "time-value" : undefined}>{value}</strong>
        <span className={subClass}>{sub}</span>
      </div>
    </article>
  );
}

function LayerCheck({ label, swatch, mark, checked, onChange }: { label: string; swatch: string; mark?: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <label>
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
      <span className={`legend ${swatch}`}>{mark}</span>
      {label}
    </label>
  );
}

function HospitalDetail({
  hospital,
  onClose,
  onPreview,
  t,
}: {
  hospital: { name: string; ownership?: string; beds?: number; beds_published?: boolean; status: string; capacity_source?: string; note?: string };
  onClose: () => void;
  onPreview: () => void;
  t: (key: Key) => string;
}) {
  const beds = hospital.beds_published === false ? t("unpublished") : (hospital.beds ?? "—");
  return (
    <>
      <div className="detail-title">
        <span className="square-h">H</span>
        <div>
          <h2>{hospital.name}</h2>
          <small>{hospital.ownership ?? t("namedFacility")} · {t("exerciseRecord")}</small>
        </div>
        <button className="icon-button" type="button" aria-label={t("closeDetails")} onClick={onClose}><X size={16} /></button>
      </div>
      <div className="load-summary">
        <div className="donut" style={{ ["--load" as string]: 0, ["--ring-color" as string]: "var(--blue)" }}><b>—</b></div>
        <div className="load-copy">{t("hospitalRecord")}<small>{t("bedBoardNotLive")}</small></div>
        <span className="status-pill amber">{hospital.status === "open" ? t("statusOpen") : hospital.status === "closed" ? t("statusClosed") : hospital.status === "overloaded" ? t("statusOverloaded") : hospital.status}</span>
      </div>
      <div className="detail-metrics">
        <div className="metric"><Hospital size={18} /><span>{t("publishedBeds")}</span><strong>{beds}</strong></div>
        <div className="metric"><Activity size={18} /><span>{t("catalogStatus")}</span><strong>{hospital.status}</strong></div>
        <div className="metric"><Sparkles size={18} /><span>{t("sourceLabel")}</span><strong>{hospital.capacity_source ? t("sourceNoted") : t("sourceCatalog")}</strong></div>
      </div>
      <p className="detail-description">{hospital.note || hospital.capacity_source || t("capacitiesBlank")}</p>
      <button className="primary-button dispatch" type="button" onClick={onPreview}><Ambulance size={18} /> {t("dispatchMedical")}</button>
    </>
  );
}

function ShelterDetail({ shelter, onClose, t, lang }: { shelter: Shelter; onClose: () => void; t: (key: Key, params?: Params) => string; lang: Lang }) {
  const pct = shelter.total_capacity ? Math.round((shelter.occupancy / shelter.total_capacity) * 100) : 0;
  return (
    <>
      <div className="detail-title">
        <span className="square-h shelter-mark"><House size={22} /></span>
        <div>
          <h2>{shelter.name}</h2>
          <small>{t("emergencyShelter")}</small>
        </div>
        <button className="icon-button" type="button" aria-label={t("closeDetails")} onClick={onClose}><X size={16} /></button>
      </div>
      <div className="load-summary">
        <div className="donut" style={{ ["--load" as string]: pct, ["--ring-color" as string]: pct >= 85 ? "var(--red)" : "var(--green)" }}><b>{pct}%</b></div>
        <div className="load-copy">{t("occupancy")}<small>{t("occupancyPeople", { used: formatNumber(lang, shelter.occupancy), total: formatNumber(lang, shelter.total_capacity) })}</small></div>
        <span className={`status-pill ${pct >= 85 ? "red" : "green"}`}>{pct >= 85 ? t("nearFull") : t("available")}</span>
      </div>
      <p className="detail-description">{shelter.note || t("shelterCapacityNote")}</p>
    </>
  );
}

function Stat({ label, value, tone }: { label: string; value: number | string; tone?: "warn" | "ok" }) {
  return (
    <div className={tone ? `card ${tone}` : "card"}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function Counts({ frame, people, t }: { frame: Frame | undefined; people: number; t: (key: Key) => string }) {
  return (
    <div className="grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
      <Stat label={t("arrived")} value={frame?.arrived ?? 0} />
      <Stat label={t("enroute")} value={frame?.enroute ?? 0} />
      <Stat label={t("waiting")} value={frame?.waiting ?? people} />
      <Stat label={t("stranded")} value={frame?.stranded ?? 0} />
    </div>
  );
}

function LayerToggles({ layers, setLayers, t }: { layers: MapLayers; setLayers: (layers: MapLayers) => void; t: (key: Key) => string }) {
  const items: Array<[keyof MapLayers, Key]> = [
    ["roads", "roads"],
    ["access", "accessLinks"],
    ["demand", "demand"],
    ["shelters", "sheltersLayer"],
    ["hazards", "hazardLayer"],
    ["water", "waterLayer"],
  ];
  return (
    <div className="checks">
      {items.map(([key, label]) => (
        <label key={key}>
          <input
            type="checkbox"
            checked={layers[key]}
            onChange={(event) => setLayers({ ...layers, [key]: event.target.checked })}
          />
          {t(label)}
        </label>
      ))}
    </div>
  );
}

function IncidentTable({ incidents, units = "seconds", lang, t }: { incidents: Incident[]; units?: "seconds" | "minutes"; lang: Lang; t: (key: Key) => string }) {
  if (!incidents.length) return <p className="muted">{t("noDisruption")}</p>;
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr><th>{t("colId")}</th><th>{t("colType")}</th><th>{t("colEffective")}</th><th>{t("colReported")}</th><th>{t("colConfidence")}</th></tr>
        </thead>
        <tbody>
          {incidents.map((incident) => (
            <tr key={incident.id}>
              <td>{incident.id}</td>
              <td>{incidentKind(incident.type, t)}</td>
              <td>{formatClock(lang, incident.effective_at_s, units)}</td>
              <td>{formatClock(lang, incident.report_at_s, units)}</td>
              <td>{incident.confidence}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Timeline({ incidents, time, units, t, lang }: { incidents: Incident[]; time: number; units: "seconds" | "minutes"; t: (key: Key) => string; lang: Lang }) {
  if (!incidents.length) return <p className="muted">{t("noneClosed")}</p>;
  return (
    <ul className="list">
      {incidents.map((incident) => {
        const reported = incident.report_at_s <= time;
        const physical = incident.effective_at_s <= time;
        const kind = reported && incident.type === "contradictory_open" ? "uncertain" : reported ? "known" : physical ? "physical" : "scheduled";
        const label = kind === "known" ? t("known") : kind === "physical" ? t("physical") : kind === "uncertain" ? t("uncertain") : t("scheduled");
        return (
          <li key={incident.id}>
            <span className={`mark ${kind}`}><i aria-hidden="true" />{label}</span>
            {incidentKind(incident.type, t)} · {formatClock(lang, incident.effective_at_s, units)}
          </li>
        );
      })}
    </ul>
  );
}

function PlanCard({ plan, units, lang, t, empty, validated, rejected }: { plan: Plan | null; units: "seconds" | "minutes"; lang: Lang; t: (key: Key, params?: Params) => string; empty: string; validated: string; rejected: string }) {
  if (!plan) return <div className="panel"><p>{empty}</p></div>;
  const ok = plan.validation?.valid;
  const warnings = plan.explanations.filter((item) => item.code !== "route_geometry");
  return (
    <div className="panel stack">
      <span className={ok ? "tag ok" : "tag bad"}><i />{ok ? validated : rejected}</span>
      <p>{plan.solver_status} · {plan.repair_mode} · {t("snapshotAt", { time: formatClock(lang, plan.snapshot_time_s, units) })}</p>
      <p className="muted">{plan.solver_note}</p>
      <div className="table-scroll">
        <table>
          <thead>
            <tr><th>{t("colGroup")}</th><th>{t("colPeople")}</th><th>{t("colRole")}</th><th>{t("colShelter")}</th><th>{t("colDepart")}</th><th>{t("colArrive")}</th><th>{t("colRoute")}</th></tr>
          </thead>
          <tbody>
            {plan.assignments.map((row) => (
              <tr key={`${row.group_id}-${row.departure_tick}-${row.route_edge_ids.join("-")}`}>
                <td>{row.group_id}</td>
                <td>{row.count}</td>
                <td>{row.route_role}</td>
                <td>{row.shelter_id}</td>
                <td>{row.departure_tick}</td>
                <td>{row.arrival_tick}</td>
                <td>{row.route_edge_ids.join(" → ") || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="list">
        {warnings.map((item) => <li key={`${item.code}-${item.en}`}>{explainNote(item, t)}</li>)}
      </ul>
    </div>
  );
}

function Builder({ scenario, disabled, units, t, lang, onSaved, onError }: { scenario: Scenario; disabled: boolean; units: "seconds" | "minutes"; t: (key: Key, params?: Params) => string; lang: Lang; onSaved: (scenario: Scenario) => void; onError: (error: unknown) => void }) {
  const [name, setName] = useState(`${scenarioLabel(lang, scenario.id, scenario.name)} ${t("copySuffix")}`);
  const [seed, setSeed] = useState(scenario.seed);
  const [horizon, setHorizon] = useState(scenario.horizon_s);
  const [counts, setCounts] = useState<Record<string, number>>(() => Object.fromEntries(scenario.groups.map((group) => [group.id, group.count])));
  const [edge, setEdge] = useState("");
  const [kind, setKind] = useState("road_closure");
  const [at, setAt] = useState(180);
  const [factor, setFactor] = useState(0.4);
  useEffect(() => {
    setName(`${scenarioLabel(lang, scenario.id, scenario.name)} ${t("copySuffix")}`);
    setSeed(scenario.seed);
    setHorizon(scenario.horizon_s);
    setCounts(Object.fromEntries(scenario.groups.map((group) => [group.id, group.count])));
  }, [scenario, lang, t]);
  return (
    <section className="stack">
      <h1>{t("builder")}</h1>
      <div className="panel">
        <p>{scenario.description}</p>
        <ul className="list">{scenario.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
      </div>
      <form
        className="panel stack"
        onSubmit={async (event) => {
          event.preventDefault();
          try {
            const response = await api.forkScenario(scenario.id, { name, seed, horizon_s: horizon });
            onSaved(response.scenario as unknown as Scenario);
          } catch (error) {
            onError(error instanceof ApiError ? error : { key: "copyFailed" });
          }
        }}
      >
        <div className="row">
          <label>{t("copyName")}<input value={name} onChange={(event) => setName(event.target.value)} required /></label>
          <label>{t("seed")}<input type="number" min={0} value={seed} onChange={(event) => setSeed(Number(event.target.value))} /></label>
          <label>{t("horizonS")}<input type="number" min={scenario.tick_s} step={scenario.tick_s} value={horizon} onChange={(event) => setHorizon(Number(event.target.value))} /></label>
          <button className="primary" type="submit" disabled={disabled}>{t("createCopy")}</button>
        </div>
      </form>
      <form
        className="panel stack"
        onSubmit={async (event) => {
          event.preventDefault();
          try {
            const response = await api.patchScenario(scenario.id, {
              version: scenario.version,
              seed,
              horizon_s: horizon,
              group_counts: counts,
            });
            onSaved(response.scenario as unknown as Scenario);
          } catch (error) {
            onError(error instanceof ApiError ? error : { key: "saveFailed" });
          }
        }}
      >
        <table>
          <thead><tr><th>{t("colGroup")}</th><th>{t("colOrigin")}</th><th>{t("colPeople")}</th></tr></thead>
          <tbody>
            {scenario.groups.map((group) => (
              <tr key={group.id}>
                <td>{group.label}</td>
                <td>{group.origin_node}</td>
                <td>
                  <input type="number" min={0} value={counts[group.id] ?? 0} onChange={(event) => setCounts({ ...counts, [group.id]: Number(event.target.value) })} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <button className="primary" type="submit" disabled={disabled}>{t("saveScenario")}</button>
      </form>
      <form
        className="panel row"
        onSubmit={async (event) => {
          event.preventDefault();
          try {
            const response = await api.addIncident(scenario.id, scenario.version, {
              id: `edit_${Date.now()}`,
              type: kind,
              edge_ids: kind === "shelter_closure" ? [] : [edge],
              shelter_id: kind === "shelter_closure" ? edge : null,
              effective_at_s: at,
              report_at_s: at + scenario.tick_s,
              confidence: 0.85,
              severity: 1,
              capacity_factor: kind === "capacity_reduction" ? factor : null,
              source: "scenario_editor",
              simulation_only: true,
              note: "Added in the scenario editor. Simulated only.",
            });
            onSaved((response as { scenario: Scenario }).scenario);
          } catch (error) {
            onError(error instanceof ApiError ? error : { key: "incidentFailed" });
          }
        }}
      >
        <label>
          {t("addDisruption")}
          <select value={kind} onChange={(event) => setKind(event.target.value)}>
            <option value="road_closure">{t("typeRoadClosure")}</option>
            <option value="capacity_reduction">{t("typeCapacityReduction")}</option>
            <option value="shelter_closure">{t("typeShelterClosure")}</option>
          </select>
        </label>
        <label>{kind === "shelter_closure" ? t("shelterId") : t("edgeId")}<input value={edge} onChange={(event) => setEdge(event.target.value)} required /></label>
        <label>{t("effectiveSecond")}<input type="number" min={0} value={at} onChange={(event) => setAt(Number(event.target.value))} /></label>
        {kind === "capacity_reduction" && (
          <label>{t("factor")}<input type="number" min={0} max={1} step={0.05} value={factor} onChange={(event) => setFactor(Number(event.target.value))} /></label>
        )}
        <button className="primary" type="submit" disabled={disabled || !edge}>{t("addDisruption")}</button>
      </form>
      <IncidentTable incidents={scenario.incidents} units={units} lang={lang} t={t} />
    </section>
  );
}

function Shelters({ scenario, frame, disabled, t, onSaved, onError }: { scenario: Scenario; frame: Frame | undefined; disabled: boolean; t: (key: Key) => string; onSaved: (scenario: Scenario) => void; onError: (error: unknown) => void }) {
  const [caps, setCaps] = useState<Record<string, number>>(() => Object.fromEntries(scenario.shelters.map((shelter) => [shelter.id, shelter.total_capacity])));
  const [access, setAccess] = useState<Record<string, number>>(() => Object.fromEntries(scenario.shelters.map((shelter) => [shelter.id, shelter.accessible_capacity])));
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    setCaps(Object.fromEntries(scenario.shelters.map((shelter) => [shelter.id, shelter.total_capacity])));
    setAccess(Object.fromEntries(scenario.shelters.map((shelter) => [shelter.id, shelter.accessible_capacity])));
  }, [scenario]);
  return (
    <section className="stack">
      <h1>{t("shelters")}</h1>
      <p className="warn">{t("sheltersNote")}</p>
      <div className="table-scroll">
        <table>
          <thead><tr><th>{t("colName")}</th><th>{t("colTotal")}</th><th>{t("colAccessible")}</th><th>{t("colOccupancy")}</th><th>{t("colClosure")}</th></tr></thead>
          <tbody>
            {scenario.shelters.map((shelter) => {
              const closed = scenario.incidents.some((incident) => incident.type === "shelter_closure" && incident.shelter_id === shelter.id);
              return (
                <tr key={shelter.id}>
                  <td>{shelter.name}<div className="muted">{shelter.node} · {t("synthetic")}</div></td>
                  <td><input type="number" min={0} aria-label={`${shelter.name} total`} value={caps[shelter.id] ?? 0} onChange={(event) => setCaps({ ...caps, [shelter.id]: Number(event.target.value) })} /></td>
                  <td><input type="number" min={0} aria-label={`${shelter.name} accessible`} value={access[shelter.id] ?? 0} onChange={(event) => setAccess({ ...access, [shelter.id]: Number(event.target.value) })} /></td>
                  <td>{frame?.shelter_occupancy?.[shelter.id] ?? shelter.occupancy}</td>
                  <td>
                    <span className={closed ? "mark physical" : "mark known"}><i aria-hidden="true" />{closed ? t("closedInScenario") : t("openInScenario")}</span>
                    <button
                      type="button"
                      disabled={disabled || closed}
                      onClick={async () => {
                        try {
                          const response = await api.addIncident(scenario.id, scenario.version, {
                            id: `close_${shelter.id}_${Date.now()}`,
                            type: "shelter_closure",
                            shelter_id: shelter.id,
                            effective_at_s: 0,
                            report_at_s: 0,
                            confidence: 1,
                            severity: 1,
                            source: "scenario_editor",
                            simulation_only: true,
                            note: "Shelter marked closed in the scenario editor. Simulated only.",
                          });
                          onSaved((response as { scenario: Scenario }).scenario);
                        } catch (error) {
                          onError(error instanceof ApiError ? error : { key: "closeFailed" });
                        }
                      }}
                    >
                      {t("closeShelter")}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <button
        className="primary"
        type="button"
        disabled={disabled}
        onClick={async () => {
          try {
            const response = await api.patchScenario(scenario.id, {
              version: scenario.version,
              shelter_capacity: caps,
              shelter_accessible_capacity: access,
            });
            onSaved(response.scenario as unknown as Scenario);
            setSaved(true);
          } catch (error) {
            setSaved(false);
            onError(error instanceof ApiError ? error : { key: "saveFailed" });
          }
        }}
      >
        {t("saveShelter")}
      </button>
      {saved && <p className="warn">{t("savedCapacities")}</p>}
    </section>
  );
}

function Access({ scenario, run, geo, t, lang }: { scenario: Scenario; run: RunPayload | null; geo: FeatureCollection | null; t: (key: Key, params?: Params) => string; lang: Lang }) {
  const byGroup = run?.final?.by_group ?? {};
  const roads = (geo?.features ?? []).filter((feature) => feature.properties.kind === "road");
  const inaccessible = roads.filter((feature) => Number(feature.properties.accessible ?? 0) !== 1).length;
  return (
    <section className="stack">
      <h1>{t("access")}</h1>
      <p>{t("assistedNote")}</p>
      <p className="muted">
        {t("seatsRecorded", { n: scenario.resources?.accessible_seats ?? t("notRecorded") })} {scenario.resources?.notes}
      </p>
      <div className="table-scroll">
        <table>
          <thead><tr><th>{t("colGroup")}</th><th>{t("colAssisted")}</th><th>{t("colPeople")}</th><th>{t("colOrigin")}</th><th>{t("arrived")}</th><th>{t("unmet")}</th></tr></thead>
          <tbody>
            {scenario.groups.map((group) => {
              const outcome = byGroup[group.id];
              const unmet = outcome ? group.count - outcome.arrived : null;
              return (
                <tr key={group.id}>
                  <td>{group.label}</td>
                  <td>{group.assistance ? t("yes") : t("no")}</td>
                  <td>{group.count}</td>
                  <td>{group.origin_node}</td>
                  <td>{outcome?.arrived ?? "—"}</td>
                  <td>{unmet ?? "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="panel">
        <h2>{t("missing")}</h2>
        <ul className="list">
          <li>{t("noMobility")}</li>
          <li>{t("roadsNotAccessible", { n: formatNumber(lang, inaccessible) })}</li>
          {!scenario.groups.some((group) => group.assistance) && <li>{t("noAssistedGroup")}</li>}
          {!run?.final && <li>{t("serviceAfterRun")}</li>}
        </ul>
      </div>
    </section>
  );
}

function Settings({
  speed, setSpeed, units, setUnits, lang, setLang, theme, setTheme,   view3d, setView3d, quality, setQuality, layers, setLayers, scenario, note, disabled, t, onSaved, onRemember, onError,
}: {
  speed: number;
  setSpeed: (value: number) => void;
  units: "seconds" | "minutes";
  setUnits: (value: "seconds" | "minutes") => void;
  lang: Lang;
  setLang: (value: Lang) => void;
  theme: "night" | "day";
  setTheme: (value: "night" | "day") => void;
  view3d: boolean;
  setView3d: (value: boolean) => void;
  quality: MapQuality;
  setQuality: (value: MapQuality) => void;
  layers: MapLayers;
  setLayers: (layers: MapLayers) => void;
  scenario: Scenario;
  note: string;
  disabled: boolean;
  t: (key: Key, params?: Params) => string;
  onSaved: (scenario: Scenario) => void;
  onRemember: (message: string) => void;
  onError: (error: unknown) => void;
}) {
  const [alpha, setAlpha] = useState(scenario.weights.alpha_exposure_min);
  const [beta, setBeta] = useState(scenario.weights.beta_uncertainty_min);
  const [gamma, setGamma] = useState(scenario.weights.gamma_congestion_min);
  const [k, setK] = useState(scenario.weights.candidate_k);
  useEffect(() => {
    setAlpha(scenario.weights.alpha_exposure_min);
    setBeta(scenario.weights.beta_uncertainty_min);
    setGamma(scenario.weights.gamma_congestion_min);
    setK(scenario.weights.candidate_k);
  }, [scenario]);
  return (
    <section className="settings">
      <div className="settings-hero">
        <SettingsIcon size={28} />
        <div>
          <h1>{t("settings")}</h1>
          <p className="muted">{t("settingsLead")}</p>
        </div>
      </div>
      <div className="settings-grid">
        <article className="panel">
          <h2><Sun size={16} /> {t("theme")}</h2>
          <div className="choice">
            <button type="button" aria-pressed={theme === "night"} onClick={() => setTheme("night")}><Moon size={16} /> {t("themeNight")}</button>
            <button type="button" aria-pressed={theme === "day"} onClick={() => setTheme("day")}><Sun size={16} /> {t("themeDay")}</button>
          </div>
          <div className="choice">
            <button type="button" aria-pressed={!view3d} onClick={() => setView3d(false)}>{t("view2d")}</button>
            <button type="button" aria-pressed={view3d} onClick={() => setView3d(true)}>{t("view3d")}</button>
          </div>
          <div className="choice">
            <button type="button" aria-pressed={quality === "high"} onClick={() => setQuality("high")}>{t("qualityHigh")}</button>
            <button type="button" aria-pressed={quality === "medium"} onClick={() => setQuality("medium")}>{t("qualityMedium")}</button>
            <button type="button" aria-pressed={quality === "low"} onClick={() => setQuality("low")}>{t("qualityLow")}</button>
          </div>
          <p className="muted">{t("terrainNote")}</p>
        </article>
        <article className="panel">
          <h2><Languages size={16} /> {t("language")}</h2>
          <div className="choice">
            <button type="button" aria-pressed={lang === "en"} onClick={() => setLang("en")}>{t("english")}</button>
            <button type="button" aria-pressed={lang === "mk"} onClick={() => setLang("mk")}>{t("macedonian")}</button>
          </div>
        </article>
        <article className="panel">
          <h2><Clock3 size={16} /> {t("speed")}</h2>
          <label>
            {t("units")}
            <select value={units} onChange={(event) => setUnits(event.target.value as "seconds" | "minutes")}>
              <option value="seconds">seconds</option>
              <option value="minutes">minutes</option>
            </select>
          </label>
          <label>
            {t("speed")}
            <input type="number" min={0} max={2000} value={speed} onChange={(event) => setSpeed(Number(event.target.value))} />
          </label>
        </article>
        <article className="panel">
          <h2><Layers3 size={16} /> {t("mapSource")}</h2>
          <p>{t("mapSourceNote")}</p>
          <LayerToggles layers={layers} setLayers={setLayers} t={t} />
        </article>
      </div>
      <form
        className="panel stack"
        onSubmit={async (event) => {
          event.preventDefault();
          try {
            const response = await api.patchScenario(scenario.id, {
              version: scenario.version,
              alpha_exposure_min: alpha,
              beta_uncertainty_min: beta,
              gamma_congestion_min: gamma,
              candidate_k: k,
            });
            onSaved(response.scenario as unknown as Scenario);
          } catch (error) {
            onError(error instanceof ApiError ? error : { key: "saveFailed" });
          }
        }}
      >
        <h2><SlidersHorizontal size={16} /> {t("weights")}</h2>
        <div className="row">
          <label>{t("exposure")}<input type="number" min={0} step={0.5} value={alpha} onChange={(event) => setAlpha(Number(event.target.value))} /></label>
          <label>{t("uncertainty")}<input type="number" min={0} step={0.5} value={beta} onChange={(event) => setBeta(Number(event.target.value))} /></label>
          <label>{t("congestion")}<input type="number" min={0} step={0.5} value={gamma} onChange={(event) => setGamma(Number(event.target.value))} /></label>
          <label>K<input type="number" min={1} max={8} value={k} onChange={(event) => setK(Number(event.target.value))} /></label>
        </div>
        <p className="muted">{t("weightsNote")}</p>
        <button className="primary" type="submit" disabled={disabled}>{t("saveParams")}</button>
      </form>
      <div className="panel">
        <button
          type="button"
          onClick={() => {
            localStorage.setItem("rescue-grid-settings", JSON.stringify({ lang, speed, units, layers, theme, quality, view3d }));
            onRemember(t("savedSettings"));
          }}
        >
          {t("remember")}
        </button>
        {note && <p className="warn">{note}</p>}
      </div>
      <div className="panel">
        <h2>{t("future")}</h2>
        <ul className="list">
          <li>{t("futureFleet")}</li>
          <li>{t("futureHazard")}</li>
          <li>{t("futureStock")}</li>
          <li>{t("futureLive")}</li>
          <li>{t("futureSumo")}</li>
        </ul>
      </div>
    </section>
  );
}
