import { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getCities, getNightProfile, getNights } from "./api";
import type {
  City,
  NightProfile,
  NightSummary,
  NightsResponse,
  ProfileSeries,
  RangeId,
} from "./types";

const ranges: { id: RangeId; title: string; note: string }[] = [
  { id: "cold", title: "[-2, 0] °C", note: "границы до нуля" },
  { id: "target", title: "(0, 2] °C", note: "целевая группа ВКР" },
  { id: "warm", title: "(2, 6] °C", note: "тёплые границы" },
];

const colors = {
  center: "#cf4d4d",
  inside: "#d67a9d",
  outside: "#4b91bd",
};

const linePatterns = ["", "8 4", "2 3", "10 3 2 3", "5 3", "1 3", "8 2 2 2", "3 2", "12 4"];

function formatDay(value: string): string {
  const [year, month, day] = value.split("-").map(Number);
  return new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date(year, month - 1, day, 12));
}

function formatTemperature(value: number | null): string {
  return value === null ? "—" : `${value.toFixed(1).replace(".", ",")} °C`;
}

function eventLabel(night: NightSummary | NightProfile): string {
  if (night.event === null) return "Недостаточно данных";
  return night.event ? "Событие похолодания" : "Без события";
}

function SummaryCard({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone?: string;
}) {
  return (
    <div className="summary-card">
      <span className="summary-card__label">{label}</span>
      <strong className={tone ? `summary-card__value ${tone}` : "summary-card__value"}>
        {value}
      </strong>
    </div>
  );
}

function CustomTooltip({
  active,
  label,
  payload,
  series,
}: {
  active?: boolean;
  label?: string;
  payload?: { dataKey?: string | number; value?: number | null }[];
  series: ProfileSeries[];
}) {
  if (!active || !payload?.length) return null;
  const values = new Map(payload.map((item) => [String(item.dataKey), item.value]));
  return (
    <div className="chart-tooltip">
      <strong>{label}</strong>
      {series.map((line) => (
        <div className="chart-tooltip__row" key={line.cell}>
          <span
            className="chart-tooltip__dot"
            style={{ backgroundColor: colors[line.category] }}
          />
          <span>{line.cell} · {line.name} · {line.location}</span>
          <b>{formatTemperature(values.get(line.cell) ?? null)}</b>
        </div>
      ))}
    </div>
  );
}

function NightCard({
  night,
  profile,
}: {
  night: NightSummary;
  profile: NightProfile;
}) {
  const chartData = useMemo(
    () =>
      profile.series[0]?.points.map((point, index) => {
        const row: Record<string, string | number | null> = { time: point.time };
        for (const series of profile.series) {
          row[series.cell] = series.points[index]?.temperature ?? null;
        }
        return row;
      }) ?? [],
    [profile.series],
  );

  return (
    <article className="night-card">
      <div className="night-card__header">
        <div>
          <p className="eyebrow">Ночь · 1998</p>
          <h3>{formatDay(night.date)}</h3>
        </div>
        <span
          className={`event-badge ${
            night.event === true
              ? "event-badge--event"
              : night.event === false
                ? "event-badge--none"
                : "event-badge--unknown"
          }`}
        >
          <span className="event-badge__dot" />
          {eventLabel(night)}
        </span>
      </div>

      <div className="night-metrics">
        <div>
          <span>T в 21:00</span>
          <strong>{formatTemperature(night.t21)}</strong>
        </div>
        <div>
          <span>T в 08:00</span>
          <strong>{formatTemperature(night.t08)}</strong>
        </div>
        <div>
          <span>Граничный минимум q</span>
          <strong>{formatTemperature(night.q)}</strong>
        </div>
      </div>

      {!night.complete && (
        <p className="incomplete-note">
          Профиль неполный.{" "}
          {night.event === null
            ? "Событие не классифицируется."
            : "Событие рассчитано по полному ряду центральной ячейки."}
        </p>
      )}

      <div className="chart-wrap" role="img" aria-label={`Температурные профили за ${night.date}`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 10, right: 12, bottom: 4, left: 0 }}>
            <CartesianGrid stroke="#e9edf0" vertical={false} />
            <XAxis
              dataKey="time"
              tick={{ fill: "#82909a", fontSize: 11 }}
              tickLine={false}
              axisLine={{ stroke: "#dce3e7" }}
              interval={1}
            />
            <YAxis
              tick={{ fill: "#82909a", fontSize: 11 }}
              tickLine={false}
              axisLine={false}
              width={42}
              tickFormatter={(value: number) => `${value}°`}
            />
            <Tooltip
              content={<CustomTooltip series={profile.series} />}
              cursor={{ stroke: "#9daab1", strokeDasharray: "3 3" }}
            />
            <ReferenceLine y={0} stroke="#596b76" strokeDasharray="5 4" />
            {profile.series.map((series, index) => (
              <Line
                key={series.cell}
                type="linear"
                dataKey={series.cell}
                name={`${series.cell} · ${series.name}`}
                stroke={colors[series.category]}
                strokeWidth={series.cell === "C" ? 3 : 1.8}
                strokeDasharray={linePatterns[index]}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 0 }}
                connectNulls={false}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="chart-legend">
        {profile.series.map((series, index) => (
          <span className="legend-item" key={series.cell}>
            <i
              className="legend-item__line"
              style={{
                borderColor: colors[series.category],
                borderTopStyle: linePatterns[index] ? "dashed" : "solid",
              }}
            />
            <b>{series.cell}</b>
            <span>{series.name}</span>
          </span>
        ))}
      </div>
      <div className="chart-color-key">
        <span><i style={{ backgroundColor: colors.center }} />Красный — центральная ячейка</span>
        <span><i style={{ backgroundColor: colors.inside }} />Розовый — в городской черте</span>
        <span><i style={{ backgroundColor: colors.outside }} />Голубой — вне городской черты</span>
      </div>
    </article>
  );
}

