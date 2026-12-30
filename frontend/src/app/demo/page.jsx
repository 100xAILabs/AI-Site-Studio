"use client";

import React, { useState, useEffect } from "react";
import { useParams, useSearchParams, useNavigate } from "react-router-dom";
import Link from "@/components/Link";
import {
  ArrowLeft, Monitor, Laptop, Tablet, Smartphone, RefreshCw,
  ExternalLink, Zap, Clock, ShoppingCart, Lock, Sparkles, Download
} from "lucide-react";
import { useTemplate } from "@/hooks/useTemplates";
import { useAppUser } from "@/lib/auth";
import { useAuthStore } from "@/store/authStore";
import { api } from "@/lib/api";
import { cn, formatPrice } from "@/lib/utils";
import { useCartStore } from "@/store";
import { toast } from "sonner";
import DeviceFrameShell from "@/components/DeviceFrameShell";
import "./Page.css";

// Demo duration: 5 minutes = 300 seconds
const DEMO_DURATION_SECONDS = 300;
import { API_BASE } from "@/lib/apiBase";

function stopDemoSession(sessionToken) {
  if (!sessionToken || typeof window === "undefined") return;
  const url = `${API_BASE}/preview/demo/session/end`;
  const body = JSON.stringify({ session_token: sessionToken });
  try {
    if (navigator.sendBeacon?.(url, new Blob([body], { type: "text/plain" }))) return;
    fetch(url, { method: "POST", headers: { "Content-Type": "text/plain" }, body, keepalive: true }).catch(() => {});
  } catch {}
}

function formatTime(totalSec) {
  const m = Math.floor(Math.max(0, totalSec) / 60);
  const s = Math.max(0, totalSec) % 60;
  return `${m}:${s < 10 ? "0" : ""}${s}`;
}

