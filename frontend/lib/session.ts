import { createHmac, timingSafeEqual } from "node:crypto";

export const SESSION_COOKIE = "ogenius_session";
const MAX_AGE = 12 * 60 * 60;

function signature(expires: string, password: string) {
  return createHmac("sha256", password).update(`ogenius-session-v1:${expires}`).digest("base64url");
}

export function createSession(password: string) {
  const expires = String(Math.floor(Date.now() / 1000) + MAX_AGE);
  return { value: `${expires}.${signature(expires, password)}`, maxAge: MAX_AGE };
}

export function validSession(value: string | undefined, password: string) {
  if (!value || !password) return false;
  const parts = value.split(".");
  if (parts.length !== 2 || !/^\d{10}$/.test(parts[0]) || !/^[\w-]{43}$/.test(parts[1])) return false;
  const expires = Number(parts[0]);
  const now = Math.floor(Date.now() / 1000);
  if (expires <= now || expires > now + MAX_AGE) return false;
  const supplied = Buffer.from(parts[1]);
  const expected = Buffer.from(signature(parts[0], password));
  return supplied.length === expected.length && timingSafeEqual(supplied, expected);
}
