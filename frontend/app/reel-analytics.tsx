"use client";

import { useEffect, useState } from "react";
import { api } from "./automation-api";

type Reel = { id: string; caption: string; permalink: string; type: string; timestamp: string };
type PublicationPage = { items: Reel[]; after: string | null };
type Activity = {
  matched: number;
  direct_accepted: number;
  follow_started: number;
  material_accepted: number;
  delivery_issues: number;
};
type SystemStatus = {
  last_comment_at: string | null;
  observed_at: string;
  runs_with_delivery_issues: number;
  runs_pending_over_five_minutes: number;
};
type HealthCheck = {
  checked_at: string;
  dependencies: Record<"postgres" | "redis", string>;
  meta_account_read: string;
  delivery: SystemStatus | null;
};
type Insights = { observed_at: string | null; metrics: Record<string, number>; detail: string | null };

const counters = [
  ["views", "Просмотры"], ["reach", "Охват"], ["likes", "Лайки"],
  ["comments", "Комментарии"], ["saved", "Сохранения"], ["shares", "Поделились"],
  ["ig_reels_avg_watch_time", "Среднее время просмотра"],
] as const;
const funnel = [
  ["matched", "Комментарий подошёл"], ["direct_accepted", "Meta приняла Direct"],
  ["follow_started", "Начали шаг подписки"], ["material_accepted", "Meta приняла материал"],
] as const;

const number = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });
const seconds = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 3 });
const dateTime = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" });

function date(value: string) {
  const parsed = new Date(value);
  return Number.isNaN(parsed.valueOf()) ? "—" : dateTime.format(parsed);
}

function metricValue(metric: string, value: number | undefined) {
  if (value === undefined) return "Нет данных";
  return metric === "ig_reels_avg_watch_time"
    ? `${seconds.format(value / 1000)} с` : number.format(value);
}

function rate(numerator: number | undefined, denominator: number | undefined, multiplier: number) {
  if (numerator === undefined || denominator === undefined || denominator <= 0) return undefined;
  return numerator / denominator * multiplier;
}

function usePoll<T>(path: string, milliseconds: number) {
  const [result, setResult] = useState<{ path: string; data?: T; error?: string }>();
  useEffect(() => {
    let active = true;
    let timer: number;
    async function refresh() {
      try {
        const data = await api<T>(path);
        if (active) setResult({ path, data });
      } catch (error) {
        if (active) setResult((previous) => ({
          path,
          data: previous?.path === path ? previous.data : undefined,
          error: error instanceof Error ? error.message : "Ошибка загрузки.",
        }));
      } finally {
        if (active) timer = window.setTimeout(refresh, milliseconds);
      }
    }
    void refresh();
    return () => { active = false; window.clearTimeout(timer); };
  }, [path, milliseconds]);
  return result?.path === path ? result : undefined;
}

