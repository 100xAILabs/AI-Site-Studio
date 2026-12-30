import React, { useEffect, useMemo, useRef, useState } from "react";
import { cn } from "@/lib/utils";

/**
 * Shared responsive hardware bezel + width-first viewport scaler for Live Demo & Creator Demo.
 * Keeps dedicated non-overlapping status strips above the iframe so notches never cover site headers.
 */
export function computeDeviceMetrics(device, stageWidth, stageHeight, zoom = 1) {
  const sw = Math.max(0, Number(stageWidth) || 0);
  const sh = Math.max(0, Number(stageHeight) || 0);
  const cleanZoom = Number(zoom) || 1;

  if (device === "mobile") {
    const outerW = 413; // 393px screen + 20px bezel
    const fitScale = sw > 0 ? Math.min(1, Math.max(0.35, (sw - 24) / outerW)) : 1;
    const availH = sh > 0 ? Math.floor((sh - 28) / Math.max(fitScale, 0.35)) : 872;
    const outerH = Math.max(580, Math.min(872, availH));
    const screenH = outerH - 20;
    const effectiveScale = Number((fitScale * cleanZoom).toFixed(4));
    return { screenW: 393, screenH, outerW, outerH, fitScale, effectiveScale, isFluid: false };
  }
  if (device === "tablet") {
    const outerW = 796; // 768px screen + 28px bezel
    const fitScale = sw > 0 ? Math.min(1, Math.max(0.4, (sw - 24) / outerW)) : 1;
    const availH = sh > 0 ? Math.floor((sh - 28) / Math.max(fitScale, 0.4)) : 1052;
    const outerH = Math.max(600, Math.min(1052, availH));
    const screenH = outerH - 28;
    const effectiveScale = Number((fitScale * cleanZoom).toFixed(4));
    return { screenW: 768, screenH, outerW, outerH, fitScale, effectiveScale, isFluid: false };
  }
  if (device === "laptop") {
    const outerW = 1048; // 1024px screen + 24px bezel
    const fitScale = sw > 0 ? Math.min(1, Math.max(0.35, (sw - 24) / outerW)) : 1;
    const availH = sh > 0 ? Math.floor((sh - 28) / Math.max(fitScale, 0.35)) : 668;
    const screenH = Math.max(520, Math.min(680, availH - 28));
    const outerH = screenH + 28;
    const effectiveScale = Number((fitScale * cleanZoom).toFixed(4));
    return { screenW: 1024, screenH, outerW, outerH, fitScale, effectiveScale, isFluid: false };
  }

  // Desktop: always ensure at least 1280px inside the iframe so desktop grids & navbars never collapse
  if (sw > 0 && sw < 1280) {
    const screenW = 1280;
    const fitScale = Math.max(0.35, sw / screenW);
    const effectiveScale = Number((fitScale * cleanZoom).toFixed(4));
    const screenH = sh > 0 ? Math.max(640, Math.ceil(sh / effectiveScale)) : 760;
    return { screenW, screenH, outerW: screenW, outerH: screenH, fitScale, effectiveScale, isFluid: false };
  }
  if (cleanZoom !== 1 && sw > 0 && sh > 0) {
    const screenW = Math.max(1280, Math.ceil(sw / cleanZoom));
    const screenH = Math.max(640, Math.ceil(sh / cleanZoom));
    return { screenW, screenH, outerW: screenW, outerH: screenH, fitScale: 1, effectiveScale: cleanZoom, isFluid: false };
  }
  return {
    screenW: sw || 1280,
    screenH: sh || 760,
    outerW: sw || 1280,
    outerH: sh || 760,
    fitScale: 1,
    effectiveScale: 1,
    isFluid: true,
  };
}

