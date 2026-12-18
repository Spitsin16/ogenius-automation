import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE, validSession } from "./lib/session";

export function proxy(request: NextRequest) {
  const path = request.nextUrl.pathname;
  if (["/login", "/api/login", "/api/health", "/api/automation/monitor-status", "/ogenius-mark.webp"].includes(path)) return NextResponse.next();

  const password = process.env.OGENIUS_ADMIN_PASSWORD;
  if (!password) {
    return process.env.NODE_ENV === "production"
      ? new NextResponse("Не задан пароль панели.", { status: 503 })
      : NextResponse.next();
  }
  if (validSession(request.cookies.get(SESSION_COOKIE)?.value, password)) return NextResponse.next();
  if (path.startsWith("/api/")) return NextResponse.json({ detail: "Войдите в панель." }, { status: 401, headers: { "Cache-Control": "no-store" } });
  const login = request.nextUrl.clone();
  login.pathname = "/login";
  login.search = "";
  return NextResponse.redirect(login);
}

export const config = {
  matcher: ["/", "/((?!_next/static|_next/image|favicon.ico).*)"],
};
