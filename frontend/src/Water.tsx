import { useState } from "react";
import type { FeatureCollection } from "./api";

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
}) {
  const [name, setName] = useState("Temporary basin");
  const [lon, setLon] = useState("21.42");
  const [lat, setLat] = useState("41.95");
  const selected = sources.find((source) => source.id === selectedId) ?? null;
  const recommended = recommendations.some((row) => row.source_id === selectedId);
  const shown = recommendations.filter((row) => sources.some((source) => source.id === row.source_id));
  return (
    <div className="panel stack">
      <h2>Water sources for helicopters</h2>
      <p className="warn">Simulated status. Not a gauge reading and not clearance to scoop or to fly.</p>
      <div className="checks">
        <label>
          <input type="checkbox" checked={drought} onChange={(event) => setDrought(event.target.checked)} />
          Drought case (many points become low or dry)
        </label>
      </div>
      <div className="checks">
        {(
          [
            ["stateOnly", "State only"],
            ["privateOnly", "Private only"],
            ["largeOnly", "Large only"],
            ["availableOnly", "Available only"],
          ] as Array<[keyof WaterFilters, string]>
        ).map(([key, label]) => (
          <label key={key} className="check">
            <input
              type="checkbox"
              checked={filters[key]}
              onChange={(event) => setFilters({ ...filters, [key]: event.target.checked })}
            />
            {label}
          </label>
        ))}
      </div>
      {metrics && (
        <p className="muted">
          Within {metrics.radius_km} km of the simulated Vodno fire: {metrics.suitable_in_radius} suitable,{" "}
          {metrics.available_in_radius} available, mean suitable distance{" "}
          {metrics.mean_distance_km ?? "—"} km, nearest {metrics.nearest_suitable_km ?? "—"} km. The counts are for
          every suitable point. The list and the map follow the checkboxes.
        </p>
      )}
      <ul className="list">
        {shown.map((row) => (
          <li key={row.source_id}>
            <button type="button" onClick={() => onSelect(row.source_id)}>
              {row.name}
            </button>{" "}
            · {row.distance_km} km · {row.capacity_class} · {row.status}
          </li>
        ))}
      </ul>
      {selected && (
        <div>
          <h3>{selected.name}</h3>
          <p>
            {selected.type} · {selected.ownership} · {selected.capacity_class} · {selected.status}
            {selected.temporary ? " · operator point" : ""}
          </p>
          <p>{selected.access_notes}</p>
          <p className={selected.usable_for_helicopter && recommended ? "muted" : "warn"}>
            {selected.usable_for_helicopter
              ? recommended
                ? "Recommended for this simulated fire under the current filters of the model."
                : "Marked usable for a helicopter, but it is not in the current recommendation list."
              : "Not marked usable for a helicopter in this exercise."}
          </p>
          <p className="muted">{selected.note} Updated {selected.last_updated}. {selected.country}.</p>
        </div>
      )}
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          void onAdd({ name, lon: Number(lon), lat: Number(lat) });
        }}
      >
        <h3>Add a temporary point</h3>
        <label>
          Name
          <input value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <label>
          Longitude
          <input value={lon} onChange={(event) => setLon(event.target.value)} />
        </label>
        <label>
          Latitude
          <input value={lat} onChange={(event) => setLat(event.target.value)} />
        </label>
        <button type="submit" disabled={disabled}>Save simulated point</button>
      </form>
    </div>
  );
}
