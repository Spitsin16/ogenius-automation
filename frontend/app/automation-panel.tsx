"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import Image from "next/image";
import { CampaignPreview } from "./campaign-preview";
import { PublicationPicker } from "./publication-picker";
import { api } from "./automation-api";
import { ReelAnalytics } from "./reel-analytics";

type MediaType = "any" | "post" | "reel";
type MatchMode = "word" | "exact" | "contains";
type Scenario = {
  id: number;
  name: string;
  enabled: boolean;
  priority: number;
  media_type: MediaType;
  media_ids: string[];
  match_mode: MatchMode;
  keywords: string[];
  public_reply: string | null;
  direct_reply: string | null;
  direct_url: string | null;
  live_enabled: boolean;
  require_follow: boolean;
  follow_prompt: string | null;
  follow_retry: string | null;
  opening_title: string | null;
  opening_subtitle: string | null;
  opening_image_url: string | null;
  direct_card_buttons: boolean;
};
type Draft = Omit<Scenario, "id" | "media_ids" | "keywords"> & {
  keywords: string;
  media_ids: string;
};
type Run = {
  id: number;
  event_key: string;
  source: "instagram_mock" | "instagram_webhook";
  comment: string;
  media_type: Exclude<MediaType, "any">;
  media_id: string | null;
  scenario_name: string | null;
  keyword: string | null;
  actions: {
    type: "public_reply" | "private_reply" | "follow_prompt" | "follow_material";
    message: string;
    status?: keyof typeof actionStatuses;
    error?: string | null;
    button_title?: string | null;
    subtitle?: string | null;
  }[];
  created_at: string;
  duplicate: boolean;
};

const emptyDraft: Draft = {
  name: "",
  enabled: true,
  priority: 100,
  media_type: "any",
  media_ids: "",
  match_mode: "word",
  keywords: "",
  public_reply: "",
  direct_reply: "",
  direct_url: "",
  live_enabled: false,
  require_follow: false,
  follow_prompt: "",
  follow_retry: "",
  opening_title: "",
  opening_subtitle: "",
  opening_image_url: "",
  direct_card_buttons: false,
};
const mediaLabels = { any: "Посты и Reels", post: "Пост", reel: "Reel" };

const actionLabels = {
  public_reply: "Публичный ответ",
  private_reply: "Первое сообщение в Direct",
  follow_prompt: "Просьба подписаться",
  follow_material: "Материал после проверки подписки",
};
const actionStatuses = {
  preview: "Предпросмотр",
  queued: "В очереди",
  sending: "Отправляется",
  sent: "Отправлено",
  failed: "Ошибка Meta",
  unknown: "Meta не подтвердила отправку",
  waiting: "Ждём ответ и подписку",
  skipped: "Пропущено",
};

const editorSteps = ["Публикация", "Сообщения", "Проверка и запуск"];

function validateStep(draft: Draft, step: number) {
  if (step === 0) {
    if (!draft.name.trim()) return "Укажите название сценария.";
    if (!splitList(draft.keywords).length) return "Введите хотя бы одно ключевое слово.";
    if (!Number.isInteger(draft.priority) || draft.priority < 0 || draft.priority > 9999) {
      return "В дополнительных условиях задайте приоритет от 0 до 9999.";
    }
  }
  if (step === 1) {
    if (!draft.public_reply?.trim() && !draft.direct_reply?.trim()) {
      return "Добавьте хотя бы один ответ под постом или в Direct.";
    }
    if ((draft.require_follow || draft.direct_url?.trim()) && !draft.direct_reply?.trim()) {
      return "Добавьте текст сообщения с материалом.";
    }
    if (draft.require_follow && draft.direct_card_buttons) {
      if (!draft.direct_url?.trim()) return "Добавьте ссылку, чтобы показать кнопку «Открыть материал».";
      if ([draft.direct_reply, draft.follow_prompt, draft.follow_retry].some((text) => (text?.trim().length ?? 0) > 640)) {
        return "Сократите сообщения со встроенными кнопками до 640 символов.";
      }
    }
    for (const [label, value] of [["Ссылка на материал", draft.direct_url], ["Ссылка на обложку", draft.opening_image_url]] as const) {
      if (!value?.trim()) continue;
      try {
        const url = new URL(value.trim());
        if (url.protocol === "https:" && !url.username && !url.password) continue;
      } catch {
        // Use the same error for incomplete and unsupported URLs.
      }
      return `${label} должна начинаться с https://.`;
    }
    if (draft.direct_url?.trim() && (draft.direct_reply?.trim().length ?? 0) + 2 + draft.direct_url.trim().length > 1000) {
      return "Сократите сообщение: текст со ссылкой должен быть не длиннее 1000 символов.";
    }
  }
  if (step === 2 && draft.live_enabled && !splitList(draft.media_ids).length) {
    return "Для реальной отправки выберите публикацию на первом шаге.";
  }
  return "";
}

