const configuredApiBase = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1";

function resolveLoopbackHost(rawUrl) {
  const cleaned = String(rawUrl || "").replace(/\/+$/, "");
  if (typeof window === "undefined") return cleaned;
  const pageHost = window.location.hostname;
  if (pageHost === "127.0.0.1" && /^http:\/\/localhost(?=[:/]|$)/i.test(cleaned)) {
    return cleaned.replace(/^http:\/\/localhost/i, "http://127.0.0.1");
  }
  if (pageHost === "localhost" && /^http:\/\/127\.0\.0\.1(?=[:/]|$)/i.test(cleaned)) {
    return cleaned.replace(/^http:\/\/127\.0\.0\.1/i, "http://localhost");
  }
  return cleaned;
}

export const API_BASE = resolveLoopbackHost(configuredApiBase);
