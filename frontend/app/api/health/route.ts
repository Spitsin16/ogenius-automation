export async function GET() {
  const apiUrl = process.env.INTERNAL_API_URL ?? "http://127.0.0.1:8000";
  try {
    const response = await fetch(new URL("/ready", apiUrl), {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (response.ok) {
      return Response.json({ status: "ok" });
    }
  } catch {
    // Surface transport errors as unavailable without exposing internal URLs.
  }
  return Response.json({ status: "unavailable" }, { status: 503 });
}
