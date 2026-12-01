/**
 * API client configuration.
 * All API calls go through this client so auth headers are consistently applied.
 */

import { useAuthStore } from "../store/authStore";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  constructor(status, message, data) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

async function request(path, options = {}) {
  let { token, ...fetchOptions } = options;

  // Auto-resolve token from Zustand auth store or persisted storage if not explicitly supplied
  if (!token) {
    try {
      token = useAuthStore.getState()?.token;
      if (!token) {
        const sess = sessionStorage.getItem("aisitestudio_auth");
        if (sess) {
          token = JSON.parse(sess)?.state?.token;
        }
        if (!token) {
          const loc = localStorage.getItem("aisitestudio_auth");
          if (loc) {
            token = JSON.parse(loc)?.state?.token;
          }
        }
      }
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
