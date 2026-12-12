import { createHash, timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";
import { createSession, SESSION_COOKIE } from "../../../lib/session";

function equal(left: string, right: string) {
  return timingSafeEqual(createHash("sha256").update(left).digest(), createHash("sha256").update(right).digest());
}

export async function POST(request: NextRequest) {
  const host = request.headers.get("host");
  const origin = request.headers.get("origin");
  let originHost = "";
  try { originHost = origin ? new URL(origin).host : ""; } catch { /* Invalid origin. */ }
  if (!host || !originHost || originHost !== host || request.headers.get("content-type")?.split(";")[0] !== "application/json") {
    return NextResponse.json({ detail: "Недопустимый запрос." }, { status: 403 });
  }
  if (Number(request.headers.get("content-length") || 0) > 2048) return new NextResponse(null, { status: 413 });
  let credentials: { username?: unknown; password?: unknown };
  try {
    const body = await request.text();
    if (body.length > 2048) return new NextResponse(null, { status: 413 });
    credentials = JSON.parse(body);
  } catch {
    return NextResponse.json({ detail: "Недопустимый запрос." }, { status: 400 });
  }
  const configured = process.env.OGENIUS_ADMIN_PASSWORD;
  if (!configured || !credentials || typeof credentials.username !== "string" || typeof credentials.password !== "string"
    || !equal(credentials.username, "ogenius") || !equal(credentials.password, configured)) {
    return NextResponse.json({ detail: "Неверный логин или пароль." }, { status: 401, headers: { "Cache-Control": "no-store" } });
  }
  const session = createSession(configured);
  const response = NextResponse.json({ ok: true }, { headers: { "Cache-Control": "no-store" } });
  response.cookies.set(SESSION_COOKIE, session.value, {
    httpOnly: true, secure: process.env.NODE_ENV === "production", sameSite: "lax",
    path: process.env.NEXT_PUBLIC_BASE_PATH || "/", maxAge: session.maxAge,
  });
  return response;
}