function ReelDetails({ reel }: { reel: Reel }) {
  const [days, setDays] = useState(7);
  const activity = usePoll<Activity>(`analytics/${reel.id}/activity?days=${days}`, 5000);
  const insights = usePoll<Insights>(`analytics/${reel.id}/insights`, 60000);
  const data = insights?.data;
  const graphError = insights?.error || data?.detail;
  const activityData = activity?.data;
  const accepted = rate(activityData?.direct_accepted, activityData?.matched, 100);
  const served = rate(activityData?.material_accepted, activityData?.matched, 100);

  return (
    <div className="min-w-0 space-y-4">
      <section className="panel space-y-4">
        <h3 className="break-words text-lg font-semibold">{reel.caption || "Reels без подписи"}</h3>
        <div>
          <h4 className="font-semibold">Статистика Instagram</h4>
          <p className="hint mt-1">
            {data?.observed_at ? `Получено от Meta в ${date(data.observed_at)}. ` : ""}
            Instagram может обновлять цифры с задержкой.
          </p>
        </div>
        {graphError && <p className="error" role="status">{graphError}</p>}
        {!insights && <p className="hint">Запрашиваем статистику у Meta…</p>}
        <dl className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {counters.map(([metric, label]) => {
            const value = data?.metrics[metric];
            return (
              <div key={metric} className={metric === "views" ? "metric-card metric-card-featured" : "metric-card"}>
                <dt className="hint">{label}</dt>
                <dd className="mt-2 text-2xl font-semibold tracking-tight tabular-nums">
                  {metricValue(metric, value)}
                </dd>
                {metric === "ig_reels_avg_watch_time" && data?.observed_at && (value === 0 || value === undefined) &&
                  <p className="hint mt-1">{value === 0 ? "Meta вернула 0 мс." : "Meta не вернула эту метрику."}</p>}
              </div>
            );
          })}
        </dl>
      </section>

      <section className="panel space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h4 className="font-semibold">Воронка автоответов</h4>
          <label className="flex items-center gap-2 text-sm">
            Период
            <select className="rounded-lg border border-slate-700 bg-slate-950 p-2" value={days}
              onChange={(event) => setDays(Number(event.target.value))}>
              <option value={1}>24 часа</option><option value={7}>7 дней</option><option value={30}>30 дней</option>
            </select>
          </label>
        </div>
        <p className="hint">Считаем реальные запуски по комментариям. Один человек может запустить сценарий несколько раз.</p>
        {activity?.error && <p className="error" role="status">{activity.error}</p>}
        <dl className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {funnel.map(([key, title]) => (
            <div key={key} className="rounded-xl border border-blue-900 bg-slate-950/30 p-3">
              <dt className="hint">{title}</dt>
              <dd className="mt-1 text-xl font-semibold tabular-nums">{activity?.data ? number.format(activity.data[key]) : "—"}</dd>
            </div>
          ))}
        </dl>
        {activityData && (
          <dl className="grid gap-3 text-sm sm:grid-cols-3">
            <div><dt className="hint">Direct принят · от совпадений</dt><dd>{accepted === undefined ? "—" : `${number.format(accepted)}%`}</dd></div>
            <div><dt className="hint">Материал принят · от совпадений</dt><dd>{served === undefined ? "—" : `${number.format(served)}%`}</dd></div>
            <div><dt className="hint">Запусков с ошибкой отправки</dt><dd>{number.format(activityData.delivery_issues)}</dd></div>
          </dl>
        )}
      </section>
    </div>
  );
}

const comparisonMetrics = [
  ...counters,
  ["engagement_per_thousand", "Взаимодействия на 1 000 просмотров"],
  ["saved_per_thousand", "Сохранения на 1 000 просмотров"],
  ["shares_per_thousand", "Репосты на 1 000 просмотров"],
] as const;

function compareValue(metric: string, data?: Insights) {
  if (!data) return undefined;
  if (metric === "saved_per_thousand") return rate(data.metrics.saved, data.metrics.views, 1000);
  if (metric === "shares_per_thousand") return rate(data.metrics.shares, data.metrics.views, 1000);
  if (metric !== "engagement_per_thousand") return data.metrics[metric];
  const counts = ["likes", "comments", "saved", "shares"].map((key) => data.metrics[key]);
  if (counts.some((value) => value === undefined)) return undefined;
  return rate(counts.reduce((sum, value) => sum + value, 0), data.metrics.views, 1000);
}

