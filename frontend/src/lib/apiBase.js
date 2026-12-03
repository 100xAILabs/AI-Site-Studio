const configuredApiBase = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1";

export const API_BASE = configuredApiBase.replace(/\/+$/, "");