export default function LiveDemoPage() {
  const { slug: routeSlug } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const targetIdentifier = routeSlug || searchParams.get("template") || searchParams.get("slug") || "";
  const { user, isLoaded } = useAppUser();
  const token = useAuthStore((s) => s.token) || null;
  const { data: template, isLoading: isTemplateLoading } = useTemplate(isLoaded ? targetIdentifier : "", token || undefined);

  const isOwner = Boolean(user?.id && template?.seller_id && String(user.id) === String(template.seller_id));
  const isStudioGenerated = template?.template_origin === "studio" || template?.status === "draft";

  const urlCreator = searchParams.get("creator") || "";
  const resolvedCreatorSlug = !isStudioGenerated ? urlCreator : "";
  const targetTemplateSlug = template?.slug || targetIdentifier;

  useEffect(() => {
    if (!isStudioGenerated && resolvedCreatorSlug && targetTemplateSlug) {
      navigate(`/creator/${encodeURIComponent(resolvedCreatorSlug)}/demo/${encodeURIComponent(targetTemplateSlug)}`, { replace: true });
    }
  }, [isStudioGenerated, resolvedCreatorSlug, targetTemplateSlug, navigate]);

  const returnUrl = (isStudioGenerated || isOwner)
    ? `/studio/launch?template=${encodeURIComponent(targetIdentifier)}`
    : resolvedCreatorSlug
      ? `/creator/${encodeURIComponent(resolvedCreatorSlug)}/template/${encodeURIComponent(targetTemplateSlug)}`
      : (targetIdentifier ? `/marketplace/${encodeURIComponent(targetIdentifier)}` : "/marketplace");

  const [device, setDevice] = useState("desktop");
  const [iframeKey, setIframeKey] = useState(0);
  const [isIframeLoading, setIsIframeLoading] = useState(true);
  const [previewUrl, setPreviewUrl] = useState("");
  const [previewError, setPreviewError] = useState("");
  const [sessionAttempt, setSessionAttempt] = useState(0);
  const [sessionToken, setSessionToken] = useState("");
  const [sessionUnlimited, setSessionUnlimited] = useState(false);
  const [downloading, setDownloading] = useState(false);

  // A fresh countdown belongs to this visit only; it starts once the backend
  // confirms a new isolated runtime and is never persisted in browser storage.
  const [remaining, setRemaining] = useState(DEMO_DURATION_SECONDS);
  const [isDemoExpired, setIsDemoExpired] = useState(false);

  const isUnlimitedDemo = isOwner || isStudioGenerated || sessionUnlimited;

  // ── Cart & Buy ───────────────────────────────────────────────────────────
  const items = useCartStore((s) => s.items) || [];
  const addItem = useCartStore((s) => s.addItem);
  const templateId = template?.id || targetIdentifier;

  const previewTargetId = template?.id || template?.slug || targetIdentifier;
  useEffect(() => {
    let active = true;
    setPreviewUrl("");
    setPreviewError("");
    setSessionUnlimited(false);
    setIsIframeLoading(true);
    if (!isLoaded || !previewTargetId || (isDemoExpired && !isUnlimitedDemo)) return () => { active = false; };

    api.post("/preview/demo/session/start", { template_id: previewTargetId }, token || undefined)
      .then((result) => {
        if (active && result?.preview_url) {
          setPreviewUrl(result.preview_url);
          setSessionToken(result.session_token || "");
          setSessionUnlimited(Boolean(result.unlimited));
          setRemaining(result.remaining_seconds || DEMO_DURATION_SECONDS);
        } else if (!active && result?.session_token) {
          stopDemoSession(result.session_token);
        } else if (active) {
          if (result?.session_token) stopDemoSession(result.session_token);
          setPreviewError("The demo service did not return a preview URL.");
        } else if (result?.session_token) {
          stopDemoSession(result.session_token);
        }
      })
      .catch((error) => {
        if (active) {
          setPreviewError(error?.message || "Could not start this live demo. Please try again.");
          setIsIframeLoading(false);
        }
      });
    return () => { active = false; };
  }, [isLoaded, previewTargetId, token, sessionAttempt, isDemoExpired]);

  useEffect(() => {
    if (!sessionToken || isDemoExpired || isUnlimitedDemo) return undefined;
    const timer = setInterval(() => {
      setRemaining((seconds) => {
        if (seconds <= 1) {
          clearInterval(timer);
          setIsDemoExpired(true);
          return 0;
        }
        return seconds - 1;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [sessionToken, isDemoExpired]);

  useEffect(() => {
    if (!sessionToken) return undefined;
    return () => {
      stopDemoSession(sessionToken);
    };
  }, [sessionToken]);

  useEffect(() => {
    if (!sessionToken || !isDemoExpired) return;
    stopDemoSession(sessionToken);
  }, [sessionToken, isDemoExpired]);

  const handleRefresh = () => {
    if (isDemoExpired) return;
    if (!previewUrl || previewError) {
      setSessionAttempt((attempt) => attempt + 1);
      return;
    }
    setIsIframeLoading(true);
    setIframeKey((prev) => prev + 1);
  };

  const handleBuyNow = () => {
    if (template) {
      if (addItem) {
        addItem({
          id: template.id,
          templateId: template.id,
          title: template.title,
          price: template.price,
          thumbnail_url: template.thumbnail_url,
          category: template.category,
          seller_id: template.seller_id,
          creator_slug: resolvedCreatorSlug || undefined,
          creator_brand_name: template.seller?.creator_brand_name || template.developer_name,
        });
      }
      navigate("/checkout");
    } else {
      navigate(returnUrl);
    }
  };

  const handleDownloadSource = async () => {
    if (!previewTargetId || downloading) return;
    setDownloading(true);
    try {
      const safeSlug = String(template?.slug || template?.title || "studio-website")
        .toLowerCase()
        .replace(/[^a-z0-9_-]+/g, "-")
        .replace(/^-+|-+$/g, "") || "studio-website";
      await api.download(
        `/templates/${encodeURIComponent(previewTargetId)}/download-package?format=zip&license=regular`,
        token || undefined,
        `${safeSlug}.zip`
      );
      toast.success("Website source ZIP downloaded!");
    } catch (err) {
      toast.error(err?.message || "Could not download source ZIP.");
    } finally {
      setDownloading(false);
    }
  };

  // urgency color: green > yellow > orange > red
  const timerColor =
    remaining > 180 ? "#34d399" :
    remaining > 90  ? "#fbbf24" :
    remaining > 30  ? "#f97316" : "#ef4444";

  return (
    <div className="demo-showcase-container">
      {/* ── Demo Expired Overlay ──────────────────────────────────────────── */}
      {isDemoExpired && (
        <div className="demo-expired-overlay">
          <div className="demo-expired-card">
            <div className="demo-expired-icon">
              <Lock className="w-7 h-7" />
            </div>
            <div className="demo-expired-badge">5-Minute Demo Ended</div>
            <h2 className="demo-expired-title">Your free demo has expired</h2>
            <p className="demo-expired-desc">
              Your 5-minute live demo window has ended. Purchase the template to get
              unlimited access to the Studio Editor, AI personalizer, and source code.
            </p>
            <div className="demo-expired-actions">
              <button
                type="button"
                onClick={handleBuyNow}
                className="demo-expired-buy-btn"
              >
                <Zap className="w-4 h-4 fill-current" />
                {template ? `Buy Now • ${formatPrice(template.price, "USD")}` : "Buy Template"}
              </button>
              <Link
                href={returnUrl}
                className="demo-expired-back-link"
              >
                ← {resolvedCreatorSlug ? `Back to ${template?.seller?.creator_brand_name || 'Creator Store'}` : "Back to Template Details"}
              </Link>
            </div>
          </div>
        </div>
      )}

      {/* ── Top Navigation Bar ───────────────────────────────────────────── */}
      <header className="demo-topbar">
        {/* Left: Back & Title */}
        <div className="demo-topbar-left">
          <Link
            href={returnUrl}
            className="demo-back-btn"
            title={resolvedCreatorSlug ? `Return to ${template?.seller?.creator_brand_name || resolvedCreatorSlug}` : "Return to Template Details"}
          >
            <ArrowLeft className="w-4 h-4" />
            <span className="demo-back-label">
              {resolvedCreatorSlug ? "Back to Store" : "Back"}
            </span>
          </Link>

          <div className="demo-brand-separator" />

          <div className="demo-title-group">
            <span className="demo-template-title">
              {template?.title || targetIdentifier || "Live Template Demo"}
            </span>
            <span className="demo-badge-live">Live Demo</span>
            {template?.framework && (
              <span className="demo-badge-framework">{template.framework}</span>
            )}
          </div>
        </div>

        {/* Center: Device Switcher */}
        <div className="demo-topbar-center">
          <div className="demo-device-tabs">
            {[
              { id: "desktop", Icon: Monitor, label: "Desktop" },
              { id: "laptop",  Icon: Laptop,  label: "Laptop"  },
              { id: "tablet",  Icon: Tablet,  label: "Tablet"  },
              { id: "mobile",  Icon: Smartphone, label: "Mobile" },
            ].map(({ id, Icon, label }) => (
              <button
                key={id}
                type="button"
                onClick={() => setDevice(id)}
                disabled={isDemoExpired}
                className={cn("demo-device-btn", device === id && "active")}
                title={`${label} View`}
              >
                <Icon className="w-4 h-4" />
                <span>{label}</span>
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={handleRefresh}
            disabled={isDemoExpired}
            className="demo-refresh-btn"
            title="Reload Demo"
          >
            <RefreshCw className={cn("w-3.5 h-3.5", isIframeLoading && !isDemoExpired && "animate-spin")} />
          </button>
        </div>

        {/* Right: Timer + Download or Buy */}
        <div className="demo-topbar-right">
          {!isUnlimitedDemo && (
            <>
              {/* Countdown Timer */}
              <div
                className={cn("demo-timer-pill", isDemoExpired && "expired")}
                style={!isDemoExpired ? { "--timer-color": timerColor } : {}}
                title="Demo time remaining"
              >
                <Clock className="w-3.5 h-3.5" />
                <span className="demo-timer-value">
                  {isDemoExpired ? "Ended" : formatTime(remaining)}
                </span>
              </div>

              {template && !isDemoExpired && (
                <div className="demo-price-badge">
                  {formatPrice(template.price, "USD")}
                </div>
              )}

              <button
                type="button"
                onClick={handleBuyNow}
                className="demo-buy-btn"
              >
                <Zap className="w-3.5 h-3.5 fill-current" />
                <span>{isDemoExpired ? "Buy to Continue" : "Buy Template"}</span>
              </button>
            </>
          )}

          {isUnlimitedDemo && (
            <button
              type="button"
              onClick={handleDownloadSource}
              disabled={downloading}
              className="demo-buy-btn"
            >
              <Download className="w-3.5 h-3.5" />
              <span>{downloading ? "Downloading…" : "Download ZIP"}</span>
            </button>
          )}
        </div>
      </header>

      {!isUnlimitedDemo && sessionToken && remaining > 0 && remaining <= 60 && !isDemoExpired && (
        <div className="demo-runtime-warning" role="status" aria-live="polite">
          This demo ends in {formatTime(remaining)}. Leaving this page or reaching zero closes the preview session and clears its temporary browser state.
        </div>
      )}

      {/* ── Main Canvas Viewport ─────────────────────────────────────────── */}
      <main className="demo-viewport-area">
        {isIframeLoading && previewUrl && !isDemoExpired && (
          <div className="demo-loading-overlay">
            <div className="demo-loading-card">
              <RefreshCw className="w-6 h-6 animate-spin text-primary" />
              <span>Loading Live Interactive Website…</span>
            </div>
          </div>
        )}

        <DeviceFrameShell device={device} blurred={isDemoExpired}>
          {previewUrl ? (
            <iframe
              key={iframeKey}
              src={isDemoExpired ? "about:blank" : previewUrl}
              title={`${template?.title || targetIdentifier} Live Demo`}
              className="demo-iframe block w-full h-full border-none bg-white"
              sandbox="allow-scripts allow-forms allow-popups allow-modals allow-same-origin"
              onLoad={() => setIsIframeLoading(false)}
            />
          ) : previewError ? (
            <div className="demo-error-notice" role="alert">
              <h3>Demo could not be started</h3>
              <p>{previewError}</p>
              <button type="button" className="demo-back-btn mt-4" onClick={handleRefresh}>
                Try again
              </button>
            </div>
          ) : targetIdentifier ? (
            <div className="demo-error-notice" aria-live="polite">
              <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-3" />
              <p>Starting the live website demo…</p>
            </div>
          ) : (
            <div className="demo-error-notice">
              <h3>No template selected</h3>
              <p>Please select a template from the marketplace to view its live interactive demo.</p>
              <Link href="/marketplace" className="demo-back-btn mt-4">
                Browse Marketplace
              </Link>
            </div>
          )}
        </DeviceFrameShell>
      </main>
    </div>
  );
}