function ReelComparison({ reels }: { reels: Reel[] }) {
  const [ids, setIds] = useState(() => reels.slice(0, 3).map((reel) => reel.id));
  const [metric, setMetric] = useState("views");
  const [rows, setRows] = useState<{ reel: Reel; data?: Insights; error?: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const max = Math.max(0, ...rows.map(({ data }) => compareValue(metric, data) ?? 0));

  async function compare() {
    setBusy(true);
    try {
      const chosen = reels.filter((reel) => ids.includes(reel.id));
      const results = [];
      // Run at most two Meta reads concurrently even for a four-Reel comparison.
      for (let index = 0; index < chosen.length; index += 2) {
        results.push(...await Promise.all(chosen.slice(index, index + 2).map(async (reel) => {
          try {
            const data = await api<Insights>(`analytics/${reel.id}/insights`);
            return { reel, data, error: data.detail ?? undefined };
          } catch (reason) {
            return { reel, error: reason instanceof Error ? reason.message : "Ошибка загрузки." };
          }
        })));
      }
      setRows(results);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel space-y-4">
      <h2 className="text-lg font-semibold">Сравнение Reels</h2>
      <p className="hint">Выбери от двух до четырёх роликов. Сравнение использует показатели за всё время.</p>
      <fieldset disabled={busy} className="max-h-44 space-y-2 overflow-auto">
        <legend className="sr-only">Ролики для сравнения</legend>
        {reels.map((reel) => {
          const checked = ids.includes(reel.id);
          return (
            <label key={reel.id} className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="shrink-0" checked={checked} disabled={!checked && ids.length >= 4}
                onChange={() => {
                  setIds((current) => checked ? current.filter((id) => id !== reel.id) : [...current, reel.id]);
                  setRows([]);
                }} />
              <span className="min-w-0 truncate">{reel.caption || "Reels без подписи"} · {date(reel.timestamp)}</span>
            </label>
          );
        })}
      </fieldset>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="secondary" disabled={busy || reels.filter((reel) => ids.includes(reel.id)).length < 2}
          onClick={() => void compare()}>{busy ? "Загрузка…" : rows.length ? "Обновить сравнение" : "Сравнить"}</button>
        <label className="flex items-center gap-2 text-sm">
          Метрика
          <select className="max-w-[17rem] rounded-lg border border-slate-700 bg-slate-950 p-2" value={metric}
            onChange={(event) => setMetric(event.target.value)}>
            {comparisonMetrics.map(([key, title]) => <option key={key} value={key}>{title}</option>)}
          </select>
        </label>
      </div>
      {rows.length > 0 && (
        <ul className="space-y-3" aria-label="График сравнения">
          {[...rows].sort((a, b) => (compareValue(metric, b.data) ?? -1) - (compareValue(metric, a.data) ?? -1))
            .map(({ reel, data, error }) => {
              const value = compareValue(metric, data);
              return (
                <li key={reel.id} className="space-y-1">
                  <div className="flex items-center justify-between gap-3 text-sm">
                    <span className="truncate">{reel.caption || "Reels без подписи"}</span>
                    <strong className="shrink-0 tabular-nums">{metricValue(metric, value)}</strong>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-sky-950" aria-hidden="true">
                    <div className="h-full rounded-full bg-sky-400" style={{ width: max > 0 ? `${(value ?? 0) / max * 100}%` : 0 }} />
                  </div>
                  {error ? <p className="error">{error}</p>
                    : data?.observed_at && <p className="hint">Данные получены {date(data.observed_at)}</p>}
                </li>
              );
            })}
        </ul>
      )}
    </section>
  );
}

function HealthReport({ title, check }: { title: string; check: HealthCheck }) {
  return (
    <div className="rounded-xl border border-blue-900 p-3" aria-live="polite">
      <p className="hint mb-2">{title} · {date(check.checked_at)}</p>
      <dl className="grid gap-2 text-sm sm:grid-cols-4">
        {([
          ["PostgreSQL", check.dependencies.postgres],
          ["Redis", check.dependencies.redis],
          ["Чтение аккаунта Meta", check.meta_account_read],
          ["Очередь и отправки", check.delivery === null ? "unknown"
            : check.delivery.runs_pending_over_five_minutes || check.delivery.runs_with_delivery_issues >= 3
              ? "unavailable" : "ok"],
        ] as const).map(([label, code]) => (
          <div key={label}>
            <dt className="hint">{label}</dt>
            <dd className={code === "ok" ? "text-emerald-300" : "text-amber-300"}>
              {code === "ok" ? "В норме" : code === "unknown" ? "Нет данных" : "Требует внимания"}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export function ReelAnalytics() {
  const [reels, setReels] = useState<Reel[]>([]);
  const [after, setAfter] = useState<string | null>(null);
  const [selected, setSelected] = useState<string>();
  const [comparing, setComparing] = useState(false);
  const [query, setQuery] = useState("");
  const [showHealth, setShowHealth] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const system = usePoll<SystemStatus>("system-status", 15000);
  const automatic = usePoll<{ check: HealthCheck | null }>("last-automatic-check", 15000);
  const [check, setCheck] = useState<HealthCheck>();
  const [checking, setChecking] = useState(false);
  const [checkError, setCheckError] = useState("");

  async function checkNow() {
    setChecking(true);
    setCheckError("");
    try {
      setCheck(await api<HealthCheck>("check-status"));
      setShowHealth(true);
    } catch (reason) {
      setCheckError(reason instanceof Error ? reason.message : "Не удалось выполнить проверку.");
    } finally {
      setChecking(false);
    }
  }

  async function load(cursor?: string) {
    setBusy(true);
    setError("");
    try {
      const suffix = cursor ? `?after=${encodeURIComponent(cursor)}` : "";
      const result = await api<PublicationPage>(`publications${suffix}`);
      const page = result.items.filter((item) => item.type === "reel");
      setReels((previous) => [...new Map(
        [...(cursor ? previous : []), ...page].map((item) => [item.id, item]),
      ).values()]);
      setSelected((previous) => cursor ? previous ?? page[0]?.id
        : page.find((item) => item.id === previous)?.id ?? page[0]?.id);
      setAfter(result.after);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось загрузить публикации.");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { void load(); }, []);

  const reel = reels.find((item) => item.id === selected);
  const filter = query.trim().toLocaleLowerCase("ru");
  const visible = reels.filter((item) => !filter || item.caption.toLocaleLowerCase("ru").includes(filter) || item.id.includes(filter));
  const status = system?.data;
  const lastCheck = automatic?.data?.check;
  const warning = !!system?.error || !!automatic?.error || !!lastCheck && (
    lastCheck.meta_account_read !== "ok" ||
    Object.values(lastCheck.dependencies).some((value) => value !== "ok") ||
    lastCheck.delivery === null ||
    (status?.runs_with_delivery_issues ?? 0) >= 3 ||
    (status?.runs_pending_over_five_minutes ?? 0) > 0
  );
  return (
    <div className="space-y-5">
      <section className="analytics-hero">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">Аналитика Reels</h2>
            <p className="hint mt-1">Посмотри результат ролика или сравни несколько публикаций.</p>
          </div>
          <button type="button" className="primary" aria-expanded={comparing}
            onClick={() => setComparing(!comparing)}>{comparing ? "Скрыть сравнение" : "Сравнить Reels"}</button>
        </div>
      </section>
      <section className="panel !space-y-3 !py-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h2 className="font-semibold">Состояние сервиса</h2>
            <span className={warning ? "text-sm text-amber-300" : lastCheck ? "text-sm text-emerald-300" : "hint"}>
              {warning ? "Требует внимания" : lastCheck ? "Проверки в норме" : "Ждём проверку"}
            </span>
            {lastCheck && <time className="hint" dateTime={lastCheck.checked_at}>{date(lastCheck.checked_at)}</time>}
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="secondary" disabled={checking} onClick={() => void checkNow()}>
              {checking ? "Проверяем…" : "Проверить сейчас"}
            </button>
            <button type="button" className="secondary" aria-expanded={showHealth}
              onClick={() => setShowHealth(!showHealth)}>{showHealth ? "Скрыть детали" : "Подробнее"}</button>
          </div>
        </div>
        {showHealth && <>
        {system?.error && <p className="error" role="status">{system.error}</p>}
        {checkError && <p className="error" role="status">{checkError}</p>}
        {automatic?.error && <p className="error" role="status">{automatic.error}</p>}
        {automatic?.data?.check
          ? <HealthReport title="Автоматическая проверка" check={automatic.data.check} />
          : <p className="hint">Автопроверка запускается на сервере раз в 30 минут. Ждём первый результат.</p>}
        {check && <HealthReport title="Ручная проверка" check={check} />}
        <dl className="grid gap-3 text-sm sm:grid-cols-3">
          <div><dt className="hint">Последний комментарий в журнале</dt><dd>{status?.last_comment_at ? date(status.last_comment_at) : "—"}</dd></div>
          <div><dt className="hint">Запуски с ошибкой за час</dt><dd>{status?.runs_with_delivery_issues ?? "—"}</dd></div>
          <div><dt className="hint">Запуски за час в обработке дольше 5 минут</dt><dd>{status?.runs_pending_over_five_minutes ?? "—"}</dd></div>
        </dl>
        </>}
      </section>
      {comparing && <ReelComparison reels={reels} />}
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(230px,1fr)_minmax(0,2.4fr)]">
        <section className="panel min-w-0 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">Reels</h2>
            <button type="button" className="secondary" disabled={busy} onClick={() => void load()}>Обновить список</button>
          </div>
          {reels.length > 0 && <input type="search" aria-label="Поиск Reels по загруженным публикациям"
            placeholder="Найти ролик" value={query} onChange={(event) => setQuery(event.target.value)} />}
          {error && <p className="error" role="alert">{error}</p>}
          {filter && !visible.length && <p className="hint">Среди загруженных роликов совпадений нет.</p>}
          {busy && !reels.length && <p className="hint">Загружаем публикации…</p>}
          {!busy && !error && !reels.length && <p className="hint">На этой странице списка нет Reels.</p>}
          <ul className="max-h-[55vh] space-y-2 overflow-auto">
            {visible.map((item) => (
              <li key={item.id}>
                <button className="scenario-row" type="button" aria-pressed={selected === item.id}
                  onClick={() => setSelected(item.id)}>
                  <span className="min-w-0">
                    <span className="block truncate">{item.caption || "Reels без подписи"}</span>
                    <span className="hint block">{date(item.timestamp)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {after && <button className="secondary" type="button" disabled={busy} onClick={() => void load(after)}>Загрузить ещё</button>}
        </section>
        {reel && <ReelDetails key={reel.id} reel={reel} />}
      </div>
    </div>
  );
}
