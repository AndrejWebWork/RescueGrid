import { useState } from "react";
import type { FeatureCollection } from "./api";
import { formatNumber, type Key, type Lang, type Params } from "./i18n";

type T = (key: Key, params?: Params) => string;

export type WaterSource = {
  id: string;
  name: string;
  lon: number;
  lat: number;
  type: string;
  ownership: string;
  usable_for_helicopter: boolean;
  capacity_class: string;
  access_notes: string;
  status: string;
  last_updated: string;
  country: string;
  temporary: boolean;
  note: string;
};

export type WaterFilters = {
  stateOnly: boolean;
  privateOnly: boolean;
  largeOnly: boolean;
  availableOnly: boolean;
};

export const OPEN_FILTERS: WaterFilters = {
  stateOnly: false,
  privateOnly: false,
  largeOnly: false,
  availableOnly: false,
};

type Recommendation = {
  source_id: string;
  name: string;
  distance_km: number;
  status: string;
  capacity_class: string;
  reason: string;
};

type Metrics = {
  radius_km: number;
  available_in_radius: number;
  suitable_in_radius: number;
  mean_distance_km: number | null;
  nearest_suitable_km: number | null;
  dry_or_unusable: number;
};

export function keepSource(source: WaterSource, filters: WaterFilters): boolean {
  if (filters.stateOnly && source.ownership !== "state") return false;
  if (filters.privateOnly && source.ownership !== "private") return false;
  if (filters.largeOnly && source.capacity_class !== "large") return false;
  if (filters.availableOnly && source.status !== "available") return false;
  return true;
}

export function waterGeojson(sources: WaterSource[]): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: sources.map((source) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [source.lon, source.lat] },
      properties: {
        id: source.id,
        kind: "water",
        name: source.name,
        status: source.status,
        usable_for_helicopter: source.usable_for_helicopter,
      },
    })),
  };
}

function waterStatus(value: string, t: T): string {
  if (value === "available") return t("available");
  if (value === "low") return t("waterLow");
  if (value === "dry") return t("waterDry");
  return value;
}

function waterOwner(value: string, t: T): string {
  if (value === "state") return t("ownState");
  if (value === "private") return t("ownPrivate");
  if (value === "public") return t("ownPublic");
  return value;
}

export function WaterPanel({
  sources,
  filters,
  setFilters,
  drought,
  setDrought,
  recommendations,
  metrics,
  selectedId,
  onSelect,
  disabled,
  onAdd,
  t,
  lang,
}: {
  sources: WaterSource[];
  filters: WaterFilters;
  setFilters: (filters: WaterFilters) => void;
  drought: boolean;
  setDrought: (value: boolean) => void;
  recommendations: Recommendation[];
  metrics: Metrics | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
  disabled: boolean;
  onAdd: (draft: { name: string; lon: number; lat: number }) => Promise<void>;
  t: T;
  lang: Lang;
}) {
  const [name, setName] = useState("");
  const [lon, setLon] = useState("21.42");
  const [lat, setLat] = useState("41.95");
  const selected = sources.find((source) => source.id === selectedId) ?? null;
  const recommended = recommendations.some((row) => row.source_id === selectedId);
  const shown = recommendations.filter((row) => sources.some((source) => source.id === row.source_id));
  return (
    <div className="panel stack">
      <h2>{t("waterTitle")}</h2>
      <p className="warn">{t("waterWarn")}</p>
      <div className="checks">
        <label>
          <input type="checkbox" checked={drought} onChange={(event) => setDrought(event.target.checked)} />
          {t("droughtCase")}
        </label>
      </div>
      <div className="checks">
        {(
          [
            ["stateOnly", "filterState"],
            ["privateOnly", "filterPrivate"],
            ["largeOnly", "filterLarge"],
            ["availableOnly", "filterAvailable"],
          ] as Array<[keyof WaterFilters, Key]>
        ).map(([key, label]) => (
          <label key={key} className="check">
            <input
              type="checkbox"
              checked={filters[key]}
              onChange={(event) => setFilters({ ...filters, [key]: event.target.checked })}
            />
            {t(label)}
          </label>
        ))}
      </div>
      {metrics && (
        <p className="muted">
          {t("waterMetrics", {
            km: formatNumber(lang, metrics.radius_km),
            suitable: formatNumber(lang, metrics.suitable_in_radius),
            available: formatNumber(lang, metrics.available_in_radius),
            mean: metrics.mean_distance_km ?? "—",
            nearest: metrics.nearest_suitable_km ?? "—",
          })}
        </p>
      )}
      <ul className="list">
        {shown.map((row) => (
          <li key={row.source_id}>
            <button type="button" onClick={() => onSelect(row.source_id)}>
              {row.name}
            </button>{" "}
            · {row.distance_km} km · {row.capacity_class} · {waterStatus(row.status, t)}
          </li>
        ))}
      </ul>
      {selected && (
        <div>
          <h3>{selected.name}</h3>
          <p>
            {selected.type} · {waterOwner(selected.ownership, t)} · {selected.capacity_class} · {waterStatus(selected.status, t)}
            {selected.temporary ? ` · ${t("operatorPoint")}` : ""}
          </p>
          <p>{selected.access_notes}</p>
          <p className={selected.usable_for_helicopter && recommended ? "muted" : "warn"}>
            {selected.usable_for_helicopter
              ? recommended
                ? t("waterRecommended")
                : t("waterUsable")
              : t("waterNotHeli")}
          </p>
          <p className="muted">{selected.note} {t("waterUpdated", { when: selected.last_updated, country: selected.country })}</p>
        </div>
      )}
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          void onAdd({ name: name || t("tempBasin"), lon: Number(lon), lat: Number(lat) });
        }}
      >
        <h3>{t("addTempPoint")}</h3>
        <label>
          {t("colName")}
          <input value={name || t("tempBasin")} onChange={(event) => setName(event.target.value)} />
        </label>
        <label>
          {t("longitude")}
          <input value={lon} onChange={(event) => setLon(event.target.value)} />
        </label>
        <label>
          {t("latitude")}
          <input value={lat} onChange={(event) => setLat(event.target.value)} />
        </label>
        <button type="submit" disabled={disabled}>{t("savePoint")}</button>
      </form>
    </div>
  );
}