function splitList(value: string) {
  return [...new Set(value.split(/[,\n]/).map((part) => part.trim()).filter(Boolean))];
}

function RunResult({ run }: { run: Run }) {
  return (
    <div className="space-y-3">
      <p className="text-sm font-semibold">
        {run.duplicate ? "Дубликат · показан предыдущий результат" : run.scenario_name ?? "Совпадений нет"}
      </p>
      {run.keyword && <p className="text-sm text-slate-400">Ключевое слово · {run.keyword}</p>}
      {run.actions.map((action) => (
        <div key={action.type} className="rounded-lg border border-slate-700/70 bg-slate-950/40 p-3">
          <p className="mb-1 text-xs font-medium text-sky-300">
            {actionLabels[action.type]} · {actionStatuses[action.status ?? "preview"]}
          </p>
          <p className="whitespace-pre-wrap break-words text-sm text-slate-200">{action.message}</p>
          {action.subtitle && <p className="hint mt-1">{action.subtitle}</p>}
          {action.button_title && <p className="hint mt-1">Кнопка «{action.button_title}»</p>}
          {action.error && <p className="mt-1 text-xs text-rose-300">{action.error}</p>}
        </div>
      ))}
    </div>
  );
}

export function AutomationPanel() {
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [runFilter, setRunFilter] = useState<"all" | "instagram_webhook" | "issues">("all");
  const [liveMode, setLiveMode] = useState(false);
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [editing, setEditing] = useState<number | null>(null);
  const [step, setStep] = useState(0);
  const [page, setPage] = useState<"editor" | "runs" | "analytics">("analytics");
  const [initializing, setInitializing] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [previewImage, setPreviewImage] = useState<string | null>(null);
  const [coverError, setCoverError] = useState("");
  const [simulating, setSimulating] = useState(false);
  const [editorError, setEditorError] = useState("");
  const [simulatorError, setSimulatorError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [notice, setNotice] = useState("");
  const [eventKey, setEventKey] = useState("");
  const [comment, setComment] = useState("");
  const [mediaType, setMediaType] = useState<"post" | "reel">("reel");
  const [mediaId, setMediaId] = useState("");
  const [result, setResult] = useState<Run | null>(null);

  useEffect(() => () => {
    if (previewImage?.startsWith("blob:")) URL.revokeObjectURL(previewImage);
  }, [previewImage]);

  useEffect(() => {
    let active = true;
    Promise.all([api<Scenario[]>("scenarios"), api<Run[]>("runs"), api<{enabled: boolean}>("delivery-mode")])
      .then(([rules, history, mode]) => {
        if (active) {
          setScenarios(rules);
          setRuns(history);
          setLiveMode(mode.enabled);
        }
      })
      .catch((error: Error) => { if (active) setLoadError(error.message); })
      .finally(() => { if (active) setInitializing(false); });
    const timer = window.setInterval(() => {
      api<Run[]>("runs").then((history) => { if (active) setRuns(history); }).catch(() => {});
    }, 5000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  function update<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  function edit(scenario?: Scenario) {
    setPreviewImage(null);
    setCoverError("");
    setPage("editor");
    setStep(0);
    setEditing(scenario?.id ?? null);
    if (!scenario) {
      setDraft(emptyDraft);
    } else {
      const { id: _id, ...fields } = scenario;
      setDraft({
        ...fields,
        keywords: scenario.keywords.join(", "),
        media_ids: scenario.media_ids.join(", "),
      });
    }
    setEditorError("");
    setNotice("");
  }

  async function uploadImage(file: File | undefined) {
    if (!file || uploadingImage) return;
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type) || !file.size || file.size > 5 * 1024 * 1024) {
      setCoverError("Выберите непустое изображение JPEG, PNG или WebP до 5 МБ.");
      return;
    }
    setUploadingImage(true);
    setCoverError("");
    setNotice("");
    setPreviewImage(URL.createObjectURL(file));
    try {
      const response = await fetch(`${process.env.NEXT_PUBLIC_BASE_PATH || ""}/api/automation/assets`, {
        method: "POST",
        headers: { "Content-Type": file.type },
        body: file,
        signal: AbortSignal.timeout(20000),
      });
      const result = await response.json().catch(() => null);
      if (!response.ok || typeof result?.url !== "string") {
        throw new Error(typeof result?.detail === "string" ? result.detail : `Не удалось загрузить фото (HTTP ${response.status}).`);
      }
      const url = new URL(result.url);
      if (url.protocol !== "https:" || url.username || url.password) throw new Error("Сервер вернул недоступную ссылку на фото.");
      const photo = document.createElement("img");
      photo.referrerPolicy = "no-referrer";
      photo.src = url.href;
      let timeout: ReturnType<typeof setTimeout> | undefined;
      try {
        await Promise.race([
          photo.decode(),
          new Promise<never>((_, reject) => {
            timeout = setTimeout(() => reject(new Error("Фото недоступно по публичной ссылке.")), 8000);
          }),
        ]);
      } catch {
        throw new Error("Файл загрузился, но фото не открывается по публичной ссылке. Проверьте адрес хранилища.");
      } finally {
        clearTimeout(timeout);
      }
      update("opening_image_url", url.href);
      setPreviewImage(null);
      setNotice("Обложка готова. Сохраните сценарий.");
    } catch (reason) {
      setPreviewImage(null);
      setCoverError(reason instanceof Error ? reason.message : "Не удалось загрузить фото.");
    } finally {
      setUploadingImage(false);
    }
  }

  function goToStep(next: number) {
    setNotice("");
    setEditorError("");
    for (let index = step; index < next; index++) {
      const error = validateStep(draft, index);
      if (error) {
        setStep(index);
        setEditorError(error);
        return;
      }
    }
    setStep(next);
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (step < editorSteps.length - 1) {
      goToStep(step + 1);
      return;
    }
    for (let index = 0; index < editorSteps.length; index++) {
      const error = validateStep(draft, index);
      if (error) {
        setStep(index);
        setEditorError(error);
        return;
      }
    }
    setSaving(true);
    setEditorError("");
    setNotice("");
    try {
      const payload = {
        ...draft,
        keywords: splitList(draft.keywords),
        media_ids: splitList(draft.media_ids),
        public_reply: draft.public_reply?.trim() || null,
        direct_reply: draft.direct_reply?.trim() || null,
        direct_url: draft.direct_url?.trim() || null,
        follow_prompt: draft.follow_prompt?.trim() || null,
        follow_retry: draft.follow_retry?.trim() || null,
        opening_title: draft.opening_title?.trim() || null,
        opening_subtitle: draft.opening_subtitle?.trim() || null,
        opening_image_url: draft.opening_image_url?.trim() || null,
      };
      const scenario = await api<Scenario>(
        editing === null ? "scenarios" : `scenarios/${editing}`,
        editing === null ? "POST" : "PUT",
        payload,
      );
      setScenarios((current) =>
        [...current.filter((item) => item.id !== scenario.id), scenario]
          .sort((a, b) => a.priority - b.priority || a.id - b.id),
      );
      edit(scenario);
      setStep(editorSteps.length - 1);
      setNotice("Сценарий сохранён.");
    } catch (error) {
      setEditorError((error as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    if (editing === null || !window.confirm("Удалить сценарий? Записи о запусках сохранятся.")) return;
    setSaving(true);
    setEditorError("");
    setNotice("");
    try {
      await api<void>(`scenarios/${editing}`, "DELETE");
      setScenarios((current) => current.filter((item) => item.id !== editing));
      edit();
      setNotice("Сценарий удалён.");
    } catch (error) {
      setEditorError((error as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function test(event: FormEvent) {
    event.preventDefault();
    setSimulating(true);
    setSimulatorError("");
    try {
      const run = await api<Run>("simulate", "POST", {
        event_key: eventKey.trim() || crypto.randomUUID(),
        comment,
        media_type: mediaType,
        media_id: mediaId.trim() || null,
      });
      setResult(run);
      setRuns((current) => run.duplicate ? current : [run, ...current.filter((item) => item.id !== run.id)].slice(0, 50));
    } catch (error) {
      setResult(null);
      setSimulatorError((error as Error).message);
    } finally {
      setSimulating(false);
    }
  }

  const visibleRuns = runs.filter((run) => {
    if (runFilter === "instagram_webhook") return run.source === "instagram_webhook";
    if (runFilter === "issues") return run.actions.some((action) =>
      !!action.error || action.status === "failed" || action.status === "unknown");
    return true;
  });
  const selectedIds = splitList(draft.media_ids);
  const draftKeywords = splitList(draft.keywords);
  const currentLabel = editing === null ? "Новый сценарий" : draft.name.trim() || "Сценарий";

  async function logout() {
    await fetch(`${process.env.NEXT_PUBLIC_BASE_PATH || ""}/api/logout`, { method: "POST" });
    window.location.assign(`${process.env.NEXT_PUBLIC_BASE_PATH || ""}/login`);
  }

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-10 border-b border-blue-900/70 bg-[#07142e]/95 backdrop-blur-xl">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-x-5 gap-y-3 px-4 py-3 lg:px-8">
          <div className="flex items-center gap-3.5">
            <Image src={`${process.env.NEXT_PUBLIC_BASE_PATH || ""}/ogenius-mark.webp`} alt="OGEnius" width={48} height={48} unoptimized className="size-12 rounded-2xl" priority />
            <div>
              <p className="text-xs font-bold tracking-[0.12em] text-sky-300">OGEnius Automation</p>
              <h1 className="text-lg font-semibold tracking-tight sm:text-xl">Автоответы в Instagram</h1>
            </div>
          </div>
          <div className="flex min-w-0 flex-wrap items-center gap-3">
            <nav aria-label="Разделы панели" className="order-last flex w-full flex-wrap gap-1 rounded-xl border border-blue-900/70 bg-[#0a1935] p-1 sm:order-none sm:w-auto">
              <button type="button" className="workspace-tab" aria-current={page === "analytics" ? "page" : undefined} onClick={() => setPage("analytics")}>Аналитика</button>
              <button type="button" className="workspace-tab" aria-current={page === "editor" ? "page" : undefined} onClick={() => setPage("editor")}>Сценарии</button>
              <button type="button" className="workspace-tab" aria-current={page === "runs" ? "page" : undefined} onClick={() => setPage("runs")}>Журнал запусков</button>
            </nav>
            <span className={liveMode ? "rounded-full border border-emerald-400/30 bg-emerald-400/10 px-3 py-1.5 text-xs font-semibold text-emerald-200" : "rounded-full border border-sky-400/30 bg-sky-400/10 px-3 py-1.5 text-xs font-semibold text-sky-200"}>{liveMode ? "● Отправка включена" : "● Тестовый режим"}</span>
            <button type="button" className="secondary" onClick={logout}>Выйти</button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1560px] px-5 py-7 lg:px-8 lg:py-9">
        {loadError && <p role="alert" className="mb-5 text-rose-300">{loadError} Обновите страницу для повторной загрузки.</p>}
        {page === "analytics" ? <ReelAnalytics /> : page === "editor" ? (
          <div className="grid items-start gap-5 md:grid-cols-[minmax(0,1.35fr)_minmax(280px,1fr)] xl:grid-cols-[240px_minmax(0,1.35fr)_minmax(300px,0.9fr)]">
            <aside className="panel space-y-4 md:col-span-2 xl:col-span-1">
              <div className="flex flex-wrap items-center justify-between gap-2 xl:block xl:space-y-3">
                <h2 className="text-base font-semibold">Сценарии</h2>
                <button type="button" className="secondary xl:w-full" disabled={saving || uploadingImage} onClick={() => edit()}>Новый сценарий</button>
              </div>
            {initializing && <p className="hint">Загрузка…</p>}
            {scenarios.length > 0 && (
              <ul className="max-h-[65vh] space-y-2 overflow-auto">
                {scenarios.map((scenario) => (
                  <li key={scenario.id}>
                    <button type="button" disabled={saving || uploadingImage} aria-pressed={editing === scenario.id}
                      className="scenario-row" onClick={() => edit(scenario)}>
                      <span className="min-w-0">
                        <span className="block truncate font-medium">{scenario.name}</span>
                        <span className="block truncate text-xs text-slate-400">{mediaLabels[scenario.media_type]} · {scenario.keywords.join(", ")}</span>
                      </span>
                      <span className={scenario.enabled ? "shrink-0 text-xs text-emerald-300" : "shrink-0 text-xs text-slate-400"}>
                        {scenario.enabled ? "Активен" : "Выключен"}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
            </aside>
            <section className="panel min-w-0 space-y-5">
              <div>
                <h2 className="break-words text-xl font-semibold">{currentLabel}</h2>
                <nav aria-label="Шаги настройки" className="mt-4 grid grid-cols-3 gap-1">
                  {editorSteps.map((label, index) => (
                    <button
                      key={label} type="button" className="editor-step"
                      aria-current={index === step ? "step" : undefined}
                      disabled={saving || uploadingImage || initializing || !!loadError}
                      onClick={() => goToStep(index)}
                    >{label}</button>
                  ))}
                </nav>
              </div>
              <form noValidate onSubmit={save} className="space-y-4">
                <fieldset disabled={saving || uploadingImage || initializing || !!loadError} className="space-y-4">
                <section hidden={step !== 0} className="space-y-4">
                  <h3 className="text-base font-semibold">Выберите пост и ключевое слово</h3>
                  <label>Название сценария<input required maxLength={100} value={draft.name} onChange={(e) => update("name", e.target.value)} placeholder="100 слов для ОГЭ" /></label>
                  <PublicationPicker
                    selected={splitList(draft.media_ids)}
                    onChange={(ids) => update("media_ids", ids.join(", "))}
                    mediaType={draft.media_type}
                  />
                  <label>Ключевые слова<input required value={draft.keywords} onChange={(e) => update("keywords", e.target.value)} placeholder="слова, словарь" /></label>
                  <p className="hint">Перечислите слова или фразы через запятую.</p>
                  <details className="space-y-3 rounded-lg border border-slate-700/70 p-3">
                    <summary className="cursor-pointer text-sm font-medium">Дополнительные условия</summary>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <label>Тип публикации<select value={draft.media_type} onChange={(e) => update("media_type", e.target.value as MediaType)}>
                        <option value="any">Все посты и Reels</option><option value="post">Только посты</option><option value="reel">Только Reels</option>
                      </select></label>
                      <label>Приоритет<input type="number" required min={0} max={9999} value={Number.isNaN(draft.priority) ? "" : draft.priority} onChange={(e) => update("priority", e.target.valueAsNumber)} /></label>
                    </div>
                    <p className="hint">При нескольких совпадениях срабатывает правило с меньшим числом.</p>
                    <label>ID публикаций<input value={draft.media_ids} onChange={(e) => update("media_ids", e.target.value)} placeholder="Через запятую" /></label>
                    <label>Условие совпадения<select value={draft.match_mode} onChange={(e) => update("match_mode", e.target.value as MatchMode)}>
                      <option value="word">Целое слово или фраза</option><option value="exact">Весь комментарий</option><option value="contains">Вхождение в текст</option>
                    </select></label>
                  </details>
                </section>
                <section hidden={step !== 1} className="space-y-4">
                  <h3 className="text-base font-semibold">Настройте сообщения</h3>
                  <label>Ответ под комментарием <span className="hint">(по желанию)</span><textarea rows={2} maxLength={1000} value={draft.public_reply ?? ""} onChange={(e) => update("public_reply", e.target.value)} placeholder="Проверь Direct, мы отправили сообщение!" /></label>
                  <label>Сообщение с материалом<textarea rows={3} maxLength={1000} value={draft.direct_reply ?? ""} onChange={(e) => update("direct_reply", e.target.value)} placeholder="Забирай 100 слов для ОГЭ 👇" /></label>
                  <label>Ссылка на PDF или страницу <span className="hint">(по желанию)</span><input type="url" maxLength={2048} value={draft.direct_url ?? ""} onChange={(e) => update("direct_url", e.target.value)} placeholder="https://…" /></label>
                  <label className="flex items-center gap-2"><input type="checkbox" checked={draft.require_follow} onChange={(e) => update("require_follow", e.target.checked)} />Выдавать материал после проверки подписки</label>
                  {draft.require_follow && (
                    <div className="space-y-3 rounded-lg border border-slate-700/70 p-3">
                      <label>Как расположить кнопки
                        <select value={draft.direct_card_buttons ? "card" : "quick"} onChange={(e) => update("direct_card_buttons", e.target.value === "card")}>
                          <option value="quick">Быстрые ответы под сообщением</option>
                          <option value="card">Карточки с кнопками внутри</option>
                        </select>
                      </label>
                      <label>Заголовок карточки с кнопкой «Да»<input maxLength={80} value={draft.opening_title ?? ""} onChange={(e) => update("opening_title", e.target.value)} placeholder="Хочешь получить 100 слов для ОГЭ?" /></label>
                      <label>Подзаголовок <span className="hint">(по желанию)</span><input maxLength={80} value={draft.opening_subtitle ?? ""} onChange={(e) => update("opening_subtitle", e.target.value)} placeholder="Бесплатный PDF от OGEnius" /></label>
                      <div className="cover-editor">
                        <div className="aspect-square max-w-28 overflow-hidden rounded-xl border border-blue-900 bg-[#14284d]">
                          {(previewImage || draft.opening_image_url?.startsWith("https://")) && (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img className="size-full object-contain" src={previewImage || draft.opening_image_url || undefined}
                              alt="Обложка в Direct" referrerPolicy="no-referrer"
                              onError={() => { if (!uploadingImage) setCoverError("Не удалось открыть фото по этой ссылке."); }} />
                          )}
                        </div>
                        <div className="min-w-0 space-y-2">
                          <p className="font-semibold">Фото в Direct</p>
                          <p className="hint">{draft.direct_card_buttons ? "Будет видно в первом сообщении." : "Будет отправлено после нажатия «Да»."}</p>
                          <div className="flex flex-wrap gap-2">
                            <label className="secondary inline-flex cursor-pointer">
                              {uploadingImage ? "Загрузка…" : draft.opening_image_url ? "Заменить фото" : "Выбрать фото"}
                              <input className="sr-only" type="file" accept="image/jpeg,image/png,image/webp" disabled={uploadingImage}
                                onChange={(e) => { void uploadImage(e.target.files?.[0]); e.target.value = ""; }} />
                            </label>
                            {draft.opening_image_url && <button className="secondary" type="button" onClick={() => {
                              update("opening_image_url", ""); setPreviewImage(null); setCoverError("");
                            }}>Убрать</button>}
                          </div>
                          <p className="hint">JPEG, PNG или WebP до 5 МБ</p>
                          <details><summary className="cursor-pointer text-sm text-sky-300">Использовать ссылку</summary>
                            <input type="url" aria-label="HTTPS-ссылка на фото" maxLength={2048} value={draft.opening_image_url ?? ""}
                              onChange={(e) => { update("opening_image_url", e.target.value); setPreviewImage(null); setCoverError(""); }}
                              placeholder="https://…/cover.jpg" />
                          </details>
                          {coverError && <p className="error" role="alert">{coverError}</p>}
                        </div>
                      </div>
                      <label>Просьба подписаться с кнопкой «Готово»
                        <textarea rows={2} maxLength={850} value={draft.follow_prompt ?? ""} onChange={(e) => update("follow_prompt", e.target.value)} placeholder="Подпишись на наш профиль и нажми «Готово», чтобы забрать материал." />
                      </label>
                      <label>Если подписка ещё не подтверждена
                        <textarea rows={2} maxLength={1000} value={draft.follow_retry ?? ""} onChange={(e) => update("follow_retry", e.target.value)} placeholder="Пока не вижу подписку. Подпишись и нажми «Готово» ещё раз." />
                      </label>
                    </div>
                  )}
                </section>
                <section hidden={step !== 2} className="space-y-4">
                  <h3 className="text-base font-semibold">Проверьте перед сохранением</h3>
                  <dl className="space-y-2 rounded-xl border border-slate-700/70 bg-slate-950/50 p-4 text-sm">
                    <div className="flex flex-wrap justify-between gap-2"><dt className="text-slate-400">Публикации</dt><dd>{selectedIds.length ? `Выбрано ${selectedIds.length}` : "Без ограничения в тесте"}</dd></div>
                    <div className="flex flex-wrap justify-between gap-2"><dt className="text-slate-400">Ключевые слова</dt><dd className="break-all">{draftKeywords.join(", ")}</dd></div>
                    <div className="flex flex-wrap justify-between gap-2"><dt className="text-slate-400">Direct</dt><dd>{draft.direct_reply?.trim() ? draft.require_follow ? "Материал после подписки" : "Материал сразу" : "Выключен"}</dd></div>
                  </dl>
                  <label className="flex items-center gap-2"><input type="checkbox" checked={draft.enabled} onChange={(e) => update("enabled", e.target.checked)} />Сценарий активен</label>
                  <label className="flex items-center gap-2"><input type="checkbox" checked={draft.live_enabled} onChange={(e) => update("live_enabled", e.target.checked)} />Отправлять реальные ответы для этого сценария</label>
                </section>
                <div className="flex flex-wrap justify-between gap-3 border-t border-slate-700/60 pt-4">
                  {step > 0 && <button className="secondary" type="button" onClick={() => goToStep(step - 1)}>Назад</button>}
                  <button className="primary ml-auto" type="submit">{step < editorSteps.length - 1 ? "Дальше" : saving ? "Сохранение…" : "Сохранить сценарий"}</button>
                </div>
              </fieldset>
              {editorError && <p className="error" role="alert">{editorError}</p>}
              {notice && <p role="status" className="text-sm text-emerald-300">{notice}</p>}
            </form>
            {editing !== null && step === 2 && (
              <button className="text-sm text-rose-300 hover:underline" type="button" disabled={saving} onClick={remove}>Удалить сценарий</button>
            )}
            </section>
            <div className="min-w-0">
              <CampaignPreview key={editing ?? "new"} settings={{ ...draft, opening_image_url: previewImage || draft.opening_image_url }} />
            </div>
          </div>
        ) : (
          <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
            <section className="panel space-y-4">
              <div>
                <h2 className="text-lg font-semibold">Тест комментария</h2>
                <p className="hint mt-1">Ручной тест записывается в журнал без отправки.</p>
              </div>
              <form onSubmit={test} className="space-y-4">
                <label>Комментарий<textarea required rows={2} maxLength={2200} value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Можно план?" /></label>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label>Тип публикации<select value={mediaType} onChange={(e) => setMediaType(e.target.value as "post" | "reel")}><option value="reel">Reel</option><option value="post">Пост</option></select></label>
                  <label>ID публикации<input maxLength={255} value={mediaId} onChange={(e) => setMediaId(e.target.value)} placeholder="По желанию" /></label>
                </div>
                <label>ID события<input maxLength={255} value={eventKey} onChange={(e) => setEventKey(e.target.value)} placeholder="Автоматически, если оставить пустым" /></label>
                <button className="primary" type="submit" disabled={simulating || initializing}>{simulating ? "Проверка…" : "Проверить комментарий"}</button>
              </form>
              {simulatorError && <p className="error" role="alert">{simulatorError}</p>}
              {result && <div role="status" className="border-t border-slate-700/70 pt-4"><RunResult run={result} /></div>}
            </section>
            <section className="panel space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-lg font-semibold">Журнал запусков</h2>
                <select className="!m-0 !w-auto" aria-label="Фильтр журнала" value={runFilter}
                  onChange={(event) => setRunFilter(event.target.value as typeof runFilter)}>
                  <option value="all">Все запуски</option>
                  <option value="instagram_webhook">Из Instagram</option>
                  <option value="issues">Только с ошибками</option>
                </select>
              </div>
              {visibleRuns.length === 0 && !initializing && <p className="hint">
                {runs.length ? "Запусков по этому фильтру нет." : "Здесь появятся реальные и тестовые запуски."}
              </p>}
              <ul className="max-h-[65vh] space-y-2 overflow-auto">
                {visibleRuns.map((run) => (
                  <li key={run.id}>
                    <details className="rounded-lg border border-slate-700/70 p-3">
                      <summary className="cursor-pointer break-words text-sm">
                        {run.comment}
                        <span className="mt-1 block text-xs text-slate-400">
                          {run.source === "instagram_webhook" ? "Из Instagram" : "Ручной тест"} · {run.scenario_name ?? "Совпадений нет"} · {mediaLabels[run.media_type]} · {new Date(run.created_at).toLocaleString("ru-RU")}
                        </span>
                      </summary>
                      <div className="mt-3 space-y-2">
                        <p className="hint break-all">ID события · {run.event_key}</p>
                        {run.media_id && <p className="hint break-all">ID публикации · {run.media_id}</p>}
                        <RunResult run={run} />
                      </div>
                    </details>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
