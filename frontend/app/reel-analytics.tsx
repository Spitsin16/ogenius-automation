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
const dateTime = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" });

function date(value: string) {
  const parsed = new Date(value);
  return Number.isNaN(parsed.valueOf()) ? "—" : dateTime.format(parsed);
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
              <div key={metric} className="rounded-xl border border-blue-900 bg-slate-950/30 p-3">
                <dt className="hint">{label}</dt>
                <dd className="mt-1 text-xl font-semibold tabular-nums">
                  {value === undefined ? "—" : metric === "ig_reels_avg_watch_time"
                    ? `${number.format(value / 1000)} с` : number.format(value)}
                </dd>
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
        {activity?.data && <p className="hint">Запусков с ошибкой отправки: {number.format(activity.data.delivery_issues)}</p>}
      </section>
    </div>
  );
}

export function ReelAnalytics() {
  const [reels, setReels] = useState<Reel[]>([]);
  const [after, setAfter] = useState<string | null>(null);
  const [selected, setSelected] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const system = usePoll<SystemStatus>("system-status", 15000);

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
  const status = system?.data;
  return (
    <div className="space-y-5">
      <section className="panel space-y-3">
        <h2 className="text-xl font-semibold">Состояние сервиса</h2>
        {system?.error && <p className="error" role="status">{system.error}</p>}
        <dl className="grid gap-3 text-sm sm:grid-cols-3">
          <div><dt className="hint">Последний комментарий в журнале</dt><dd>{status?.last_comment_at ? date(status.last_comment_at) : "—"}</dd></div>
          <div><dt className="hint">Запуски с ошибкой за час</dt><dd>{status?.runs_with_delivery_issues ?? "—"}</dd></div>
          <div><dt className="hint">Запуски за час в обработке дольше 5 минут</dt><dd>{status?.runs_pending_over_five_minutes ?? "—"}</dd></div>
        </dl>
      </section>
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(230px,1fr)_minmax(0,2.4fr)]">
        <section className="panel min-w-0 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">Reels</h2>
            <button type="button" className="secondary" disabled={busy} onClick={() => void load()}>Обновить список</button>
          </div>
          {error && <p className="error" role="alert">{error}</p>}
          {busy && !reels.length && <p className="hint">Загружаем публикации…</p>}
          {!busy && !error && !reels.length && <p className="hint">На этой странице списка нет Reels.</p>}
          <ul className="max-h-[55vh] space-y-2 overflow-auto">
            {reels.map((item) => (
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
