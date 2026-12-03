/**
 * API client configuration.
 * All API calls go through this client so auth headers are consistently applied.
 */

import { useAuthStore } from "../store/authStore";
import { API_BASE } from "./apiBase";

const API_URL = API_BASE;
let refreshPromise = null;

export class ApiError extends Error {
  constructor(status, message, data) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

export function getApiErrorMessage(err, fallback = "Something went wrong. Please try again.") {
  return err?.data?.detail || err?.response?.data?.detail || err?.message || fallback;
}

async function request(path, options = {}) {
  let { token, ...fetchOptions } = options;

  // Auto-resolve token from Zustand auth store or persisted storage if not explicitly supplied
  if (!token) {
    try {
      token = useAuthStore.getState()?.token;
    } catch (e) {}
  }

  const isForm = fetchOptions.body instanceof FormData;
  const headers = {
    ...(isForm ? {} : { "Content-Type": "application/json" }),
    ...fetchOptions.headers,
  };

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  let res;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...fetchOptions,
      headers,
      credentials: "include",
    });
  } catch (err) {
    if (err.name === "TypeError" || err.message?.includes("fetch")) {
      throw new ApiError(
        0,
        "Unable to connect to the server. Please check your internet connection and try again.",
        { networkError: true }
      );
    }
    throw err;
  }

  if (res.status === 401 && token && path !== "/auth/refresh") {
    if (!refreshPromise) {
      refreshPromise = fetch(`${API_URL}/auth/refresh`, { method: "POST", credentials: "include" })
        .then(async (refreshRes) => {
          if (!refreshRes.ok) return null;
          const refreshed = await refreshRes.json();
          if (refreshed.access_token) useAuthStore.getState()?.setToken(refreshed.access_token);
          return refreshed.access_token || null;
        })
        .catch(() => null)
        .finally(() => { refreshPromise = null; });
    }
    const refreshedToken = await refreshPromise;
    if (refreshedToken) {
      headers.Authorization = `Bearer ${refreshedToken}`;
      try {
        res = await fetch(`${API_URL}${path}`, {
          ...fetchOptions,
          headers,
          credentials: "include",
        });
      } catch (err) {
        throw new ApiError(0, "Unable to connect to the server. Please check your internet connection and try again.", { networkError: true });
      }
    }
  }

  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError(res.status, data.detail ?? res.statusText, data);
  }

  if (res.status === 204) return undefined;
  return res.json();
}

// Convenience methods
export const api = {
  get: (path, token) =>
    request(path, { method: "GET", token }),

  post: (path, body, token) =>
    request(path, {
      method: "POST",
      body: body instanceof FormData ? body : JSON.stringify(body),
      token,
    }),

  patch: (path, body, token) =>
    request(path, {
      method: "PATCH",
      body: body instanceof FormData ? body : JSON.stringify(body),
      token,
    }),

  put: (path, body, token) =>
    request(path, {
      method: "PUT",
      body: body instanceof FormData ? body : JSON.stringify(body),
      token,
    }),

  delete: (path, token) =>
    request(path, { method: "DELETE", token }),

  upload: (path, formData, token) =>
    request(path, {
      method: "POST",
      body: formData,
      token,
    }),

  raw: async (path, options = {}) => {
    let { token, ...fetchOptions } = options;
    if (!token) {
      try {
        token = useAuthStore.getState()?.token;
      } catch (e) {}
    }
    const headers = { ...fetchOptions.headers };
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }
    return fetch(`${API_URL}${path}`, {
      ...fetchOptions,
      headers,
      credentials: "include",
    });
  },

  download: async (path, token, fallbackFilename = "download.zip") => {
    const res = await api.raw(path, { method: "GET", token });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new ApiError(res.status, data.detail ?? res.statusText, data);
    }

    const blobUrl = URL.createObjectURL(await res.blob());
    const disposition = res.headers.get("content-disposition") || "";
    const encodedName = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
    const plainName = disposition.match(/filename[^;=]*=((['"]).*?\2|[^;\n]*)/i)?.[1];
    let filename = encodedName || plainName?.replace(/["']/g, "").trim() || fallbackFilename;
    try {
      filename = decodeURIComponent(filename);
    } catch (_) {}

    const link = document.createElement("a");
    link.href = blobUrl;
    link.download = filename;
    link.style.display = "none";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
    return { filename };
  },

  previewAccess: async (templateId, token) =>
    request(`/preview/live/${encodeURIComponent(templateId)}/access`, {
      method: "POST",
      body: "{}",
      token,
    }),
};

export { API_URL };
export default api;
