export async function api<T>(path: string, method = "GET", data?: object): Promise<T> {
  const response = await fetch(`${process.env.NEXT_PUBLIC_BASE_PATH || ""}/api/automation/${path}`, {
    method,
    headers: data ? { "Content-Type": "application/json" } : undefined,
    body: data ? JSON.stringify(data) : undefined,
  });
  if (response.status === 401) {
    window.location.assign(`${process.env.NEXT_PUBLIC_BASE_PATH || ""}/login`);
    throw new Error("Сессия истекла. Войди снова.");
  }
  if (response.status === 204) return undefined as T;
  const body = await response.json();
  if (!response.ok) {
    const detail = body.detail;
    if (Array.isArray(detail)) {
      throw new Error(detail.map((item) => {
        const field = item.loc.slice(1).join(".");
        return field ? `${field} · ${item.msg}` : item.msg.replace(/^Value error, /, "");
      }).join("\n"));
    }
    throw new Error(typeof detail === "string" ? detail : `Ошибка API (${response.status})`);
  }
  return body;
}
