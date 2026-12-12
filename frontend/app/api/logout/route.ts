import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE } from "../../../lib/session";

export function POST(request: NextRequest) {
  const response = NextResponse.json({ ok: true }, { headers: { "Cache-Control": "no-store" } });
  response.cookies.set(SESSION_COOKIE, "", { path: process.env.NEXT_PUBLIC_BASE_PATH || "/", maxAge: 0 });
  return response;
}
