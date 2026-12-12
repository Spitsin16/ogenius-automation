"use client";

import { useState } from "react";

type Publication = {
  id: string;
  caption: string;
  permalink: string;
  type: "post" | "reel";
  timestamp: string;
};

export function PublicationPicker({ selected, onChange, mediaType }: {
  selected: string[];
  onChange: (ids: string[]) => void;
  mediaType: "any" | "post" | "reel";
}) {
  const [items, setItems] = useState<Publication[]>([]);
  const [after, setAfter] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const displayed = items.filter((item) => mediaType === "any" || item.type === mediaType);

  async function load(cursor?: string) {
    setBusy(true);
    setError("");
    try {
      const query = cursor ? `?${new URLSearchParams({ after: cursor })}` : "";
      const response = await fetch(`${process.env.NEXT_PUBLIC_BASE_PATH || ""}/api/automation/publications${query}`);
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Instagram недоступен.");
      setItems((current) => cursor
        ? [...current, ...result.items.filter((item: Publication) => !current.some((row) => row.id === item.id))]
        : result.items);
      setAfter(result.after);
      setLoaded(true);
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-lg border border-slate-700/70 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold">Публикации Instagram · выбрано {selected.length}</p>
        <button type="button" className="secondary" disabled={busy} onClick={() => load()}>
          {busy ? "Загрузка…" : loaded ? "Обновить список" : "Выбрать публикацию"}
        </button>
      </div>
      {loaded && displayed.length === 0 && <p className="hint mt-2">Публикаций выбранного типа на этой странице нет.</p>}
      <div className="mt-2 max-h-56 divide-y divide-slate-700/50 overflow-auto">
        {displayed.map((item) => (
          <div className="flex items-center gap-3 py-2" key={item.id}>
            <label className="flex min-w-0 flex-1 items-center gap-2">
              <input type="checkbox" checked={selected.includes(item.id)} onChange={(event) => {
                onChange(event.target.checked ? [...selected, item.id] : selected.filter((id) => id !== item.id));
              }} />
              <span className="line-clamp-2">
                {item.type === "reel" ? "Reel" : "Пост"} · {item.caption || item.timestamp.slice(0, 10) || item.id}
              </span>
            </label>
            {/^(https:\/\/)(www\.)?instagram\.com\//i.test(item.permalink) &&
              <a className="shrink-0 text-xs text-sky-300" href={item.permalink} target="_blank" rel="noreferrer">Открыть</a>}
          </div>
        ))}
      </div>
      {after && <button className="secondary mt-2" type="button" disabled={busy} onClick={() => load(after)}>Загрузить ещё</button>}
      {error && <p className="error mt-2" role="alert">{error}</p>}
    </div>
  );
}
