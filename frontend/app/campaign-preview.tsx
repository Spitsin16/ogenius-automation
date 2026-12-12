"use client";

import { useState } from "react";

type PreviewSettings = {
  opening_title: string | null;
  opening_subtitle: string | null;
  opening_image_url: string | null;
  follow_prompt: string | null;
  follow_retry: string | null;
  direct_reply: string | null;
  direct_url: string | null;
  require_follow: boolean;
};

export function CampaignPreview({ settings }: { settings: PreviewSettings }) {
  const [started, setStarted] = useState(false);
  const [follows, setFollows] = useState(true);
  const [checked, setChecked] = useState<"missing" | "confirmed" | null>(null);
  const cover = settings.opening_image_url?.trim();
  const url = settings.direct_url?.trim();

  return (
    <section className="panel space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Предпросмотр Direct</h2>
          <p className="hint mt-1">Попробуйте кнопки. Сообщения остаются в предпросмотре.</p>
        </div>
        {started && <button className="secondary shrink-0" type="button" onClick={() => {
          setStarted(false);
          setChecked(null);
        }}>Сначала</button>}
      </div>
      {!settings.direct_reply?.trim() ? <p className="hint">Добавьте сообщение в редакторе, чтобы увидеть его здесь.</p> : (
        <>
          <div className="space-y-3 rounded-xl border border-slate-700/70 bg-slate-950/60 p-4">
            {settings.require_follow && (
              <>
                <div className="max-w-[90%] overflow-hidden rounded-xl border border-slate-700/80 bg-slate-800">
                  {cover?.startsWith("https://") && (
                    // The account owner supplies a remote cover for the Instagram card.
                    // eslint-disable-next-line @next/next/no-img-element
                    <img alt="Обложка материала" src={cover} referrerPolicy="no-referrer" className="max-h-44 w-full object-cover" />
                  )}
                  <div className="space-y-2 p-3">
                    <p className="break-words text-sm font-medium">{settings.opening_title?.trim() || "Хочешь получить материал от OGEnius?"}</p>
                    {settings.opening_subtitle && <p className="hint break-words">{settings.opening_subtitle}</p>}
                    <button className="secondary w-full" type="button" onClick={() => setStarted(true)}>Да</button>
                  </div>
                </div>
                {started && <span className="ml-auto block w-fit rounded-xl bg-sky-300 px-3 py-1.5 text-sm font-medium text-slate-950">Да</span>}
                {started && (
                  <div className="max-w-[90%] space-y-2 rounded-xl border border-slate-700/80 bg-slate-800 p-3">
                    <p className="whitespace-pre-wrap break-words text-sm">
                      {checked === "missing"
                        ? settings.follow_retry?.trim() || "Пока не вижу подписку. Подпишись и нажми «Готово» ещё раз."
                        : settings.follow_prompt?.trim() || "Подпишись на наш профиль и нажми «Готово», чтобы забрать материал."}
                    </p>
                    <button className="secondary w-full" type="button" onClick={() => setChecked(follows ? "confirmed" : "missing")}>Готово ✅</button>
                  </div>
                )}
              </>
            )}
            {(!settings.require_follow || checked === "confirmed") && (
              <div className="max-w-[90%] space-y-2 rounded-xl border border-slate-700/80 bg-slate-800 p-3">
                <p className="whitespace-pre-wrap break-words text-sm">{settings.direct_reply}</p>
                {url?.startsWith("https://") && settings.require_follow && (settings.direct_reply?.trim().length ?? 0) <= 640 && (
                  <a className="secondary block text-center" href={url} target="_blank" rel="noreferrer">Открыть материал</a>
                )}
                {url?.startsWith("https://") && (!settings.require_follow || (settings.direct_reply?.trim().length ?? 0) > 640) && (
                  <a className="break-all text-sm text-sky-300 underline" href={url} target="_blank" rel="noreferrer">{url}</a>
                )}
              </div>
            )}
          </div>
          {settings.require_follow && started && (
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={follows} onChange={(event) => setFollows(event.target.checked)} />
              Тестовый получатель подписан
            </label>
          )}
        </>
      )}
    </section>
  );
}
