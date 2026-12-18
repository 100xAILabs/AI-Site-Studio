/**
 * Auth store — persisted user session using Zustand + localStorage.
 * Integrates with FastAPI backend JWT.
 */

import { create } from "zustand";
import { persist } from "zustand/middleware";
import { API_BASE } from "../lib/apiBase";

const SESSION_KEY = "aisitestudio_auth";

export const resolveMediaUrl = (url) => {
  if (!url || typeof url !== "string") return "";
  if (url.includes("localhost:8000/api/v1/files") || url.includes("127.0.0.1:8000/api/v1/files")) {
    const backendBase = API_BASE.replace(/\/api\/v1\/?$/, "");
    return url.replace(/^https?:\/\/(localhost|127\.0\.0\.1):8000\/api\/v1\/files/, `${backendBase}/api/v1/files`);
  }
  return url;
};

// Persist middleware is retained for Zustand hydration compatibility, but auth state is memory-only.
const tabIsolatedStorage = {
  getItem: () => null,
  setItem: () => {},
  removeItem: () => {},
};

let activeWs = null;
let activeWsPingTimer = null;
let refreshTimer = null;
let inFlightRefresh = null;

async function fetchWithTimeout(url, options = {}, timeoutMs = 6000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

export async function refreshSessionToken({ timeoutMs = 6000 } = {}) {
  if (!inFlightRefresh) {
    const refresh = async () => {
      try {
        const res = await fetchWithTimeout(
          `${API_BASE}/auth/refresh`,
          { method: "POST", credentials: "include" },
          timeoutMs
        );
        if (!res.ok) {
          return { ok: false, status: res.status, token: null };
        }
        const data = await res.json().catch(() => ({}));
        const nextToken = data?.access_token || null;
        if (nextToken) {
          useAuthStore.getState()?.setToken(nextToken);
        }
        return { ok: Boolean(nextToken), status: res.status, token: nextToken };
      } catch (_) {
        return { ok: false, status: 0, token: null };
      }
    };
    // Coordinate rotating refresh cookies across tabs where Web Locks is available.
    const exchange = typeof navigator !== "undefined" && navigator.locks
      ? navigator.locks.request("studio-session-refresh", refresh)
      : refresh();
    inFlightRefresh = exchange.catch(() => ({ ok: false, status: 0, token: null }))
      .finally(() => { inFlightRefresh = null; });
  }
  return inFlightRefresh;
}

function initWebSocketSession(token) {
  if (!token) {
    if (activeWs) {
      if (activeWsPingTimer) clearInterval(activeWsPingTimer);
      const prevWs = activeWs;
      activeWs = null;
      if (prevWs.readyState === WebSocket.OPEN) {
        try { prevWs.close(); } catch (e) { }
      } else if (prevWs.readyState === WebSocket.CONNECTING) {
        prevWs.onopen = () => { try { prevWs.close(); } catch (e) { } };
      }
    }
    return;
  }
  try {
    const wsUrl = API_BASE.replace(/^http/, "ws") + "/ws/session";
    if (activeWs) {
      if (activeWsPingTimer) clearInterval(activeWsPingTimer);
      const prevWs = activeWs;
      activeWs = null;
      if (prevWs.readyState === WebSocket.OPEN) {
        try { prevWs.close(); } catch (e) { }
      } else if (prevWs.readyState === WebSocket.CONNECTING) {
        prevWs.onopen = () => { try { prevWs.close(); } catch (e) { } };
      }
    }
    const ws = new WebSocket(wsUrl);
    activeWs = ws;
    ws.onopen = () => {
      if (activeWs !== ws) {
        try { ws.close(); } catch (e) { }
        return;
      }
      try {
        ws.send(JSON.stringify({ type: "auth", token }));
      } catch (e) { }
      activeWsPingTimer = setInterval(() => {
        if (activeWs && activeWs.readyState === WebSocket.OPEN) {
          try { activeWs.send("ping"); } catch (e) { }
        }
      }, 30000);
    };
    ws.onerror = () => {
      // Gracefully silence connection drops when backend is offline or restarting
    };
    ws.onclose = () => {
      if (activeWsPingTimer) clearInterval(activeWsPingTimer);
      if (activeWs === ws) activeWs = null;
    };
  } catch (e) {
    // Non-critical background session tracking
  }
}

export const useAuthStore = create(
  persist(
    (set, get) => ({
      // ── State ──────────────────────────────────────────
      user: null,
      token: null,
      isSignedIn: false,
      isLoaded: false,          // true once hydrated
      isLoading: false,
      pendingRedirect: null,    // set after OAuth redirect; consumed by App to navigate()

      // ── Actions ────────────────────────────────────────
      /** Called once on app mount to mark as hydrated */
      setLoaded: async () => {
        // React StrictMode can run the mount effect twice during one exchange.
        if (get().isLoading || get().isLoaded) return;
        set({ isLoading: true });
        // Access tokens are memory-only. Remove tokens persisted by older builds;
        // the HttpOnly refresh cookie restores the session without exposing JWTs to JS.
        try {
          localStorage.removeItem(SESSION_KEY);
          sessionStorage.removeItem(SESSION_KEY);
          localStorage.removeItem("aisitestudio_token");
          sessionStorage.removeItem("aisitestudio_token");
        } catch (_) {}
        set({ token: null, user: null, isSignedIn: false });
        if (window.location.pathname.replace(/\/+$/, "") === "/auth/complete") {
          const urlParams = new URLSearchParams(window.location.search);
          const urlCode = urlParams.get("code");
          const urlRedirect = urlParams.get("redirect") || "/";
          try {
            window.history.replaceState(window.history.state, "", window.location.pathname);
            if (!urlCode) return;
            const res = await fetch(`${API_BASE}/auth/exchange`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              credentials: "include",
              body: JSON.stringify({ code: urlCode }),
            });
            if (res.ok) {
              const data = await res.json();
              if (data.access_token) {
                get().setToken(data.access_token);
                await get().fetchProfile();
                if (get().isSignedIn) {
                  const safe = urlRedirect.startsWith("/") && !urlRedirect.startsWith("//")
                    && !urlRedirect.includes("\\") && !/[\r\n\t]/.test(urlRedirect);
                  set({ pendingRedirect: safe ? urlRedirect : "/" });
                }
              }
            }
          } catch (e) {
            console.warn("OAuth code exchange failed:", e);
          } finally {
            set({ isLoaded: true, isLoading: false });
          }
        } else {
          try {
            let refreshed = await refreshSessionToken({ timeoutMs: 15000 });
            if (!refreshed.ok && (refreshed.status === 0 || refreshed.status === 503)) {
              await new Promise((resolve) => setTimeout(resolve, 450));
              refreshed = await refreshSessionToken({ timeoutMs: 15000 });
            }
            if (refreshed.token) {
              await get().fetchProfile();
            }
          } catch (_) {
            // Offline/expired sessions remain signed out; no credential is stored in Web Storage.
          } finally {
            set({ isLoaded: true, isLoading: false });
          }
        }
      },

      setToken: (token) => {
        set({ token, isSignedIn: !!token });
        initWebSocketSession(token);
        if (refreshTimer) clearTimeout(refreshTimer);
        refreshTimer = null;
        if (token) {
          refreshTimer = setTimeout(async () => {
            try {
              const refreshed = await refreshSessionToken({ timeoutMs: 15000 });
              if (!refreshed.ok && (refreshed.status === 401 || refreshed.status === 403)) {
                set({ user: null, token: null, isSignedIn: false });
              }
            } catch (_) {
              // A later authenticated request can retry after a transient network interruption.
            }
          }, 45 * 60 * 1000);
        }
      },

      clearPendingRedirect: () => set({ pendingRedirect: null }),

      fetchProfile: async () => {
        const { token } = get();
        if (!token) return;

        try {
          let res = await fetchWithTimeout(`${API_BASE}/auth/me`, {
            credentials: "include",
            headers: {
              'Authorization': `Bearer ${token}`
            }
          }, 12000);
          if (res.status === 401) {
            const refreshed = await refreshSessionToken({ timeoutMs: 15000 });
            if (refreshed.token) {
              res = await fetchWithTimeout(`${API_BASE}/auth/me`, {
                credentials: "include",
                headers: {
                  'Authorization': `Bearer ${refreshed.token}`
                }
              }, 12000);
            }
          }
          if (res.ok) {
            const dbUser = await res.json();
            const mappedUser = {
              ...dbUser,
              firstName: dbUser.full_name ? dbUser.full_name.split(" ")[0] : "User",
              fullName: dbUser.full_name || "User",
              imageUrl: resolveMediaUrl(dbUser.avatar_url) || "https://picsum.photos/seed/default/100/100",
              primaryEmailAddress: { emailAddress: dbUser.email }
            };
            set({ user: mappedUser, isSignedIn: true });
          } else if (res.status === 401 || res.status === 403) {
            // Clear only in-memory auth state so an HTTP 401/race does not wipe a valid refresh cookie on /logout.
            set({ user: null, token: null, isSignedIn: false });
          } else {
            console.warn("fetchProfile returned non-OK status:", res.status);
          }
        } catch (err) {
          // Do NOT sign out on network errors or server restarts! Keep existing user session in localStorage.
          console.warn("fetchProfile network error (server restarting or offline):", err);
        }
      },

      detectLocation: async () => {
        const { token } = get();
        if (!token) return;
        try {
          const tz = typeof Intl !== "undefined" ? Intl.DateTimeFormat().resolvedOptions().timeZone : "";
          const lang = typeof navigator !== "undefined" ? navigator.language || "" : "";
          const regionMatch = lang.match(/[-_]([A-Za-z]{2})$/);
          const res = await fetch(`${API_BASE}/auth/detect-location`, {
            method: "POST",
            headers: {
              'Content-Type': 'application/json',
              'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify({
              timezone: tz || undefined,
              country_code: regionMatch ? regionMatch[1].toUpperCase() : undefined,
            }),
          });
          if (res.ok) {
            const dbUser = await res.json();
            const mappedUser = {
              ...dbUser,
              firstName: dbUser.full_name ? dbUser.full_name.split(" ")[0] : "User",
              fullName: dbUser.full_name || "User",
              imageUrl: resolveMediaUrl(dbUser.avatar_url) || "https://picsum.photos/seed/default/100/100",
              primaryEmailAddress: { emailAddress: dbUser.email }
            };
            set({ user: mappedUser });
            return mappedUser;
          }
        } catch (err) {
          console.warn("detectLocation error:", err);
        }
      },

      /** Redirect to backend OAuth (Google) */
      beginGoogleAuth: (role) => {
        try { sessionStorage.setItem('oauth_in_progress', '1'); } catch (e) { }
        const originParam = typeof window !== 'undefined' ? `&origin=${encodeURIComponent(window.location.origin)}` : '';
        window.location.href = `${API_BASE}/auth/google/login?role=${role || 'buyer'}${originParam}`;
        return { success: true };
      },

      /** Email Login */
      signInWithEmail: async ({ email, password, role, creator_slug }) => {
        try {
          const res = await fetch(`${API_BASE}/auth/login`, {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password, role, creator_slug })
          });

          if (res.status === 429) {
            throw new Error("Account temporarily locked due to too many failed attempts. Please try again later.");
          }

          if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || "Invalid email or password");
          }
          const data = await res.json();

          if (data.status === "otp_required" || data.status === "registration_received") {
            return {
              requires_otp: true,
              email: data.email || email,
              sent: data.sent !== false,
              message: data.message
            };
          }

          get().setToken(data.access_token);
          await get().fetchProfile();
          return { success: true };
        } catch (err) {
          if (err.name === "TypeError" || err.message?.includes("Failed to fetch") || err.message?.includes("fetch")) {
            throw new Error(`Unable to connect to Site Studio server (${API_BASE}). Please check your connection or CORS settings.`);
          }
          console.error("Login failed:", err);
          throw err;
        }
      },

      /** OTP Verification */
      verifyOtp: async ({ email, code, creator_slug }) => {
        try {
          const res = await fetch(`${API_BASE}/auth/verify-otp`, {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, otp: code, creator_slug: creator_slug || undefined })
          });

          if (res.status === 429) {
            throw new Error("Too many attempts. Please try again later.");
          }

          if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || "Invalid or expired verification code");
          }

          const data = await res.json();
          get().setToken(data.access_token);
          await get().fetchProfile();
          return { success: true };
        } catch (err) {
          console.error("OTP verification failed:", err);
          throw err;
        }
      },

      /** Resend OTP */
      resendOtp: async ({ email }) => {
        try {
          const res = await fetch(`${API_BASE}/auth/resend-otp`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email })
          });
          if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || "Failed to resend code");
          }
          const data = await res.json().catch(() => ({}));
          return {
            success: true,
            sent: data.sent !== false,
            message: data.message || (data.sent === false ? "Could not deliver email. Please check that your email address is correct." : "Verification code resent successfully.")
          };
        } catch (err) {
          console.error("Resend OTP failed:", err);
          throw err;
        }
      },

      /** Email Register */
      registerWithEmail: async ({ email, password, role, creator_slug }) => {
        try {
          const res = await fetch(`${API_BASE}/auth/register`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password, role, creator_slug })
          });

          if (!res.ok) {
            const err = await res.json();
            // Attach signup_method from response header so the UI can show tailored message
            const signupMethod = res.headers.get("x-signup-method") || null;
            const error = new Error(err.detail || "Registration failed");
            error.status = res.status;
            error.signupMethod = signupMethod;
            throw error;
          }

          const data = await res.json();

          // Backend returns otp_required or registration_received after new registration
          if (data.status === "otp_required" || data.status === "registration_received") {
            return {
              requires_otp: true,
              email: data.email || email,
              sent: data.sent !== false,
              message: data.message
            };
          }

          // If backend directly returns a token (fallback)
          if (data.access_token) {
            get().setToken(data.access_token);
            await get().fetchProfile();
          }
          return { success: true };
        } catch (err) {
          if (err.name === "TypeError" || err.message?.includes("Failed to fetch") || err.message?.includes("fetch")) {
            throw new Error(`Unable to connect to Site Studio server (${API_BASE}). Please check your connection or CORS settings.`);
          }
          console.error("Registration failed:", err);
          throw err;
        }
      },

      /** Forgot Password — request reset OTP */
      forgotPassword: async ({ email }) => {
        try {
          const res = await fetch(`${API_BASE}/auth/forgot-password`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email })
          });
          if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || "Failed to send reset code");
          }
          return { success: true };
        } catch (err) {
          console.error("Forgot password failed:", err);
          throw err;
        }
      },

      /** Reset Password — verify OTP + set new password */
      resetPassword: async ({ email, otp, newPassword }) => {
        try {
          const res = await fetch(`${API_BASE}/auth/reset-password`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, otp, new_password: newPassword })
          });
          if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || "Failed to reset password");
          }
          return { success: true };
        } catch (err) {
          console.error("Reset password failed:", err);
          throw err;
        }
      },

      /** Complete Onboarding — save profile to backend */
      completeOnboarding: async (profileData) => {
        const { token } = get();
        if (!token) return;
        try {
          const fullName = [profileData.firstName, profileData.lastName].filter(Boolean).join(" ");
          const res = await fetch(`${API_BASE}/auth/me`, {
            method: "PUT",
            headers: {
              "Content-Type": "application/json",
              "Authorization": `Bearer ${token}`
            },
            body: JSON.stringify({
              full_name: fullName,
              bio: profileData.businessName ? `Business: ${profileData.businessName}` : undefined,
            })
          });
          if (res.ok) {
            const updatedUser = await res.json();
            const mappedUser = {
              ...updatedUser,
              firstName: updatedUser.full_name ? updatedUser.full_name.split(" ")[0] : "User",
              fullName: updatedUser.full_name || "User",
              imageUrl: resolveMediaUrl(updatedUser.avatar_url) || "https://picsum.photos/seed/default/100/100",
              primaryEmailAddress: { emailAddress: updatedUser.email }
            };
            set({ user: mappedUser });
          }
          return { success: true };
        } catch (err) {
          console.error("Complete onboarding failed:", err);
          throw err;
        }
      },

      signOut: () => {
        if (refreshTimer) clearTimeout(refreshTimer);
        refreshTimer = null;
        fetch(`${API_BASE}/auth/logout`, { method: "POST", credentials: "include" }).catch(() => {});
        try {
          sessionStorage.removeItem("aisitestudio_auth");
          localStorage.removeItem("aisitestudio_auth");
          sessionStorage.removeItem("aisitestudio_token");
          localStorage.removeItem("aisitestudio_token");
        } catch (e) { }
        initWebSocketSession(null);
        set({
          user: null,
          token: null,
          isSignedIn: false,
        });
      },

      // Internal helper
      _pendingRole: "buyer",
      setPendingRole: (role) => set({ _pendingRole: role }),
    }),
    {
      name: SESSION_KEY,
      storage: tabIsolatedStorage,
      partialize: () => ({}),
    }
  )
);
