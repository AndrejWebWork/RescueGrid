import type { MedicalView } from "./api";
import type { Key, Params } from "./i18n";

type T = (key: Key, params?: Params) => string;

function ownershipLabel(value: string | undefined, t: T): string {
  if (value === "public") return t("ownPublic");
  if (value === "private") return t("ownPrivate");
  if (value === "state") return t("ownState");
  return value || "—";
}

function statusLabel(value: string, t: T): string {
  if (value === "open") return t("statusOpen");
  if (value === "closed") return t("statusClosed");
  if (value === "overloaded") return t("statusOverloaded");
  return value;
}

export function HospitalStatus({
  medical,
  catalog,
  t,
}: {
  medical: MedicalView | null | undefined;
  catalog: Array<{ id: string; name: string; status: string; failure_mode: string; beds?: number }>;
  t: T;
}) {
  const rows = medical?.hospitals?.length ? medical.hospitals : catalog;
  return (
    <section className="stack">
      <h1>{t("hospitals")}</h1>
      <p className="warn">{t("hospitalWarn")}</p>
      {!rows.length && <p className="muted">{t("noMedicalCase")}</p>}
      {!!rows.length && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{t("colHospital")}</th>
                <th>{t("colType")}</th>
                <th>{t("colStatus")}</th>
                <th>{t("colSpecialties")}</th>
                <th>{t("colBeds")}</th>
                <th>{t("colOccupied")}</th>
                <th>{t("colUtilization")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const measured = row as {
                  beds?: number;
                  occupied?: number;
                  utilization?: number;
                  city?: string;
                  country?: string;
                  trauma_level?: string;
                  helicopter?: boolean;
                  specialties?: Array<string | { specialty: string }>;
                  ownership?: string;
                  beds_published?: boolean;
                  capacity_source?: string;
                };
                const bedsLabel = measured.beds_published === false ? t("unpublished") : (measured.beds ?? "—");
                return (
                  <tr key={row.id}>
                    <td title={measured.capacity_source || undefined}>
                      {row.name}
                      <div className="muted">{measured.beds_published === false ? t("bedsUnpublished") : t("approxCapacity")}</div>
                    </td>
                    <td>{ownershipLabel(measured.ownership, t)}</td>
                    <td>
                      <span className={`mark ${row.status === "closed" ? "physical" : row.status === "overloaded" ? "uncertain" : "known"}`}>
                        <i aria-hidden="true" />
                        {statusLabel(row.status, t)}
                      </span>
                    </td>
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
        <p className={medical.validation.valid ? "muted" : "error"}>{medical.validation.valid ? t("medicalValid") : t("medicalInvalid")}</p>
      )}
    </section>
  );
}

export function MedicalTransfers({ medical, t }: { medical: MedicalView | null | undefined; t: T }) {
  const rows = medical?.assignments ?? [];
  const moves = medical?.transfers ?? [];
  return (
    <section className="stack">
      <h1>{t("transfers")}</h1>
      <p>{t("transfersLead")}</p>
      {!medical && <p className="muted">{t("runForTransfers")}</p>}
      {!!rows.length && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{t("colGroup")}</th>
                <th>{t("colPeople")}</th>
                <th>{t("colHospital")}</th>
                <th>{t("colSpecialty")}</th>
                <th>{t("colDiverted")}</th>
                <th>{t("colWhy")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={`${row.group_id}-${row.hospital_id}`}>
                  <td>{row.group_id}</td>
                  <td>{row.count}</td>
                  <td>
                    {row.hospital_id}
                    {row.cross_border ? ` · ${t("crossBorder")}` : ""}
                  </td>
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
            <li key={row.id}>
              {t("towardHospital", {
                kind: row.suggestion ? t("suggestion") : t("diversion"),
                count: row.count,
                hospital: row.to_hospital,
                reason: row.reason,
              })}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function ResourceAlerts({ medical, t }: { medical: MedicalView | null | undefined; t: T }) {
  const alerts = medical?.alerts ?? [];
  return (
    <section className="stack">
      <h1>{t("alerts")}</h1>
      <p>{t("alertsLead")}</p>
      {medical?.overload_flags?.map((flag) => (
        <p key={flag} className="warn">
          {flag}
        </p>
      ))}
      {!alerts.length && <p className="muted">{medical ? t("noStockShort") : t("runForStock")}</p>}
      {!!alerts.length && (
        <table>
          <thead>
            <tr>
              <th>{t("colStock")}</th>
              <th>{t("colHospital")}</th>
              <th>{t("colKind")}</th>
              <th>{t("colOnHand")}</th>
              <th>{t("colMinimum")}</th>
              <th>{t("colShortfall")}</th>
            </tr>
          </thead>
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
