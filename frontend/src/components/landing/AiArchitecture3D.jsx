import { useEffect, useRef, useState } from "react";
import {
  Search,
  Layers,
  Palette,
  Code2,
  Sparkles,
  SlidersHorizontal,
  LayoutTemplate,
  Eye,
  ShieldCheck,
  Store,
  CreditCard,
  Download,
} from "lucide-react";
import "./AiArchitecture3D.css";

/* ── Content (unchanged from v1) ─────────────────────────────── */
const TEMPLATE_TILES = [
  { id: "search", label: "Smart Search", sub: "Semantic Match", pos: "tl", icon: Search },
  { id: "nextjs", label: "Next.js & React", sub: "SSR & SPA Kits", pos: "tr", icon: Layers },
  { id: "vue", label: "Vue & Svelte", sub: "Multi-Page", pos: "bl", icon: Palette },
  { id: "html5", label: "HTML5 Verified", sub: "Clean Code", pos: "br", icon: Code2 },
];

const SMART_FILL_TILES = [
  { id: "copy", label: "Smart Copy", sub: "AI Smart Fill", pos: "tl", icon: Sparkles },
  { id: "tokens", label: "Theme Tokens", sub: "Brand Colors", pos: "tr", icon: SlidersHorizontal },
  { id: "layouts", label: "Page Layouts", sub: "Visual Edit", pos: "bl", icon: LayoutTemplate },
  { id: "preview", label: "Live Preview", sub: "Real-Time Sync", pos: "br", icon: Eye },
];

const CLOUD_ENGINE_NODES = [
  { id: "n1", label: "Build", role: "agent" },
  { id: "n2", label: "7d Trial", role: "agent" },
  { id: "n3", label: "Domain", role: "agent" },
  { id: "n4", label: "Edge TLS", role: "agent" },
  { id: "core", label: "SITE CORE", role: "core" },
  { id: "n5", label: "CDN Edge", role: "agent" },
  { id: "n6", label: "DNS", role: "agent" },
  { id: "n7", label: "Backups", role: "agent" },
  { id: "n8", label: "Go Live", role: "agent" },
];

const SCALE_OUTPUT_TILES = [
  { id: "autoheal", label: "Auto-Heal", sub: "Site Doctor", pos: "tl", icon: ShieldCheck },
  { id: "export", label: "Code Export", sub: "Full Source", pos: "tr", icon: Download },
  { id: "resell", label: "Creator Shop", sub: "Resell Sites", pos: "bl", icon: Store },
  { id: "payments", label: "Stripe / UPI", sub: "Global Pay", pos: "br", icon: CreditCard },
];

/* ── Growth narrative shown in the caption ───────────────────── */
const STEPS = [
  {
    id: "seed",
    stage: "Seed",
    title: "Pick a verified template",
    desc: "Search by meaning and start from clean, production-ready kits.",
  },
  {
    id: "sprout",
    stage: "Sprout",
    title: "Personalize with Smart Fill",
    desc: "Site Studio AI writes your copy and applies brand colors while you watch the preview.",
  },
  {
    id: "canopy",
    stage: "Canopy",
    title: "Launch to cloud & custom domains",
    desc: "Build, domain, TLS and CDN are wired up for you, then you go live.",
  },
  {
    id: "harvest",
    stage: "Harvest",
    title: "Auto-Heal, scale, or resell",
    desc: "Site Doctor keeps it healthy. Export the code, resell sites, get paid.",
  },
];

/* ── Ambient particles (deterministic, so SSR matches client) ── */
const LEAF_COLORS = ["#4cc16f", "#9bdc5a", "#f0b13c", "#2f9a5c"];
const LEAVES = Array.from({ length: 7 }, (_, i) => ({
  x: `${((i * 17 + 8) % 84) + 6}%`,
  d: `${-(i * 2.4)}s`,
  t: `${11 + (i % 3) * 2.5}s`,
  sz: `${13 + (i % 3) * 4}px`,
  c: LEAF_COLORS[i % LEAF_COLORS.length],
  drift: `${(i % 2 ? 1 : -1) * (30 + i * 9)}px`,
}));
const FIREFLIES = Array.from({ length: 10 }, (_, i) => ({
  x: `${((i * 37 + 11) % 88) + 5}%`,
  y: `${((i * 53 + 17) % 62) + 22}%`,
  d: `${-(i * 0.9)}s`,
  t: `${6 + (i % 4) * 1.6}s`,
  sz: `${3 + (i % 3)}px`,
}));