export default function App() {
  const [cities, setCities] = useState<City[]>([]);
  const [cityId, setCityId] = useState("");
  const [month, setMonth] = useState(4);
  const [range, setRange] = useState<RangeId>("target");
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<NightsResponse | null>(null);
  const [profiles, setProfiles] = useState<Record<string, NightProfile>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getCities()
      .then((items) => {
        if (!active) return;
        setCities(items);
        setCityId((current) => current || items[0]?.id || "");
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "Не удалось загрузить города.");
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!cityId) return;
    let active = true;
    setLoading(true);
    setError("");
    getNights(cityId, month, range, page)
      .then(async (nights) => {
        const loadedProfiles = await Promise.all(
          nights.items.map((night) => getNightProfile(cityId, night.date)),
        );
        if (!active) return;
        setResult(nights);
        setProfiles(
          Object.fromEntries(loadedProfiles.map((profile) => [profile.date, profile])),
        );
      })
      .catch((cause: unknown) => {
        if (active) {
          setResult(null);
          setProfiles({});
          setError(cause instanceof Error ? cause.message : "Не удалось загрузить ночи.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [cityId, month, range, page]);

  const selectedCity = cities.find((city) => city.id === cityId);
  const selectedRange = ranges.find((item) => item.id === range);

  function updateFilter(update: () => void) {
    update();
    setPage(1);
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="Ночные профили ERA5-Land">
          <span className="brand-mark" aria-hidden="true">
            <i />
            <i />
            <i />
            <i />
          </span>
          <span className="brand-name">Профили <b>ERA5-Land</b></span>
        </a>
        <div className="topbar-note">
          <span className="live-dot" />
          Локальный исследовательский прототип
        </div>
      </header>

      <section className="hero">
        <div className="hero-copy">
          <p className="eyebrow hero-eyebrow">АНАЛИЗ НОЧНОГО ПОХОЛОДАНИЯ · 1998</p>
          <h1>Что происходит<br />между двумя измерениями?</h1>
          <p className="hero-description">
            Сравните температуру в начале и конце ночи с почасовым профилем
            ERA5-Land. Граничные значения не всегда показывают похолодание внутри.
          </p>
          <div className="hero-footnote">
            <span className="info-mark">i</span>
            Учебная демонстрация методики, не метеопрогноз
          </div>
        </div>
        <div className="hero-art" aria-hidden="true">
          <div className="art-moon" />
          <div className="art-grid">
            {Array.from({ length: 9 }, (_, index) => (
              <span className={index === 4 ? "art-cell art-cell--center" : "art-cell"} key={index} />
            ))}
          </div>
          <div className="art-curve">
            <svg viewBox="0 0 360 160" preserveAspectRatio="none">
              <path d="M4 35 C48 30 55 56 94 52 S143 83 178 112 S229 125 255 84 S304 78 356 44" />
              <path className="art-curve__second" d="M4 57 C55 60 65 78 105 75 S147 90 181 94 S227 101 257 73 S310 80 356 64" />
            </svg>
          </div>
          <span className="art-label art-label--top">ПОЧАСОВОЙ РЯД</span>
          <span className="art-label art-label--bottom">ВНУТРИ НОЧИ: &lt; 0 °C</span>
        </div>
      </section>

      <section className="workspace">
        <aside className="filters-panel">
          <div className="filters-panel__heading">
            <span className="section-index">01</span>
            <div>
              <p className="eyebrow">НАСТРОЙКИ</p>
              <h2>Параметры выборки</h2>
            </div>
          </div>

          <fieldset>
            <legend>Город</legend>
            <div className="city-options">
              {cities.map((city) => (
                <button
                  type="button"
                  className={city.id === cityId ? "city-option is-selected" : "city-option"}
                  onClick={() => updateFilter(() => setCityId(city.id))}
                  key={city.id}
                >
                  <span className="city-option__icon">{city.id === "Omsk" ? "О" : "К"}</span>
                  <span>{city.name}</span>
                  {city.id === cityId && <span className="city-option__check">✓</span>}
                </button>
              ))}
            </div>
          </fieldset>

          <fieldset>
            <legend>Месяц</legend>
            <div className="month-options">
              {[4, 5].map((value) => (
                <button
                  type="button"
                  className={month === value ? "month-option is-selected" : "month-option"}
                  onClick={() => updateFilter(() => setMonth(value))}
                  key={value}
                >
                  <span>{value === 4 ? "Апрель" : "Май"}</span>
                  <small>1998</small>
                </button>
              ))}
            </div>
          </fieldset>

          <fieldset>
            <legend>Граничный минимум q</legend>
            <p className="filter-hint">q = min(T в 21:00, T в 08:00)</p>
            <div className="range-options">
              {ranges.map((item) => (
                <button
                  type="button"
                  className={range === item.id ? "range-option is-selected" : "range-option"}
                  onClick={() => updateFilter(() => setRange(item.id))}
                  key={item.id}
                >
                  <span className="range-option__radio" />
                  <span className="range-option__body">
                    <b>{item.title}</b>
                    <small>{item.note}</small>
                  </span>
                  {item.id === "target" && <span className="target-tag">ВКР</span>}
                </button>
              ))}
            </div>
          </fieldset>

          <div className="filter-footnote">
            <span className="clock-icon">◷</span>
            Локальное время по историческим часовым поясам IANA
          </div>
        </aside>

        <section className="results-panel" aria-live="polite">
          <div className="results-heading">
            <div>
              <div className="section-title">
                <span className="section-index">02</span>
                <div>
                  <p className="eyebrow">РЕЗУЛЬТАТЫ</p>
                  <h2>{selectedCity?.name ?? "Загрузка…"}</h2>
                </div>
              </div>
              <p className="results-subtitle">
                {month === 4 ? "Апрель" : "Май"} 1998 · {selectedRange?.title} · локальная ночь 21:00–08:00
              </p>
            </div>
            <span className="result-count">
              {loading ? "Обновление…" : `${result?.total ?? 0} ночей`}
            </span>
          </div>

          {result && (
            <div className="summary-grid">
              <SummaryCard label="Подходят фильтру" value={result.total} />
              <SummaryCard label="Событие похолодания" value={result.summary.with_event} tone="tone-red" />
              <SummaryCard label="Без события" value={result.summary.without_event} tone="tone-green" />
              <SummaryCard label="Неполные профили" value={result.summary.incomplete} tone="tone-muted" />
              <SummaryCard label="Вне диапазонов" value={result.summary.outside_ranges} tone="tone-muted" />
              <SummaryCard label="Нет граничных данных" value={result.summary.unclassifiable} tone="tone-muted" />
            </div>
          )}

          {error && (
            <div className="state-message state-message--error" role="alert">
              <b>Не удалось загрузить данные</b>
              <span>{error}</span>
              <small>Проверь, что локальный API запущен и база данных создана.</small>
            </div>
          )}

          {!error && loading && (
            <div className="state-message">
              <span className="loading-spinner" />
              <span>Загружаем ночные профили…</span>
            </div>
          )}

          {!error && !loading && result?.total === 0 && (
            <div className="state-message">
              <span className="empty-icon">∅</span>
              <b>Подходящих полных ночей нет</b>
              <span>Измени город, месяц или диапазон граничной температуры.</span>
            </div>
          )}

          {!error && !loading && result && result.total > 0 && (
            <>
              <div className="cards-heading">
                <div>
                  <h3>Почасовые профили</h3>
                  <p>Каждая линия — отдельная ячейка ERA5-Land</p>
                </div>
                <span className="page-count">
                  Страница {page} из {result.pages}
                </span>
              </div>

              <div className="night-list">
                {result.items.map((night) => {
                  const profile = profiles[night.date];
                  return profile ? (
                    <NightCard key={night.date} night={night} profile={profile} />
                  ) : null;
                })}
              </div>

              <div className="pagination">
                <span>
                  Показаны {Math.min((page - 1) * result.page_size + 1, result.total)}–
                  {Math.min(page * result.page_size, result.total)} из {result.total}
                </span>
                <div className="pagination__buttons">
                  <button
                    type="button"
                    disabled={page <= 1 || loading}
                    onClick={() => setPage((value) => Math.max(1, value - 1))}
                  >
                    ← Назад
                  </button>
                  <button
                    type="button"
                    disabled={page >= result.pages || loading}
                    onClick={() => setPage((value) => Math.min(result.pages, value + 1))}
                  >
                    Далее →
                  </button>
                </div>
              </div>
            </>
          )}

          <footer className="results-footer">
            <span>ERA5-Land · 2 м температура воздуха · °C</span>
            <span>Ряд из 12 локальных часовых значений</span>
          </footer>
        </section>
      </section>

      <footer className="page-footer">
        <span>ДЕМОНСТРАЦИОННЫЙ ПРОТОТИП</span>
        <span>{selectedCity?.timezone ?? "IANA"} · UTC → локальное время</span>
      </footer>
    </main>
  );
}
