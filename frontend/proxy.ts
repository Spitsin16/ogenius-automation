import { createHash, timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";

function hash(value: string) {
  return createHash("sha256").update(value).digest();
}

export function proxy(request: NextRequest) {
  const password = process.env.OGENIUS_ADMIN_PASSWORD;
  if (!password) return NextResponse.next();

  const authorization = request.headers.get("authorization") ?? "";
  if (authorization.startsWith("Basic ")) {
    const supplied = Buffer.from(authorization.slice(6), "base64").toString("utf8");
    if (timingSafeEqual(hash(supplied), hash(`ogenius:${password}`))) {
      return NextResponse.next();
    }
  }

  return new NextResponse("Войдите в OGEnius Automation.", {
    status: 401,
    headers: {
      "WWW-Authenticate": 'Basic realm="OGEnius Automation", charset="UTF-8"',
      "Cache-Control": "no-store",
    },
  });
}

export const config = {
  matcher: ["/", "/((?!api/health$|_next/static|_next/image|favicon.ico).*)"],
};
