"use client";

import { useState, useMemo, useEffect } from "react";
import { Link, useParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useCartStore } from "@/store";
import StorefrontUnavailableState from "@/components/creator/StorefrontUnavailableState";
import {
  ArrowLeft,
  Monitor,
  Laptop,
  Tablet,
  Smartphone,
  RefreshCw,
  Zap,
  Store,
  ShieldCheck,
  ExternalLink,
  ShoppingCart,
  Loader2,
} from "lucide-react";
import DeviceFrameShell from "@/components/DeviceFrameShell";
import "./demo.css";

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

function formatTime(seconds) {
  const value = Math.max(0, seconds);
  return `${Math.floor(value / 60)}:${String(value % 60).padStart(2, "0")}`;
}

export default function CreatorDemoPage() {
  const params = useParams();
  const navigate = useNavigate();

  const creatorSlug = params?.creatorSlug || "";
  const templateSlug = params?.slug || "";

  const [device, setDevice] = useState("desktop"); // "desktop" | "tablet" | "mobile"
  const [iframeKey, setIframeKey] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [livePreviewUrl, setLivePreviewUrl] = useState("");
  const [previewError, setPreviewError] = useState("");
  const [sessionAttempt, setSessionAttempt] = useState(0);
  const [sessionToken, setSessionToken] = useState("");
  const [remaining, setRemaining] = useState(DEMO_DURATION_SECONDS);
  const [isDemoExpired, setIsDemoExpired] = useState(false);

  const addItem = useCartStore((s) => s.addItem);

  // 1. Fetch Creator Storefront Data
  const {
    data: storefront,
    isLoading: sfLoading,
    isError: sfError,
  } = useQuery({
    queryKey: ["creatorStorefrontDemo", creatorSlug],
    queryFn: async () => {
      if (!creatorSlug) return null;
      const res = await api.get(`/creator/storefront/${encodeURIComponent(creatorSlug)}`);
      return res;
    },
    enabled: Boolean(creatorSlug),
    staleTime: 10 * 1000,
    retry: false,
  });

  // 2. Fetch Template Details
  const { data: template } = useQuery({
    queryKey: ["creatorDemoTemplate", templateSlug],
    queryFn: async () => {
      if (!templateSlug) return null;
      const res = await api.get(`/templates/${encodeURIComponent(templateSlug)}`);
      return res;
    },
    enabled: Boolean(templateSlug && (!creatorSlug || storefront?.has_creator_store)),
    staleTime: 60 * 1000,
  });

  const brandName = storefront?.brand_name || template?.seller?.creator_brand_name || "Creator Storefront";
  const effectivePrice = Number(template?.price) || 39;

  const token = typeof window !== "undefined"
    ? localStorage.getItem("aisitestudio_token") || sessionStorage.getItem("aisitestudio_token")
    : null;
  const targetId = template?.slug || template?.id || templateSlug;

  // Start the backend demo session only when the storefront link itself is active.
  useEffect(() => {
    let active = true;
    setLivePreviewUrl("");
    setPreviewError("");
    setIsLoading(true);
    if (!targetId || isDemoExpired || (creatorSlug && !storefront?.has_creator_store)) {
      return () => { active = false; };
    }
    api.post("/preview/demo/session/start", { template_id: targetId }, token || undefined)
      .then((result) => {
        if (active && result?.preview_url) {
          setLivePreviewUrl(result.preview_url);
          setSessionToken(result.session_token || "");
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
          setIsLoading(false);
        }
      });
    return () => { active = false; };
  }, [targetId, token, sessionAttempt, isDemoExpired, creatorSlug, storefront?.has_creator_store]);

  useEffect(() => {
    if (!sessionToken) return undefined;
    return () => {
      stopDemoSession(sessionToken);
    };
  }, [sessionToken]);

  useEffect(() => {
    if (!sessionToken || isDemoExpired) return undefined;
    const timer = setInterval(() => {
      setRemaining((seconds) => {
        if (seconds <= 1) {
          clearInterval(timer);
          setIsDemoExpired(true);
          setLivePreviewUrl("");
          stopDemoSession(sessionToken);
          return 0;
        }
        return seconds - 1;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [sessionToken, isDemoExpired]);

  const handleBuyNow = () => {
    if (template) {
      addItem({
        templateId: template.id || template.slug,
        id: template.id || template.slug,
        title: template.title,
        price: effectivePrice,
        price_currency: template.price_currency || "USD",
        thumbnail: template.thumbnail_url || template.thumbnail || "/landing/template_saas.png",
        framework: template.framework || "React 19 + Tailwind",
        licenseType: "commercial",
        seller_id: template.seller_id,
        creator_slug: creatorSlug || template.seller?.creator_store_slug,
        creator_brand_name: brandName,
      });
    }
    navigate(`/creator/${creatorSlug}/checkout`);
  };

  const handleRefresh = () => {
    if (isDemoExpired) return;
    if (!livePreviewUrl || previewError) {
      setSessionAttempt((attempt) => attempt + 1);
      return;
    }
    setIsLoading(true);
    setIframeKey((prev) => prev + 1);
  };

  const backUrl = `/creator/${creatorSlug}/template/${templateSlug}`;

  if (sfLoading) {
    return (
      <div className="cr-demo-page flex items-center justify-center min-h-screen">
        <Loader2 className="w-8 h-8 animate-spin text-[#f94406]" />
      </div>
    );
  }

  if (creatorSlug && (sfError || !storefront || !storefront.has_creator_store)) {
    return <StorefrontUnavailableState slug={creatorSlug} />;
  }

  return (
    <div className="cr-demo-page">
      {/* ── 1. Top Navigation Bar (100% Creator Branded) ── */}
      <header className="cr-demo-topbar">
        {/* Left: Back & Creator Brand Badge */}
        <div className="cr-demo-topbar-left">
          <Link to={backUrl} className="cr-demo-back-btn">
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Back to Store</span>
          </Link>

          <div className="cr-demo-divider" />

          <Link to={`/creator/${creatorSlug}`} className="cr-demo-brand-pill">
            <div className="cr-demo-brand-logo">
              {storefront?.logo_url ? (
                <img src={storefront.logo_url} alt={brandName} />
              ) : (
                <Store className="w-3.5 h-3.5 text-[#f94406]" />
              )}
            </div>
            <span className="font-semibold text-xs text-[#111111]">{brandName}</span>
          </Link>

          <div className="cr-demo-title-group">
            <span className="cr-demo-title">{template?.title || templateSlug}</span>
            <span className="cr-demo-badge-live">Live Demo</span>
            {template?.framework && (
              <span className="cr-demo-badge-framework">{template.framework}</span>
            )}
          </div>
        </div>

        {/* Center: Device Switcher */}
        <div className="cr-demo-topbar-center">
          <div className="cr-demo-device-tabs">
            <button
              type="button"
              onClick={() => setDevice("desktop")}
              className={`cr-demo-device-btn ${device === "desktop" ? "active" : ""}`}
            >
              <Monitor className="w-3.5 h-3.5" />
              <span>Desktop</span>
            </button>
            <button
              type="button"
              onClick={() => setDevice("laptop")}
              className={`cr-demo-device-btn ${device === "laptop" ? "active" : ""}`}
            >
              <Laptop className="w-3.5 h-3.5" />
              <span>Laptop</span>
            </button>
            <button
              type="button"
              onClick={() => setDevice("tablet")}
              className={`cr-demo-device-btn ${device === "tablet" ? "active" : ""}`}
            >
              <Tablet className="w-3.5 h-3.5" />
              <span>Tablet</span>
            </button>
            <button
              type="button"
              onClick={() => setDevice("mobile")}
              className={`cr-demo-device-btn ${device === "mobile" ? "active" : ""}`}
            >
              <Smartphone className="w-3.5 h-3.5" />
              <span>Mobile</span>
            </button>
          </div>

          <button
            type="button"
            onClick={handleRefresh}
            disabled={isDemoExpired}
            className="cr-demo-refresh-btn"
            title="Reload Demo"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? "animate-spin" : ""}`} />
          </button>
        </div>

        {/* Right: Price & Creator Buy CTA */}
        <div className="cr-demo-topbar-right">
          <span className="text-xs text-[#71717a]" title="Demo time remaining">
            {isDemoExpired ? "Demo ended" : formatTime(remaining)}
          </span>
          <span className="cr-demo-price">${effectivePrice}</span>
          {storefront?.is_bank_connected === false ? (
            <button
              type="button"
              disabled
              className="cr-demo-buy-btn opacity-60 cursor-not-allowed bg-amber-50 text-amber-800 border border-amber-200 text-xs px-3"
              title="Purchases temporarily paused: Creator bank account not yet linked"
            >
              <span>Purchases Paused</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={handleBuyNow}
              className="cr-demo-buy-btn"
            >
              <Zap className="w-3.5 h-3.5 fill-current" />
              <span>Buy Template</span>
            </button>
          )}
        </div>
      </header>

      {sessionToken && remaining > 0 && remaining <= 60 && !isDemoExpired && (
        <div className="cr-demo-runtime-warning" role="status" aria-live="polite">
          This demo ends in {formatTime(remaining)}. Leaving this page or reaching zero closes the preview session and clears its temporary browser state.
        </div>
      )}

      {/* ── 2. Viewport Canvas & Iframe ── */}
      <main className="cr-demo-viewport">
        {isLoading && livePreviewUrl && (
          <div className="cr-demo-loading">
            <RefreshCw className="w-6 h-6 animate-spin text-[#f94406]" />
            <span className="cr-demo-loading-text">Loading Live Interactive Website…</span>
          </div>
        )}

        <DeviceFrameShell device={device} blurred={isDemoExpired}>
          {livePreviewUrl ? (
            <iframe
              key={iframeKey}
              src={livePreviewUrl}
              title={`${template?.title || templateSlug} Demo`}
              className="cr-demo-iframe block w-full h-full border-none bg-white"
              sandbox="allow-scripts allow-forms allow-popups allow-modals allow-same-origin"
              onLoad={() => setIsLoading(false)}
            />
          ) : isDemoExpired ? (
            <div className="flex flex-col items-center justify-center w-full h-full text-[#52525b] gap-3" role="status">
              <span>This demo has ended. Its preview session is closed.</span>
              <Link to={backUrl} className="cr-demo-back-btn">Return to Template</Link>
            </div>
          ) : previewError ? (
            <div className="flex flex-col items-center justify-center w-full h-full text-[#52525b] gap-3" role="alert">
              <span>{previewError}</span>
              <button type="button" className="cr-demo-back-btn" onClick={handleRefresh}>Try again</button>
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center w-full h-full text-[#71717a] gap-3">
              <span>Preview not available</span>
              <Link to={backUrl} className="cr-demo-back-btn">
                Return to Template
              </Link>
            </div>
          )}
        </DeviceFrameShell>
      </main>
    </div>
  );
}
