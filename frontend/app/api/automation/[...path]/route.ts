type Context = { params: Promise<{ path: string[] }> };

async function proxy(request: Request, { params }: Context) {
  const subpath = (await params).path.join("/");
  const method = request.method;
  const monitor = subpath === "monitor-status" && method === "GET";
  const allowed =
    monitor ||
    (subpath === "scenarios" && ["GET", "POST"].includes(method)) ||
    (/^scenarios\/\d+$/.test(subpath) && ["PUT", "DELETE"].includes(method)) ||
    (subpath === "simulate" && method === "POST") ||
    (subpath === "assets" && method === "POST") ||
    (["runs", "publications", "delivery-mode", "system-status", "check-status", "last-automatic-check"].includes(subpath) && method === "GET") ||
    (/^analytics\/\d{1,32}\/(activity|insights)$/.test(subpath) && method === "GET");
  if (!allowed) {
    return Response.json({ detail: "Маршрут недоступен." }, { status: 404 });
  }

  const writesJson = method === "POST" || method === "PUT";
  const requestUrl = new URL(request.url);
  const origin = request.headers.get("origin");
  const host = request.headers.get("host") ?? requestUrl.host;
  if (method !== "GET" && origin && origin !== `${requestUrl.protocol}//${host}`) {
    return Response.json({ detail: "Запрос с другого сайта." }, { status: 403 });
  }
  const isImage = subpath === "assets" && method === "POST";
  if (writesJson && !isImage && request.headers.get("content-type")?.split(";")[0] !== "application/json") {
    return Response.json({ detail: "Ожидается JSON." }, { status: 415 });
  }
  if (isImage && (!request.headers.get("content-type")?.startsWith("image/") || Number(request.headers.get("content-length") ?? 0) > 5 * 1024 * 1024)) {
    return Response.json({ detail: "Выберите изображение JPEG, PNG или WebP до 5 МБ." }, { status: 413 });
  }

  const apiUrl = process.env.INTERNAL_API_URL ?? "http://127.0.0.1:8000";
  const target = new URL(`/api/automation/${subpath}${requestUrl.search}`, apiUrl);
  try {
    const response = await fetch(target, {
      method,
      headers: writesJson ? { "Content-Type": request.headers.get("content-type") ?? "application/json" } : monitor ? { Authorization: request.headers.get("authorization") ?? "" } : undefined,
      body: isImage ? await request.arrayBuffer() : writesJson ? await request.text() : undefined,
      signal: AbortSignal.timeout(8000),
      cache: "no-store",
    });
    if (response.status === 204) return new Response(null, { status: 204 });
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  } catch {
    return Response.json({ detail: "API недоступен. Проверьте запуск сервисов." }, { status: 503 });
  }
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as DELETE };
