import type { MedicalView } from "./api";

export function HospitalStatus({
  medical,
  catalog,
}: {
  medical: MedicalView | null | undefined;
  catalog: Array<{ id: string; name: string; status: string; failure_mode: string; beds?: number }>;
}) {
  const rows = medical?.hospitals?.length ? medical.hospitals : catalog;
  return (
    <section className="stack">
      <h1>Hospital status</h1>
      <p className="warn">Named facilities where the catalog says so. Bed figures are published approximations or left blank. Not a live bed board and not operational capacity.</p>
      {!rows.length && <p className="muted">This exercise has no synthetic medical case. The Skopje schematic does.</p>}
      {!!rows.length && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr><th>Hospital</th><th>Type</th><th>Status</th><th>Specialties</th><th>Beds</th><th>Occupied</th><th>Utilization</th></tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const measured = row as {
                  beds?: number;
                  occupied?: number;
                  utilization?: number;
                  overload_risk?: string;
                  city?: string;
                  country?: string;
                  trauma_level?: string;
                  helicopter?: boolean;
                  specialties?: Array<string | { specialty: string }>;
                  ownership?: string;
                  beds_published?: boolean;
                  capacity_source?: string;
                };
                const bedsLabel = measured.beds_published === false ? "unpublished" : (measured.beds ?? "—");
                return (
                <tr key={row.id}>
                  <td title={measured.capacity_source || undefined}>
                    {row.name}
                    <div className="muted">{measured.beds_published === false ? "beds unpublished" : "approximate published capacity"}</div>
                  </td>
                  <td>{measured.ownership ?? "—"}</td>
                  <td><span className={`mark ${row.status === "closed" ? "physical" : row.status === "overloaded" ? "uncertain" : "known"}`}><i aria-hidden="true" />{row.status}</span></td>
                  <td>{(measured.specialties ?? []).map((item) => (typeof item === "string" ? item : item.specialty)).join(", ") || "—"}</td>
                  <td>{bedsLabel}</td>
                  <td>{measured.occupied ?? "—"}</td>
                  <td>{measured.utilization ?? "—"}</td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {medical?.validation && (
        <p className={medical.validation.valid ? "muted" : "error"}>
          {medical.validation.valid ? "Medical assignment satisfies the synthetic rules." : "Medical assignment was not accepted."}
        </p>
      )}
    </section>
  );
}

export function MedicalTransfers({ medical }: { medical: MedicalView | null | undefined }) {
  const rows = medical?.assignments ?? [];
  const moves = medical?.transfers ?? [];
  return (
    <section className="stack">
      <h1>Medical transfers</h1>
      <p>Routes are chosen after the evacuation plan, on the same reported closures. A diversion restarts from the origin.</p>
      {!medical && <p className="muted">Run a Skopje exercise to compute synthetic transfers.</p>}
      {!!rows.length && (
        <div className="table-scroll">
          <table>
            <thead><tr><th>Group</th><th>People</th><th>Hospital</th><th>Specialty</th><th>Diverted from</th><th>Why</th></tr></thead>
            <tbody>
              {rows.map((row) => (
                <tr key={`${row.group_id}-${row.hospital_id}`}>
                  <td>{row.group_id}</td>
                  <td>{row.count}</td>
                  <td>{row.hospital_id}{row.cross_border ? " · cross-border" : ""}</td>
                  <td>{row.matched_specialty || "—"}</td>
                  <td>{row.diverted_from ?? "—"}</td>
                  <td>{row.reason || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!!moves.length && (
        <ul className="list">
          {moves.map((row) => (
            <li key={row.id}>{row.suggestion ? "Suggestion" : "Diversion"}: {row.count} toward {row.to_hospital}. {row.reason}</li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function ResourceAlerts({ medical }: { medical: MedicalView | null | undefined }) {
  const alerts = medical?.alerts ?? [];
  return (
    <section className="stack">
      <h1>Resource alerts</h1>
      <p>Shortages are scenario stock levels. A suggestion is not a shipment and not a dispatch.</p>
      {medical?.overload_flags?.map((flag) => <p key={flag} className="warn">{flag}</p>)}
      {!alerts.length && <p className="muted">{medical ? "No synthetic stock is under its minimum." : "Run a Skopje exercise to evaluate stock."}</p>}
      {!!alerts.length && (
        <table>
          <thead><tr><th>Stock</th><th>Hospital</th><th>Kind</th><th>On hand</th><th>Minimum</th><th>Shortfall</th></tr></thead>
          <tbody>
            {alerts.map((row) => (
              <tr key={row.resource_id}>
                <td>{row.resource_id}</td>
                <td>{row.hospital_id}</td>
                <td>{row.kind}</td>
                <td>{row.on_hand}</td>
                <td>{row.minimum}</td>
                <td>{row.shortfall}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
