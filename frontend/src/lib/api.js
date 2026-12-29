/**
 * API client configuration.
 * All API calls go through this client so auth headers are consistently applied.
 */

import { useAuthStore, refreshSessionToken } from "../store/authStore";
import { API_BASE } from "./apiBase";

const API_URL = API_BASE;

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

async function fetchWithTimeout(url, options = {}, timeoutMs = 30000) {
  const externalSignal = options.signal;
  if (!timeoutMs) {
    return fetch(url, options);
  }
  const controller = new AbortController();
  let timedOut = false;
  const onExternalAbort = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (err) {
    if (err?.name === "AbortError" && externalSignal?.aborted && !timedOut) {
      const cancelErr = new Error("Request cancelled.");
      cancelErr.name = "AbortError";
      cancelErr.cancelled = true;
      throw cancelErr;
    }
    throw err;
  } finally {
    clearTimeout(timer);
    if (externalSignal) {
      externalSignal.removeEventListener("abort", onExternalAbort);
    }
  }
}

async function request(path, options = {}) {
  let { token, timeoutMs = 30000, ...fetchOptions } = options;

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
    res = await fetchWithTimeout(`${API_URL}${path}`, {
      ...fetchOptions,
      headers,
      credentials: "include",
    }, timeoutMs);
  } catch (err) {
    if (err?.name === "AbortError") {
      if (err.cancelled) throw err;
      throw new ApiError(
        408,
        "Request timed out. Please try again.",
        { timeout: true }
      );
    }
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
    const refreshed = await refreshSessionToken({ timeoutMs: 15000 });
    const refreshedToken = refreshed?.token;
    if (refreshedToken) {
      headers.Authorization = `Bearer ${refreshedToken}`;
      try {
        res = await fetchWithTimeout(`${API_URL}${path}`, {
          ...fetchOptions,
          headers,
          credentials: "include",
        }, timeoutMs);
      } catch (err) {
        if (err?.name === "AbortError") {
          if (err.cancelled) throw err;
          throw new ApiError(408, "Request timed out. Please try again.", { timeout: true });
        }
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
  get: (path, token, options = {}) =>
    request(path, { method: "GET", token, ...options }),

  post: (path, body, token, options = {}) =>
    request(path, {
      method: "POST",
      body: body instanceof FormData ? body : JSON.stringify(body),
      token,
      ...options,
    }),

  patch: (path, body, token, options = {}) =>
    request(path, {
      method: "PATCH",
      body: body instanceof FormData ? body : JSON.stringify(body),
      token,
      ...options,
    }),

  put: (path, body, token, options = {}) =>
    request(path, {
      method: "PUT",
      body: body instanceof FormData ? body : JSON.stringify(body),
      token,
      ...options,
    }),

  delete: (path, token, options = {}) =>
    request(path, { method: "DELETE", token, ...options }),

  upload: (path, formData, token, options = {}) =>
    request(path, {
      method: "POST",
      body: formData,
      token,
      ...options,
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