const CYCLE_MS = 4200;
const MANUAL_MS = 6500;

/* ── Small building blocks ───────────────────────────────────── */
function SlabDepthSlices({ count = 4 }) {
  return (
    <div className="ai3d-slab-depth" aria-hidden="true">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="ai3d-slab-slice" style={{ "--slice-idx": i + 1 }} />
      ))}
    </div>
  );
}

function getLayerStateClass(layerIdx, activeIdx) {
  if (layerIdx < activeIdx) return "is-hidden-above";
  if (layerIdx === activeIdx) return "is-active-layer";
  return `is-below-${layerIdx - activeIdx}`;
}

function Tiles({ items, variant, iconTone = "", stagger = 0.3 }) {
  return (
    <div className="ai3d-tiles-quad">
      {items.map((tile, idx) => {
        const Icon = tile.icon;
        return (
          <div
            key={tile.id}
            className={`ai3d-tile ai3d-tile-${variant} is-${tile.pos}`}
            style={{ "--tile-delay": `${idx * stagger}s` }}
          >
            <div className="ai3d-tile-extrude" aria-hidden="true" />
            <div className="ai3d-tile-cap">
              <div className="ai3d-tile-content">
                <span className={`ai3d-tile-icon ${iconTone}`}>
                  <Icon size={14} strokeWidth={2.2} />
                </span>
                <span className="ai3d-tile-label">{tile.label}</span>
                <span className="ai3d-tile-sub">{tile.sub}</span>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

/* Shared gradients for the plants (rendered once, zero-size) */
function PlantDefs() {
  return (
    <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="ai3d-g-leaf" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#d4f58a" />
          <stop offset="1" stopColor="#2f9a5c" />
        </linearGradient>
        <linearGradient id="ai3d-g-leaf-deep" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#7fd37a" />
          <stop offset="1" stopColor="#1f7a46" />
        </linearGradient>
        <linearGradient id="ai3d-g-trunk" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#a8773f" />
          <stop offset="1" stopColor="#6b4524" />
        </linearGradient>
        <radialGradient id="ai3d-g-fruit" cx="0.35" cy="0.3" r="0.8">
          <stop offset="0" stopColor="#fff2b0" />
          <stop offset="0.5" stopColor="#f6b73c" />
          <stop offset="1" stopColor="#d9791a" />
        </radialGradient>
      </defs>
    </svg>
  );
}

/* Seed: a tiny shoot breaking through a soil mound */
function SeedPlant() {
  return (
    <div className="ai3d-plant ai3d-plant--seed" aria-hidden="true">
      <svg className="ai3d-plant-svg" viewBox="0 0 64 72">
        <ellipse cx="32" cy="68" rx="22" ry="4.5" fill="rgba(60,40,20,.35)" />
        <path d="M8 68 Q32 44 56 68Z" fill="#8f6339" />
        <path d="M16 68 Q32 52 48 68Z" fill="#a8773f" />
        <path className="ai3d-stem" d="M32 56 C32 50 32 46 32 40" />
        <path d="M32 46 C23 46 17 40 17 32 C26 32 32 38 32 46Z" fill="url(#ai3d-g-leaf)" />
        <path d="M32 40 C40 40 46 35 46 27 C38 27 32 32 32 40Z" fill="url(#ai3d-g-leaf-deep)" />
      </svg>
    </div>
  );
}

/* Sprout: a sapling with four leaves */
function SaplingPlant() {
  return (
    <div className="ai3d-plant" aria-hidden="true">
      <svg className="ai3d-plant-svg" viewBox="0 0 64 72">
        <ellipse cx="32" cy="69" rx="16" ry="3.5" fill="rgba(10,50,25,.35)" />
        <path className="ai3d-stem" d="M32 68 C31 54 33 44 32 26" />
        <path d="M32 58 C20 59 11 52 9 41 C21 40 31 46 32 58Z" fill="url(#ai3d-g-leaf-deep)" />
        <path d="M32 50 C43 50 53 44 55 33 C43 32 33 38 32 50Z" fill="url(#ai3d-g-leaf)" />
        <path d="M32 38 C23 38 16 32 15 22 C24 22 31 27 32 38Z" fill="url(#ai3d-g-leaf)" />
        <path d="M32 28 C39 27 46 22 46 13 C38 13 32 18 32 28Z" fill="url(#ai3d-g-leaf-deep)" />
      </svg>
    </div>
  );
}

/* Harvest: a full tree heavy with fruit */
function HarvestTree() {
  return (
    <div className="ai3d-plant ai3d-plant--tree" aria-hidden="true">
      <svg className="ai3d-plant-svg" viewBox="0 0 64 72">
        <ellipse cx="32" cy="69" rx="20" ry="4" fill="rgba(80,50,10,.35)" />
        <path d="M28 70 L29 46 Q32 40 35 46 L36 70Z" fill="url(#ai3d-g-trunk)" />
        <circle cx="21" cy="36" r="12" fill="url(#ai3d-g-leaf-deep)" />
        <circle cx="43" cy="36" r="12" fill="url(#ai3d-g-leaf-deep)" />
        <circle cx="32" cy="26" r="16" fill="url(#ai3d-g-leaf)" />
        <circle cx="32" cy="38" r="12" fill="url(#ai3d-g-leaf)" />
        <circle cx="25" cy="24" r="3.2" fill="url(#ai3d-g-fruit)" />
        <circle cx="39" cy="20" r="3.2" fill="url(#ai3d-g-fruit)" />
        <circle cx="33" cy="33" r="3.2" fill="url(#ai3d-g-fruit)" />
        <circle cx="19" cy="38" r="3" fill="url(#ai3d-g-fruit)" />
        <circle cx="46" cy="36" r="3" fill="url(#ai3d-g-fruit)" />
      </svg>
    </div>
  );
}

function Layer({ idx, focused, name, label, slices = 4, floatClass = "", onHover, onSelect, children }) {
  const select = () => onSelect(idx);
  return (
    <div
      className={`ai3d-layer ai3d-layer-${name} ${getLayerStateClass(idx, focused)}`}
      role="button"
      tabIndex={idx < focused ? -1 : 0}
      aria-label={label}
      aria-pressed={idx === focused}
      onMouseEnter={() => onHover(idx)}
      onMouseLeave={() => onHover(-1)}
      onFocus={() => onHover(idx)}
      onBlur={() => onHover(-1)}
      onClick={select}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          select();
        }
      }}
    >
      <div className={`ai3d-layer-float ${floatClass}`}>
        <SlabDepthSlices count={slices} />
        <div className={`ai3d-slab-face ai3d-face-${name}`}>
          {children}
          <div className="ai3d-sheen" aria-hidden="true" />
          <div className="ai3d-veil" aria-hidden="true" />
        </div>
      </div>
    </div>
  );
}

/* ── Main component (same props as v1) ───────────────────────── */
export default function AiArchitecture3D({
  activeStep = 0,
  isPaused = false,
  onSelectStep,
  onAutoCycleStep,
}) {
  const rootRef = useRef(null);
  const worldRef = useRef(null);
  const autoCycleRef = useRef(onAutoCycleStep);
  const tilt = useRef({ tx: 0, tz: 0, cx: 0, cz: 0, raf: 0 });

  const [hoveredLayer, setHoveredLayer] = useState(-1);
  const [inView, setInView] = useState(false);
  const [cycleMs, setCycleMs] = useState(CYCLE_MS);
  const [cycleTick, setCycleTick] = useState(0);
  const [reduced, setReduced] = useState(
    () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );

  autoCycleRef.current = onAutoCycleStep;

  const focusedLayer = hoveredLayer >= 0 ? hoveredLayer : activeStep;
  const running = inView && !reduced && !isPaused && hoveredLayer < 0;

  // Track reduced-motion changes
  useEffect(() => {
    if (typeof window === "undefined") return undefined;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const onChange = () => setReduced(mq.matches);
    mq.addEventListener?.("change", onChange);
    return () => mq.removeEventListener?.("change", onChange);
  }, []);

  // Start only when visible
  useEffect(() => {
    const el = rootRef.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      setInView(true);
      return undefined;
    }
    const obs = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting), {
      threshold: 0.2,
    });
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  // Auto-advance. One timer per step, so the progress bar is always exact.
  useEffect(() => {
    if (!running) return undefined;
    const timer = setTimeout(() => {
      setCycleMs(CYCLE_MS);
      setCycleTick((n) => n + 1);
      autoCycleRef.current?.();
    }, cycleMs);
    return () => clearTimeout(timer);
  }, [running, activeStep, cycleMs, cycleTick]);

  // Pointer parallax: eased tilt written straight to the DOM (no re-renders)
  useEffect(() => () => cancelAnimationFrame(tilt.current.raf), []);

  const paintTilt = () => {
    const t = tilt.current;
    t.cx += (t.tx - t.cx) * 0.09;
    t.cz += (t.tz - t.cz) * 0.09;
    if (worldRef.current) {
      worldRef.current.style.transform = `rotateX(${(58 + t.cx).toFixed(2)}deg) rotateZ(${(-45 + t.cz).toFixed(2)}deg)`;
    }
    const settled = Math.abs(t.tx - t.cx) < 0.01 && Math.abs(t.tz - t.cz) < 0.01;
    t.raf = settled ? 0 : requestAnimationFrame(paintTilt);
  };

  const setTiltTarget = (tx, tz) => {
    if (reduced) return;
    const t = tilt.current;
    t.tx = tx;
    t.tz = tz;
    if (!t.raf) t.raf = requestAnimationFrame(paintTilt);
  };

  const handlePointerMove = (e) => {
    if (e.pointerType === "touch") return;
    const rect = rootRef.current?.getBoundingClientRect();
    if (!rect) return;
    const nx = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
    const ny = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
    setTiltTarget(-ny * 7, nx * 10);
  };

  const handleLayerSelect = (step) => {
    setHoveredLayer(-1);
    setCycleMs(MANUAL_MS);
    setCycleTick((n) => n + 1);
    onSelectStep?.(step);
  };

  const current = STEPS[focusedLayer] ?? STEPS[0];

  return (
    <div
      ref={rootRef}
      className="ai3d-root"
      role="region"
      aria-label="3D exploded-layer workflow: a site grows from a template seed, through Smart Fill and cloud launch, to a harvest of Auto-Heal, export and payments"
      style={{ "--ai3d-cycle": `${cycleMs}ms` }}
      onPointerMove={handlePointerMove}
      onPointerLeave={() => setTiltTarget(0, 0)}
    >
      <PlantDefs />
      <div className="ai3d-ambient-backdrop" aria-hidden="true" />
      <div className="ai3d-sunbeam" aria-hidden="true" />

      <div className="ai3d-stage">
        <div className="ai3d-iso-camera">
          <div ref={worldRef} className="ai3d-iso-world">
            <div className="ai3d-floor-shadow" aria-hidden="true" />

            {/* Vines carrying pollen and sap between layers */}
            <div className="ai3d-conduits" aria-hidden="true">
              <div className="ai3d-conduit ai3d-conduit-center">
                <span className="ai3d-particle ai3d-p1" />
                <span className="ai3d-particle ai3d-p2" />
              </div>
              <div className="ai3d-conduit ai3d-conduit-left">
                <span className="ai3d-particle ai3d-p3" />
              </div>
              <div className="ai3d-conduit ai3d-conduit-right">
                <span className="ai3d-particle ai3d-p4" />
              </div>
            </div>

            {/* 4 · Harvest */}
            <Layer
              idx={3}
              name="output"
              focused={focusedLayer}
              slices={5}
              floatClass="ai3d-float-delay-3"
              label="Step 4: Auto-Heal, scale, or resell"
              onHover={setHoveredLayer}
              onSelect={handleLayerSelect}
            >
              <div className="ai3d-output-grid" aria-hidden="true" />
              <svg className="ai3d-circuit-svg" viewBox="0 0 260 260" fill="none" aria-hidden="true">
                <path
                  d="M130 130 L52 52 M130 130 L208 52 M130 130 L52 208 M130 130 L208 208"
                  className="ai3d-trace ai3d-trace-blue"
                />
                <circle cx="130" cy="130" r="22" className="ai3d-hub-ring" />
              </svg>
              <Tiles items={SCALE_OUTPUT_TILES} variant="output" iconTone="is-blue" stagger={0.35} />
              <HarvestTree />
            </Layer>

            {/* 3 · Canopy */}
            <Layer
              idx={2}
              name="engine"
              focused={focusedLayer}
              slices={5}
              floatClass="ai3d-float-delay-2"
              label="Step 3: Launch to cloud and custom domains"
              onHover={setHoveredLayer}
              onSelect={handleLayerSelect}
            >
              <svg className="ai3d-circuit-svg" viewBox="0 0 260 260" fill="none" aria-hidden="true">
                <rect x="34" y="34" width="192" height="192" rx="18" className="ai3d-trace-frame" />
                <path
                  d="M130 130 L48 48 M130 130 L130 42 M130 130 L212 48 M130 130 L42 130 M130 130 L218 130 M130 130 L48 212 M130 130 L130 218 M130 130 L212 212"
                  className="ai3d-trace ai3d-trace-neural"
                />
              </svg>
              <div className="ai3d-engine-matrix">
                {CLOUD_ENGINE_NODES.map((node, idx) =>
                  node.role === "core" ? (
                    <div key={node.id} className="ai3d-core-cell">
                      <div className="ai3d-core-halo" aria-hidden="true" />
                      <div className="ai3d-core-pedestal" aria-hidden="true" />
                      <div className="ai3d-core-die">
                        <div className="ai3d-core-ring" aria-hidden="true" />
                        <div className="ai3d-core-emblem" aria-hidden="true">
                          <span className="ai3d-core-dot" />
                          <span className="ai3d-core-dot" />
                          <span className="ai3d-core-dot" />
                          <span className="ai3d-core-dot" />
                        </div>
                        <span className="ai3d-core-text">{node.label}</span>
                      </div>
                    </div>
                  ) : (
                    <div
                      key={node.id}
                      className="ai3d-agent-cell"
                      style={{ "--tile-delay": `${idx * 0.25}s` }}
                    >
                      <div className="ai3d-agent-depth" aria-hidden="true" />
                      <div className="ai3d-agent-cap">
                        <span className="ai3d-agent-leaf" aria-hidden="true" />
                        <span className="ai3d-agent-label">{node.label}</span>
                      </div>
                    </div>
                  )
                )}
              </div>
            </Layer>

            {/* 2 · Sprout */}
            <Layer
              idx={1}
              name="processing"
              focused={focusedLayer}
              floatClass="ai3d-float-delay-1"
              label="Step 2: Personalize with Smart Fill"
              onHover={setHoveredLayer}
              onSelect={handleLayerSelect}
            >
              <div className="ai3d-lens-aperture" aria-hidden="true">
                <span className="ai3d-aperture-ring" />
              </div>
              <svg className="ai3d-circuit-svg" viewBox="0 0 260 260" fill="none" aria-hidden="true">
                <path
                  d="M54 54 L106 106 M206 54 L154 106 M54 206 L106 154 M206 206 L154 154"
                  className="ai3d-trace ai3d-trace-purple"
                />
              </svg>
              <Tiles items={SMART_FILL_TILES} variant="processing" iconTone="is-purple" stagger={0.3} />
              <SaplingPlant />
            </Layer>

            {/* 1 · Seed */}
            <Layer
              idx={0}
              name="input"
              focused={focusedLayer}
              label="Step 1: Pick a verified template"
              onHover={setHoveredLayer}
              onSelect={handleLayerSelect}
            >
              <div className="ai3d-seed-aperture" aria-hidden="true" />
              <Tiles items={TEMPLATE_TILES} variant="input" stagger={0.4} />
              <SeedPlant />
            </Layer>
          </div>
        </div>

        {/* Falling leaves + fireflies */}
        <div className="ai3d-flora" aria-hidden="true">
          {LEAVES.map((l, i) => (
            <span
              key={`leaf-${i}`}
              className="ai3d-leaf"
              style={{ "--x": l.x, "--d": l.d, "--t": l.t, "--sz": l.sz, "--c": l.c, "--drift": l.drift }}
            >
              <svg viewBox="0 0 24 24">
                <path d="M4 20C4 10 10 4 20 4c0 10-6 16-16 16z" />
              </svg>
            </span>
          ))}
          {FIREFLIES.map((f, i) => (
            <span
              key={`ff-${i}`}
              className="ai3d-firefly"
              style={{ "--x": f.x, "--y": f.y, "--d": f.d, "--t": f.t, "--sz": f.sz }}
            />
          ))}
        </div>
      </div>

      {/* Caption + progress */}
      <div className="ai3d-caption" aria-live="polite">
        <div className="ai3d-caption-body" key={focusedLayer}>
          <div className="ai3d-caption-stage">{current.stage}</div>
          <div className="ai3d-caption-title">{current.title}</div>
          <p className="ai3d-caption-desc">{current.desc}</p>
        </div>

        <div className="ai3d-steps">
          {STEPS.map((s, i) => (
            <button
              key={s.id}
              type="button"
              className={`ai3d-step${i === focusedLayer ? " is-active" : ""}${i < focusedLayer ? " is-done" : ""}`}
              aria-label={`Step ${i + 1}: ${s.title}`}
              aria-current={i === focusedLayer ? "step" : undefined}
              onClick={() => handleLayerSelect(i)}
            >
              <span
                key={`${i}-${cycleMs}-${cycleTick}-${running}`}
                className={`ai3d-step-fill${i === focusedLayer && running ? " is-running" : ""}`}
              />
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}