export default function DeviceFrameShell({
  device = "desktop",
  blurred = false,
  children,
}) {
  const stageRef = useRef(null);
  const [stageSize, setStageSize] = useState({ width: 0, height: 0 });
  const [isNarrowHost, setIsNarrowHost] = useState(() =>
    typeof window !== "undefined" ? window.innerWidth < 640 : false
  );

  useEffect(() => {
    const el = stageRef.current;
    if (!el) return undefined;
    const measure = () => {
      const w = Math.floor(el.clientWidth || 0);
      const h = Math.floor(el.clientHeight || 0);
      setIsNarrowHost(typeof window !== "undefined" ? window.innerWidth < 640 : false);
      setStageSize((prev) => (prev.width === w && prev.height === h ? prev : { width: w, height: h }));
    };
    measure();
    const rafId = typeof requestAnimationFrame !== "undefined" ? requestAnimationFrame(measure) : null;
    let ro = null;
    if (typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(measure);
      ro.observe(el);
    }
    window.addEventListener("resize", measure);
    return () => {
      if (rafId !== null && typeof cancelAnimationFrame !== "undefined") cancelAnimationFrame(rafId);
      if (ro) ro.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [device]);

  const metrics = useMemo(
    () => computeDeviceMetrics(device, stageSize.width, stageSize.height, 1),
    [device, stageSize.width, stageSize.height]
  );

  // On actual phones (< 640px), show edge-to-edge native framing cleanly
  const edgeToEdge = isNarrowHost || (metrics.isFluid && device === "desktop");

  return (
    <div
      ref={stageRef}
      className={cn(
        "w-full h-full flex flex-col overflow-auto transition-all duration-300",
        edgeToEdge
          ? "items-stretch justify-start p-0 overflow-hidden"
          : metrics.outerW * metrics.effectiveScale > Math.max(0, (stageSize.width || 9999) - 24)
          ? "items-start justify-start py-4 px-3"
          : "items-center justify-center py-4 px-3",
        blurred && "demo-frame-blurred"
      )}
    >
      <div
        className="relative mx-auto shrink-0 transition-all duration-200"
        style={
          edgeToEdge
            ? { width: "100%", height: "100%" }
            : {
                width: `${Math.round(metrics.outerW * metrics.effectiveScale)}px`,
                height: `${Math.round(metrics.outerH * metrics.effectiveScale)}px`,
              }
        }
      >
        <div
          className={cn(
            "relative flex flex-col select-none transition-all duration-200",
            !edgeToEdge && device === "mobile" && "bg-[#181d28] p-[10px] rounded-[52px] shadow-[0_25px_70px_-15px_rgba(0,0,0,0.85),0_0_0_1px_rgba(255,255,255,0.12),inset_0_0_0_2px_rgba(0,0,0,0.5)]",
            !edgeToEdge && device === "tablet" && "bg-[#181d28] p-[14px] rounded-[38px] shadow-[0_25px_70px_-15px_rgba(0,0,0,0.85),0_0_0_1px_rgba(255,255,255,0.1)]",
            !edgeToEdge && device === "laptop" && "bg-[#0f172a] p-[10px] pb-0 rounded-t-2xl border-[2px] border-b-0 border-[#334155] shadow-2xl",
            (edgeToEdge || device === "desktop") && "rounded-none border-0 shadow-none overflow-hidden bg-white"
          )}
          style={
            edgeToEdge
              ? { width: "100%", height: "100%" }
              : {
                  width: `${metrics.outerW}px`,
                  height: `${metrics.outerH}px`,
                  transform: metrics.effectiveScale !== 1 ? `scale(${metrics.effectiveScale})` : undefined,
                  transformOrigin: "top left",
                }
          }
        >
          {!edgeToEdge && device === "mobile" && (
            <>
              <div className="absolute -left-[12px] top-[115px] w-[3px] h-[26px] bg-slate-600 rounded-l-sm pointer-events-none" />
              <div className="absolute -left-[12px] top-[155px] w-[3px] h-[48px] bg-slate-600 rounded-l-sm pointer-events-none" />
              <div className="absolute -left-[12px] top-[215px] w-[3px] h-[48px] bg-slate-600 rounded-l-sm pointer-events-none" />
              <div className="absolute -right-[12px] top-[165px] w-[3px] h-[72px] bg-slate-600 rounded-r-sm pointer-events-none" />
            </>
          )}

          {!edgeToEdge && device === "laptop" && (
            <div className="absolute top-0 left-1/2 -translate-x-1/2 w-24 h-4 bg-black rounded-b-lg flex items-center justify-center gap-2 z-30 pointer-events-none">
              <span className="w-2 h-2 rounded-full bg-[#111] border border-[#222]" />
              <span className="w-1 h-1 rounded-full bg-emerald-500/80 shadow-[0_0_4px_#10b981]" />
            </div>
          )}

          <div
            className={cn(
              "relative w-full overflow-hidden flex flex-col transition-all duration-300",
              !edgeToEdge && device === "mobile" && "h-full bg-black rounded-[42px] border border-white/5 shadow-inner",
              !edgeToEdge && device === "tablet" && "h-full bg-black rounded-[24px] border border-white/5 shadow-inner",
              !edgeToEdge && device === "laptop" && "rounded-t-md bg-white shadow-inner",
              (edgeToEdge || device === "desktop") && "h-full w-full bg-white rounded-none border-0 shadow-none"
            )}
            style={!edgeToEdge && device === "laptop" ? { height: `${metrics.screenH}px` } : undefined}
          >
            {!edgeToEdge && device === "mobile" && (
              <div className="relative h-9 shrink-0 px-6 flex items-center justify-between text-white/90 text-[11px] font-semibold tracking-tight select-none bg-black border-b border-white/10">
                <span>9:41</span>
                <div className="w-[104px] h-[22px] bg-[#090d16] rounded-full border border-white/15 flex items-center justify-between px-3 shadow-inner">
                  <span className="w-2 h-2 rounded-full bg-[#1e293b]" />
                  <span className="w-1.5 h-1.5 rounded-full bg-[#14532d]" />
                </div>
                <div className="flex items-center gap-1.5 text-white/80">
                  <span className="text-[10px]">5G</span>
                  <div className="w-4 h-2.5 border border-white/80 rounded-sm p-[1px] flex items-center">
                    <div className="w-full h-full bg-white rounded-2xs" />
                  </div>
                </div>
              </div>
            )}

            {!edgeToEdge && device === "tablet" && (
              <div className="relative h-7 shrink-0 px-5 flex items-center justify-between text-white/85 text-[11px] font-semibold tracking-tight select-none bg-black border-b border-white/10">
                <span>iPad &bull; 9:41 AM</span>
                <div className="w-2.5 h-2.5 rounded-full bg-[#0f172a] border border-white/20" />
                <div className="flex items-center gap-1.5">
                  <span className="text-[10px]">100%</span>
                  <div className="w-4 h-2.5 border border-white/80 rounded-sm p-[1px] flex items-center">
                    <div className="w-full h-full bg-emerald-400 rounded-2xs" />
                  </div>
                </div>
              </div>
            )}

            <div className="w-full flex-1 min-h-0 overflow-hidden bg-white">
              {children}
            </div>

            {!edgeToEdge && device === "mobile" && (
              <div className="h-4 shrink-0 bg-black flex items-center justify-center pointer-events-none">
                <div className="w-32 h-1 bg-white/50 rounded-full" />
              </div>
            )}

            {!edgeToEdge && device === "tablet" && (
              <div className="h-3 shrink-0 bg-black flex items-center justify-center pointer-events-none">
                <div className="w-40 h-1 bg-white/40 rounded-full" />
              </div>
            )}
          </div>

          {!edgeToEdge && device === "laptop" && (
            <div className="relative w-[104%] -ml-[2%] h-4 bg-gradient-to-b from-[#334155] via-[#1e293b] to-[#0f172a] rounded-b-xl border-t border-[#475569] shadow-2xl flex items-center justify-center pointer-events-none">
              <div className="w-24 h-1.5 bg-[#475569] rounded-full shadow-inner -mt-1" />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
