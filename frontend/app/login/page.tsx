"use client";

import { useState, type FormEvent } from "react";
import Image from "next/image";

const basePath = process.env.NEXT_PUBLIC_BASE_PATH || "";

export default function LoginPage() {
  const [username, setUsername] = useState("ogenius");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const response = await fetch(`${basePath}/api/login`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      if (!response.ok) {
        setError(response.status === 401 ? "Неверный логин или пароль." : "Не удалось войти. Повтори попытку.");
        return;
      }
      window.location.assign(basePath || "/");
    } catch {
      setError("Нет связи с сервером. Повтори попытку.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden px-5 py-12">
      <div className="pointer-events-none absolute -left-32 top-[-12rem] size-[38rem] rounded-full bg-[#2f6dff]/12 blur-[110px]" />
      <div className="pointer-events-none absolute -right-36 bottom-[-18rem] size-[42rem] rounded-full bg-sky-400/10 blur-[120px]" />
      <div className="relative grid w-full max-w-[980px] overflow-hidden rounded-[32px] border border-white/10 bg-[#0d1b3a] shadow-[0_36px_110px_#0008] md:grid-cols-[1.05fr_0.95fr]">
        <section className="flex min-h-[310px] flex-col justify-between bg-[linear-gradient(145deg,#173e8b_0%,#124cba_58%,#2c6af7_100%)] p-8 sm:p-11">
          <div className="flex items-center gap-3">
            <Image src={`${basePath}/ogenius-mark.webp`} alt="OGEnius" width={48} height={48} unoptimized className="size-12 rounded-2xl" priority />
            <span className="text-lg font-bold tracking-tight">OGEnius</span>
          </div>
          <div>
            <p className="mb-5 text-xs font-semibold uppercase tracking-[0.2em] text-blue-100/70">Рабочее пространство</p>
            <h1 className="max-w-[360px] text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">Сценарии Instagram под контролем</h1>
            <p className="mt-5 max-w-[350px] text-sm leading-6 text-blue-50/75">Публикации, автоответы, сообщения в Direct и результаты работы — в одной панели команды.</p>
          </div>
          <p className="text-xs text-blue-100/60">OGEnius Automation</p>
        </section>
        <section className="flex flex-col justify-center px-7 py-10 sm:px-12 sm:py-14">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-sky-300">Доступ для команды</p>
          <h2 className="mt-3 text-3xl font-semibold tracking-tight">Вход в панель</h2>
          <p className="mt-3 text-sm leading-6 text-slate-400">Введи данные администратора, чтобы продолжить работу.</p>
          <form onSubmit={submit} className="mt-9 space-y-5">
            <label>Логин<input autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} /></label>
            <label>Пароль<input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Введи пароль" /></label>
            {error && <p role="alert" className="error">{error}</p>}
            <button type="submit" disabled={loading} className="primary mt-2 w-full py-3.5">{loading ? "Входим…" : "Войти в панель"}</button>
          </form>
          <p className="mt-8 text-xs leading-5 text-slate-500">Доступ к настройкам есть только у команды OGEnius.</p>
        </section>
      </div>
    </main>
  );
}
