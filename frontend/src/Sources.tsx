import type { Lang } from "./i18n";
import { formatNumber, translate, type Key, type Params } from "./i18n";

type SourceRow = {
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
};

type Age = {
  city_total?: number;
  municipalities?: Record<string, { name_en: string; name_mk: string; total: number; bands: Record<string, number> }>;
};

export function SourcesPanel({
  lang,
  sources,
  age,
  buildings,
  weather,
}: {
  lang: Lang;
  sources: SourceRow[];
  age: Age;
  buildings?: { count?: number; label?: string };
  weather?: { current?: Record<string, unknown>; attribution?: string };
}) {
  const t = (key: Key, params?: Params) => translate(lang, key, params);
  const municipalities = Object.values(age.municipalities ?? {});
  return (
    <section className="stack sources-page">
      <header>
        <h1>{t("sources")}</h1>
        <p className="muted">{t("sourcesLead")}</p>
      </header>
      <div className="panel">
        <table className="sources-table">
          <thead>
            <tr>
              <th>{t("sourceName")}</th>
              <th>{t("sourceLicense")}</th>
              <th>{t("sourceRetrieved")}</th>
              <th>{t("sourceCount")}</th>
              <th>{t("sourceKind")}</th>
              <th>{t("sourceHash")}</th>
            </tr>
          </thead>
          <tbody>
            {sources.map((row) => (
              <tr key={row.id}>
                <td>
                  <strong>{lang === "mk" ? row.title_mk : row.title_en}</strong>
                  <div className="muted">{row.source}</div>
                  {row.url ? (
                    <a href={row.url} target="_blank" rel="noreferrer">
                      {t("sourceUrl")}
                    </a>
                  ) : null}
                  <p className="muted">{lang === "mk" ? row.note_mk : row.note_en}</p>
                </td>
                <td>{row.license || "—"}</td>
                <td>{row.retrieved_at || "—"}</td>
                <td>{row.feature_count}</td>
                <td>
                  {row.kind} · {row.status}
                </td>
                <td className="mono">{row.sha256 ? `${row.sha256.slice(0, 12)}…` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {municipalities.length ? (
        <article className="panel">
          <h2>{t("ageBands")}</h2>
          <p className="muted">{t("makstatLine", { n: formatNumber(lang, age.city_total ?? 0) })}</p>
          <table className="sources-table compact">
            <thead>
              <tr>
                <th>{t("municipality")}</th>
                <th>{t("ageBand014")}</th>
                <th>{t("ageBand1564")}</th>
                <th>{t("ageBand65")}</th>
                <th>{t("colTotal")}</th>
              </tr>
            </thead>
            <tbody>
              {municipalities.map((row) => {
                const child = (row.bands["0-4"] ?? 0) + (row.bands["5-9"] ?? 0) + (row.bands["10-14"] ?? 0);
                const working = Object.entries(row.bands)
                  .filter(([key]) => !["0-4", "5-9", "10-14", "65-69", "70-74", "75-79", "80-84", "85+"].includes(key))
                  .reduce((sum, [, n]) => sum + n, 0);
                const older =
                  (row.bands["65-69"] ?? 0) +
                  (row.bands["70-74"] ?? 0) +
                  (row.bands["75-79"] ?? 0) +
                  (row.bands["80-84"] ?? 0) +
                  (row.bands["85+"] ?? 0);
                return (
                  <tr key={row.name_en}>
                    <td>{lang === "mk" ? row.name_mk : row.name_en}</td>
                    <td>{formatNumber(lang, child)}</td>
                    <td>{formatNumber(lang, working)}</td>
                    <td>{formatNumber(lang, older)}</td>
                    <td>{formatNumber(lang, row.total)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </article>
      ) : null}
      {buildings?.count ? (
        <p className="muted">
          {t("osmBuildingsLine", { n: formatNumber(lang, buildings.count) })} {buildings.label}
        </p>
      ) : null}
      {weather?.current ? (
        <p className="muted">
          {t("weatherCache")}: {t("weatherLine", {
            temp: String(weather.current.temperature_2m ?? "—"),
            wind: String(weather.current.wind_speed_10m ?? "—"),
            attribution: String(weather.attribution ?? ""),
          })}
        </p>
      ) : null}
    </section>
  );
}
