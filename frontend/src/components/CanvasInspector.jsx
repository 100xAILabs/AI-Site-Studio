import React, { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

const ROLES = {
  "--bg-canvas": "Page background",
  "--bg-surface": "Card surface",
  "--text-main": "Main text",
  "--text-muted": "Muted text",
  "--btn-primary-bg": "Primary button",
  "--btn-primary-fg": "Button text",
  "--btn-secondary-bg": "Secondary button",
  "--accent": "Accent",
  "--navbar-bg": "Navbar",
  "--footer-bg": "Footer",
};

const DEFAULT_TOKENS = {
  "--bg-canvas": "#ffffff",
  "--bg-surface": "#f8fafc",
  "--text-main": "#0f172a",
  "--text-muted": "#64748b",
  "--btn-primary-bg": "#4f46e5",
  "--btn-primary-fg": "#ffffff",
  "--btn-secondary-bg": "#f1f5f9",
  "--accent": "#4f46e5",
  "--navbar-bg": "#ffffff",
  "--footer-bg": "#0f172a",
};

const FONT_OPTIONS = [
  "Inter",
  "Plus Jakarta Sans",
  "Poppins",
  "DM Sans",
  "Outfit",
  "Space Grotesk",
  "Playfair Display",
  "Merriweather",
  "Lora",
  "Montserrat",
  "Raleway",
  "JetBrains Mono",
  "Fira Code",
  "Georgia",
  "System UI",
];

const BREAKPOINTS = [
  { id: "base", label: "All Screens" },
  { id: "tablet", label: "Tablet ≤1024px" },
  { id: "mobile", label: "Mobile ≤768px" },
];

export default function CanvasInspector({
  templateId,
  token,
  activePage = "",
  viewportMode = "desktop",
  onViewportChange = null,
  initialTokens = null,
  diagnostics = [],
  buildVerified = false,
  undoStepCount = 0,
  onSaved,
  onUndo,
  onSelectSection,
  onOpenPhotos,
  onDebug,
  onPlanAiFix,
}) {
  const [enabled, setEnabled] = useState(true);
  const [node, setNode] = useState(null);
  const [stylesDraft, setStylesDraft] = useState({});
  const [breakpoint, setBreakpoint] = useState("base");
  const [error, setError] = useState("");
  const [runtimeDiagnostic, setRuntimeDiagnostic] = useState("");
  const [saving, setSaving] = useState(false);
  const [savedLabel, setSavedLabel] = useState("");
  const [role, setRole] = useState("--btn-primary-bg");
  const [tokensMap, setTokensMap] = useState(() => ({ ...DEFAULT_TOKENS, ...(initialTokens || {}) }));
  const rootRef = useRef(null);
  const color = tokensMap[role] || DEFAULT_TOKENS[role] || "#4f46e5";

  const post = (message) =>
    document.querySelectorAll("iframe").forEach((frame) => frame.contentWindow?.postMessage(message, "*"));

  useEffect(() => {
    if (viewportMode === "mobile") setBreakpoint("mobile");
    else if (viewportMode === "tablet") setBreakpoint("tablet");
    else setBreakpoint("base");
  }, [viewportMode]);

  useEffect(() => {
    post({ type: "STUDIO_SET_BREAKPOINT", breakpoint });
  }, [breakpoint]);

  useEffect(() => {
    if (initialTokens && typeof initialTokens === "object") {
      setTokensMap((prev) => ({ ...prev, ...initialTokens }));
    }
  }, [initialTokens]);

  useEffect(() => {
    setRuntimeDiagnostic("");
  }, [templateId]);

  useEffect(() => {
    setNode(null);
    setStylesDraft({});
    setError("");
    setSavedLabel("");
  }, [activePage]);

  const savingRef = useRef(saving);
  savingRef.current = saving;
  const saveChainRef = useRef(Promise.resolve());
  const [undoing, setUndoing] = useState(false);

  async function save(selected, operation, value, extra = {}) {
    if (!selected) return;
    const run = async () => {
      setSaving(true);
      setError("");
      setSavedLabel("");
      try {
        const editEntry = {
          node_id: selected.node_id,
          file: selected.file,
          section_id: selected.section_id || "",
          operation,
          ...(value !== undefined ? { value } : {}),
          ...extra,
        };
        const result = await api.post(
          `/preview/live/${templateId}/edit-manual`,
          {
            is_auto_save: true,
            node_edits: [editEntry],
          },
          token
        );
        if (result.saved_changes) {
          setSavedLabel(operation === "delete" ? "Deleted" : "Saved");
          onSaved?.(result, { keepIframe: operation === "style" });
        } else {
          setSavedLabel("No changes");
        }
        if (operation === "delete" || operation === "reorder") setNode(null);
      } catch (err) {
        setError(err?.message || "The selected node could not be saved. Refresh and retry.");
      } finally {
        setSaving(false);
      }
    };
    const next = saveChainRef.current.then(run, run);
    saveChainRef.current = next.catch(() => {});
    return next;
  }

  async function undoLastChange() {
    if (savingRef.current || undoing) return;
    if (onUndo) {
      setUndoing(true);
      setError("");
      try {
        await onUndo();
        setNode(null);
        setSavedLabel("1 step undone");
      } catch (err) {
        setError(err?.message || "Could not undo the last change.");
      } finally {
        setUndoing(false);
      }
      return;
    }
    if (!templateId || templateId === "default") return;
    setUndoing(true);
    setError("");
    try {
      const res = await api.post(`/preview/live/${templateId}/undo-revision`, {}, token);
      if (res?.status === "success") {
        setNode(null);
        setSavedLabel("Restored 1 step");
        onSaved?.({ template_id: templateId, saved_changes: true, build_verified: false }, { keepIframe: false, fromUndo: true });
      } else {
        setSavedLabel("At earliest version");
      }
    } catch (err) {
      setError(err?.message || "Could not undo the last change.");
    } finally {
      setUndoing(false);
    }
  }

  const saveRef = useRef(save);
  saveRef.current = save;
  const undoRef = useRef(undoLastChange);
  undoRef.current = undoLastChange;
  const onSelectSectionRef = useRef(onSelectSection);
  onSelectSectionRef.current = onSelectSection;

  useEffect(() => {
    const enable = () => post({ type: "STUDIO_INSPECT_ENABLE", enabled, breakpoint });
    enable();
    document.addEventListener("load", enable, true);
    const receive = (event) => {
      if (![...document.querySelectorAll("iframe")].some((frame) => frame.contentWindow === event.source)) return;
      const data = event.data;
      if (!data || typeof data !== "object") return;
      if (data.type === "STUDIO_CANVAS_READY") {
        enable();
        return;
      }
      if (data.type === "STUDIO_NODE_UNDO_REQUEST") {
        undoRef.current?.();
        return;
      }
      if (data.type === "STUDIO_NODE_DELETE_REQUEST" && data.node_id && data.file) {
        setNode(null);
        setStylesDraft({});
        saveRef.current(data, "delete", "");
        return;
      }
      if (data.type === "STUDIO_NODE_LIVE_TEXT" && data.node_id) {
        setNode((prev) => (prev && prev.node_id === data.node_id ? { ...prev, text: data.text } : prev));
        return;
      }
      if (data.type === "STUDIO_NODE_REFRESH" && data.node_id && data.file) {
        setNode((prev) => (prev && prev.node_id === data.node_id ? { ...prev, ...data } : prev));
        setStylesDraft(data.styles || {});
        return;
      }
      if (data.type === "STUDIO_NODE_SELECTED" || data.type === "STUDIO_NODE_INLINE_EDIT") {
        if (!data.node_id || !data.file) return;
        setNode(data);
        setStylesDraft(data.styles || {});
        setError("");
        setSavedLabel("");
        if (data.type === "STUDIO_NODE_SELECTED") {
          rootRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
        if (data.section_id) onSelectSectionRef.current?.(data.section_id, data);
        if (data.type === "STUDIO_NODE_INLINE_EDIT") {
          saveRef.current(data, "text", data.text);
        }
      } else if (data.type === "STUDIO_NODE_STYLE_COMMIT" && data.node_id && data.file && data.styles) {
        const targetBp = data.breakpoint || breakpoint;
        setStylesDraft((prev) => ({ ...prev, ...data.styles }));
        saveRef.current(data, "style", undefined, { styles: data.styles, breakpoint: targetBp });
      } else if (data.type === "STUDIO_NODE_REORDER_REQUEST" && data.node_id && data.file) {
        const extra = data.direction
          ? { direction: data.direction }
          : { target_node_id: data.target_node_id, position: data.position || "before" };
        if (data.direction) {
          post({ type: "STUDIO_NODE_REORDER_PREVIEW", node_id: data.node_id, file: data.file, direction: data.direction });
        }
        saveRef.current(data, "reorder", undefined, extra);
      } else if (data.type === "STUDIO_PREVIEW_RUNTIME_ERROR") {
        setRuntimeDiagnostic(String(data.error || data.message || "Preview compilation failed."));
      }
    };
    window.addEventListener("message", receive);
    return () => {
      document.removeEventListener("load", enable, true);
      window.removeEventListener("message", receive);
    };
  }, [enabled, templateId, token, breakpoint]);

  const colorTimerRef = useRef(null);
  const dirtyColorKeysRef = useRef(new Set());
  const lastCommittedColorRef = useRef({});
  const themeTimerRef = useRef(null);
  const dirtyThemeRef = useRef(false);
  const lastCommittedThemeRef = useRef({});

  const previewStyle = (patch) => {
    if (!node) return;
    setStylesDraft((prev) => ({ ...prev, ...patch }));
    post({ type: "STUDIO_NODE_STYLE", node_id: node.node_id, file: node.file, breakpoint, styles: patch });
  };

  const commitStyle = (patch) => {
    if (!node) return;
    if (colorTimerRef.current) {
      clearTimeout(colorTimerRef.current);
      colorTimerRef.current = null;
    }
    setStylesDraft((prev) => ({ ...prev, ...patch }));
    post({ type: "STUDIO_NODE_STYLE", node_id: node.node_id, file: node.file, breakpoint, styles: patch });
    save(node, "style", undefined, { styles: patch, breakpoint });
  };

  const flushStyleColorCommit = (key, value) => {
    if (!node) return;
    const cacheKey = `${node.node_id}:${breakpoint}:${key}`;
    if (!dirtyColorKeysRef.current.has(cacheKey)) return;
    if (colorTimerRef.current) {
      clearTimeout(colorTimerRef.current);
      colorTimerRef.current = null;
    }
    dirtyColorKeysRef.current.delete(cacheKey);
    if (lastCommittedColorRef.current[cacheKey] === value) return;
    lastCommittedColorRef.current[cacheKey] = value;
    save(node, "style", undefined, { styles: { [key]: value }, breakpoint });
  };

  const scheduleStyleColorCommit = (key, value) => {
    if (!node) return;
    const patch = { [key]: value };
    previewStyle(patch);
    const cacheKey = `${node.node_id}:${breakpoint}:${key}`;
    dirtyColorKeysRef.current.add(cacheKey);
    if (colorTimerRef.current) clearTimeout(colorTimerRef.current);
    const targetNode = node;
    const targetBp = breakpoint;
    colorTimerRef.current = setTimeout(() => {
      colorTimerRef.current = null;
      dirtyColorKeysRef.current.delete(cacheKey);
      if (lastCommittedColorRef.current[cacheKey] === value) return;
      lastCommittedColorRef.current[cacheKey] = value;
      save(targetNode, "style", undefined, { styles: { [key]: value }, breakpoint: targetBp });
    }, 350);
  };

  function previewAndCommitTheme(value, flush = false) {
    if (flush && !dirtyThemeRef.current) return;
    setTokensMap((prev) => ({ ...prev, [role]: value }));
    setError("");
    post({ type: "STUDIO_THEME_TOKENS", tokens: { [role]: value } });
    dirtyThemeRef.current = !flush;
    if (themeTimerRef.current) {
      clearTimeout(themeTimerRef.current);
      themeTimerRef.current = null;
    }
    const targetRole = role;
    const runThemeSave = async () => {
      dirtyThemeRef.current = false;
      if (lastCommittedThemeRef.current[targetRole] === value) return;
      lastCommittedThemeRef.current[targetRole] = value;
      try {
        const result = await api.post(`/preview/live/${templateId}/apply-theme-color`, { tokens: { [targetRole]: value } }, token);
        if (result?.tokens) setTokensMap((prev) => ({ ...prev, ...result.tokens }));
        if (result.saved_changes) onSaved?.(result, { keepIframe: true, label: "Theme color" });
      } catch (err) {
        setError(err?.message || "Theme update failed.");
      }
    };
    if (flush) {
      runThemeSave();
    } else {
      themeTimerRef.current = setTimeout(() => {
        themeTimerRef.current = null;
        runThemeSave();
      }, 350);
    }
  }

  const staticDiagMessages = Array.isArray(diagnostics)
    ? diagnostics.map((d) => (typeof d === "string" ? d : d?.message)).filter(Boolean)
    : [];
  const activeDiagnostic = runtimeDiagnostic || staticDiagMessages.join("\n");
  const numericFontSize = parseInt(stylesDraft.fontSize, 10) || 16;

  return (
    <section ref={rootRef} className="rounded-xl border border-border p-3 space-y-3" aria-label="Canvas inspector">
      <div className="flex items-center justify-between gap-2">
        <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer">
          <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
          <span>Inspect canvas</span>
        </label>
        <div className="flex items-center gap-2">
          {savedLabel && <span className="text-[10px] font-semibold text-emerald-500">{savedLabel}</span>}
          <button
            type="button"
            disabled={saving || undoing || !templateId || templateId === "default"}
            onClick={undoLastChange}
            title="Step back 1 edit (Undo)"
            className="px-2 py-0.5 rounded border border-border bg-background text-[11px] font-semibold hover:bg-muted cursor-pointer disabled:opacity-40"
          >
            {undoing ? "Undoing…" : `↩ Undo${undoStepCount > 0 ? ` (${undoStepCount})` : ""}`}
          </button>
        </div>
      </div>
      <p className="text-xs text-muted-foreground">
        Click text to edit · drag ✥ Drag (or images) to move · corner handles to resize · 🗑 or Del to delete (↩ Undo restores).
      </p>

      {node && (
        <div className="space-y-3 rounded-lg border border-border/70 bg-muted/20 p-2.5">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-mono break-all">
              &lt;{node.tag}&gt; · {node.file}
            </p>
            {node.section_id && (
              <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-400 shrink-0">
                {node.section_id}
              </span>
            )}
          </div>

          {/* Selected Element / Box Specific Colors */}
          <div className="space-y-2 rounded-md border border-indigo-500/25 bg-background/70 p-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[10px] font-bold uppercase text-indigo-400">Selected Element &amp; Box Colors</span>
              {(stylesDraft.color || stylesDraft.backgroundColor || stylesDraft.borderColor) && (
                <button
                  type="button"
                  onClick={() => commitStyle({ color: "", backgroundColor: "", borderColor: "" })}
                  className="text-[10px] text-muted-foreground hover:text-foreground underline cursor-pointer"
                >
                  Reset colors
                </button>
              )}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5">
              <label className="block text-[11px] min-w-0">
                <span className="block text-muted-foreground mb-1">Text Color</span>
                <div className="flex items-center gap-1 rounded border border-border bg-background px-1.5 py-1">
                  <input
                    aria-label="Selected text color"
                    type="color"
                    value={/^#[0-9a-f]{6}$/i.test(stylesDraft.color || "") ? stylesDraft.color : "#ffffff"}
                    onChange={(e) => scheduleStyleColorCommit("color", e.target.value)}
                    onBlur={(e) => flushStyleColorCommit("color", e.target.value)}
                    className="h-5 w-6 rounded border-0 bg-transparent p-0 cursor-pointer shrink-0"
                  />
                  <span className="text-[10px] font-mono truncate">{stylesDraft.color || "auto"}</span>
                </div>
              </label>
              <label className="block text-[11px] min-w-0">
                <span className="block text-muted-foreground mb-1">Box Fill</span>
                <div className="flex items-center gap-1 rounded border border-border bg-background px-1.5 py-1">
                  <input
                    aria-label="Selected background color"
                    type="color"
                    value={/^#[0-9a-f]{6}$/i.test(stylesDraft.backgroundColor || "") ? stylesDraft.backgroundColor : "#1e293b"}
                    onChange={(e) => scheduleStyleColorCommit("backgroundColor", e.target.value)}
                    onBlur={(e) => flushStyleColorCommit("backgroundColor", e.target.value)}
                    className="h-5 w-6 rounded border-0 bg-transparent p-0 cursor-pointer shrink-0"
                  />
                  <span className="text-[10px] font-mono truncate">{stylesDraft.backgroundColor || "auto"}</span>
                </div>
              </label>
              <label className="block text-[11px] min-w-0 col-span-2 sm:col-span-1">
                <span className="block text-muted-foreground mb-1">Border</span>
                <div className="flex items-center gap-1 rounded border border-border bg-background px-1.5 py-1">
                  <input
                    aria-label="Selected border color"
                    type="color"
                    value={/^#[0-9a-f]{6}$/i.test(stylesDraft.borderColor || "") ? stylesDraft.borderColor : "#4f46e5"}
                    onChange={(e) => scheduleStyleColorCommit("borderColor", e.target.value)}
                    onBlur={(e) => flushStyleColorCommit("borderColor", e.target.value)}
                    className="h-5 w-6 rounded border-0 bg-transparent p-0 cursor-pointer shrink-0"
                  />
                  <span className="text-[10px] font-mono truncate">{stylesDraft.borderColor || "auto"}</span>
                </div>
              </label>
            </div>
            <div className="flex flex-wrap gap-1">
              <button
                type="button"
                onClick={() => commitStyle({ backgroundColor: "transparent" })}
                className="px-1.5 py-0.5 rounded border border-border bg-background text-[10px] hover:bg-muted cursor-pointer"
              >
                Transparent Fill
              </button>
              <button
                type="button"
                onClick={() => commitStyle({ color: "" })}
                className="px-1.5 py-0.5 rounded border border-border bg-background text-[10px] hover:bg-muted cursor-pointer"
              >
                Default Text
              </button>
              <button
                type="button"
                onClick={() => commitStyle({ backgroundColor: "" })}
                className="px-1.5 py-0.5 rounded border border-border bg-background text-[10px] hover:bg-muted cursor-pointer"
              >
                Default Fill
              </button>
            </div>
          </div>

          {/* Breakpoint + Arrange / Reorder Bar */}
          <div className="space-y-1.5 border-y border-border/50 py-2">
            <div className="flex items-center justify-between gap-1">
              <span className="text-[10px] font-bold uppercase text-muted-foreground">Arrange</span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  disabled={saving || node.canMoveUp === false}
                  onClick={() => {
                    post({ type: "STUDIO_NODE_REORDER_PREVIEW", node_id: node.node_id, file: node.file, direction: "up" });
                    save(node, "reorder", undefined, { direction: "up" });
                  }}
                  className="px-2 py-0.5 rounded border border-border bg-background text-[11px] font-semibold disabled:opacity-40 cursor-pointer"
                >
                  ↑ Move Up
                </button>
                <button
                  type="button"
                  disabled={saving || node.canMoveDown === false}
                  onClick={() => {
                    post({ type: "STUDIO_NODE_REORDER_PREVIEW", node_id: node.node_id, file: node.file, direction: "down" });
                    save(node, "reorder", undefined, { direction: "down" });
                  }}
                  className="px-2 py-0.5 rounded border border-border bg-background text-[11px] font-semibold disabled:opacity-40 cursor-pointer"
                >
                  ↓ Move Down
                </button>
              </div>
            </div>
            <div className="flex items-center gap-1 pt-0.5">
              {BREAKPOINTS.map((bpItem) => (
                <button
                  key={bpItem.id}
                  type="button"
                  onClick={() => {
                    setBreakpoint(bpItem.id);
                    if (onViewportChange) {
                      onViewportChange(
                        bpItem.id === "mobile"
                          ? "mobile"
                          : bpItem.id === "tablet"
                          ? "tablet"
                          : viewportMode === "laptop"
                          ? "laptop"
                          : "desktop"
                      );
                    }
                  }}
                  className={`flex-1 py-1 px-1.5 rounded text-[10px] font-semibold border cursor-pointer ${
                    breakpoint === bpItem.id
                      ? "bg-indigo-600 text-white border-indigo-500"
                      : "bg-background border-border text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {bpItem.label}
                </button>
              ))}
            </div>
          </div>

          {/* Text / Attribute Fields */}
          {["text", "href", "src", "alt"]
            .filter((field) => field === "text" || node[field] != null)
            .map((field) => {
              const isLockedDynamicText = field === "text" && node.textEditable === false;
              return (
                <div key={field} className="space-y-1.5">
                  <label className="block text-xs">
                    {field === "text" ? "Text" : field === "href" ? "Link URL" : field === "src" ? "Image URL" : "Image description"}
                    <input
                      className={`mt-1 w-full rounded border border-border bg-background p-2 text-xs ${isLockedDynamicText ? "opacity-60 cursor-not-allowed" : ""}`}
                      value={node[field] || ""}
                      disabled={saving || isLockedDynamicText}
                      onChange={(e) => {
                        if (isLockedDynamicText) return;
                        const value = e.target.value;
                        setNode({ ...node, [field]: value });
                        post({ ...node, type: "STUDIO_NODE_UPDATE", operation: field, value });
                      }}
                      onBlur={() => {
                        if (isLockedDynamicText) return;
                        save(node, field, node[field] || "");
                      }}
                    />
                  </label>
                  {isLockedDynamicText && (
                    <div className="rounded-md border border-amber-500/35 bg-amber-500/10 p-2 text-[11px] space-y-1.5">
                      <p className="text-amber-600 font-medium leading-snug">
                        Contains a dynamic template expression. Use Edit with AI or section fields to update it safely.
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {onPlanAiFix && (
                          <button
                            type="button"
                            onClick={() => onPlanAiFix(`Update the dynamic content inside ${node.file || "this component"} near "${String(node.text || "").slice(0, 60)}"`)}
                            className="px-2 py-0.5 rounded bg-orange-600 text-white text-[10px] font-semibold hover:bg-orange-700 cursor-pointer"
                          >
                            Edit with AI
                          </button>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}

          {/* Typography: Font Family, Size, Weight, Line Height */}
          <div className="space-y-2 border-t border-border/50 pt-2">
            <span className="block text-[10px] font-bold uppercase text-muted-foreground">Typography</span>
            <label className="block text-xs">
              Font Family
              <select
                className="mt-1 block w-full rounded border border-border bg-background p-1.5 text-xs"
                value={FONT_OPTIONS.includes(stylesDraft.fontFamily) ? stylesDraft.fontFamily : ""}
                disabled={saving}
                onChange={(e) => commitStyle({ fontFamily: e.target.value })}
              >
                <option value="">Default template font</option>
                {FONT_OPTIONS.map((fname) => (
                  <option key={fname} value={fname}>
                    {fname}
                  </option>
                ))}
              </select>
            </label>

            <div className="grid grid-cols-2 gap-2">
              <label className="block text-xs">
                Font Size ({numericFontSize}px)
                <div className="mt-1 flex items-center gap-1.5">
                  <input
                    aria-label="Font Size Slider"
                    type="range"
                    min="10"
                    max="120"
                    value={Math.min(120, Math.max(10, numericFontSize))}
                    onChange={(e) => previewStyle({ fontSize: `${e.target.value}px` })}
                    onMouseUp={(e) => commitStyle({ fontSize: `${e.target.value}px` })}
                    onTouchEnd={(e) => commitStyle({ fontSize: `${e.target.value}px` })}
                    className="w-full"
                  />
                  <input
                    aria-label="Font Size"
                    type="number"
                    min="10"
                    max="160"
                    value={numericFontSize}
                    onChange={(e) => previewStyle({ fontSize: `${e.target.value || 16}px` })}
                    onBlur={(e) => commitStyle({ fontSize: `${e.target.value || 16}px` })}
                    className="w-14 rounded border border-border bg-background px-1.5 py-1 text-xs"
                  />
                </div>
              </label>

              <label className="block text-xs">
                Font Weight
                <select
                  className="mt-1 block w-full rounded border border-border bg-background p-1.5 text-xs"
                  value={String(stylesDraft.fontWeight || "400")}
                  onChange={(e) => commitStyle({ fontWeight: e.target.value })}
                >
                  <option value="">Default</option>
                  <option value="300">300 Light</option>
                  <option value="400">400 Regular</option>
                  <option value="500">500 Medium</option>
                  <option value="600">600 SemiBold</option>
                  <option value="700">700 Bold</option>
                  <option value="800">800 ExtraBold</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="block text-xs">
                Line Height
                <input
                  placeholder="e.g. 1.4 or 28px"
                  className="mt-1 w-full rounded border border-border bg-background px-2 py-1 text-xs"
                  value={stylesDraft.lineHeight || ""}
                  onChange={(e) => previewStyle({ lineHeight: e.target.value })}
                  onBlur={(e) => commitStyle({ lineHeight: e.target.value })}
                />
              </label>
              <label className="block text-xs">
                Letter Spacing
                <input
                  placeholder="e.g. 0px or 0.05em"
                  className="mt-1 w-full rounded border border-border bg-background px-2 py-1 text-xs"
                  value={stylesDraft.letterSpacing || ""}
                  onChange={(e) => previewStyle({ letterSpacing: e.target.value })}
                  onBlur={(e) => commitStyle({ letterSpacing: e.target.value })}
                />
              </label>
            </div>
          </div>

          {/* Alignment, Layout & Resize */}
          <div className="space-y-2 border-t border-border/50 pt-2">
            <span className="block text-[10px] font-bold uppercase text-muted-foreground">Alignment &amp; Resize</span>
            <div className="flex gap-1">
              {["left", "center", "right", "justify"].map((align) => (
                <button
                  key={align}
                  type="button"
                  onClick={() => commitStyle({ textAlign: align })}
                  className={`flex-1 py-1 rounded border text-[11px] font-semibold capitalize cursor-pointer ${
                    stylesDraft.textAlign === align
                      ? "bg-indigo-600 text-white border-indigo-500"
                      : "bg-background border-border text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {align}
                </button>
              ))}
            </div>

            <div className="flex gap-1">
              {[
                { label: "Flex Start", val: { display: "flex", justifyContent: "flex-start", alignItems: "center" } },
                { label: "Flex Center", val: { display: "flex", justifyContent: "center", alignItems: "center" } },
                { label: "Space Between", val: { display: "flex", justifyContent: "space-between", alignItems: "center" } },
              ].map((preset) => (
                <button
                  key={preset.label}
                  type="button"
                  onClick={() => commitStyle(preset.val)}
                  className="flex-1 py-1 px-1 rounded border border-border bg-background text-[10px] font-semibold hover:bg-muted cursor-pointer"
                >
                  {preset.label}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="block text-xs">
                Offset X (left)
                <input
                  placeholder="0px / 24px / -16px"
                  className="mt-1 w-full rounded border border-border bg-background px-2 py-1 text-xs"
                  value={stylesDraft.left || ""}
                  onChange={(e) => previewStyle({ position: "relative", left: e.target.value })}
                  onBlur={(e) => commitStyle({ position: e.target.value ? "relative" : "", left: e.target.value })}
                />
              </label>
              <label className="block text-xs">
                Offset Y (top)
                <input
                  placeholder="0px / 24px / -16px"
                  className="mt-1 w-full rounded border border-border bg-background px-2 py-1 text-xs"
                  value={stylesDraft.top || ""}
                  onChange={(e) => previewStyle({ position: "relative", top: e.target.value })}
                  onBlur={(e) => commitStyle({ position: e.target.value ? "relative" : "", top: e.target.value })}
                />
              </label>
              <label className="block text-xs">
                Width
                <input
                  placeholder="auto / 100% / 480px"
                  className="mt-1 w-full rounded border border-border bg-background px-2 py-1 text-xs"
                  value={stylesDraft.width || ""}
                  onChange={(e) => previewStyle({ width: e.target.value })}
                  onBlur={(e) => commitStyle({ width: e.target.value })}
                />
              </label>
              <label className="block text-xs">
                Height
                <input
                  placeholder="auto / 120px"
                  className="mt-1 w-full rounded border border-border bg-background px-2 py-1 text-xs"
                  value={stylesDraft.height || ""}
                  onChange={(e) => previewStyle({ height: e.target.value })}
                  onBlur={(e) => commitStyle({ height: e.target.value })}
                />
              </label>
              <label className="block text-xs">
                Padding
                <input
                  placeholder="e.g. 16px 24px"
                  className="mt-1 w-full rounded border border-border bg-background px-2 py-1 text-xs"
                  value={stylesDraft.padding || ""}
                  onChange={(e) => previewStyle({ padding: e.target.value })}
                  onBlur={(e) => commitStyle({ padding: e.target.value })}
                />
              </label>
              <label className="block text-xs">
                Gap
                <input
                  placeholder="e.g. 16px"
                  className="mt-1 w-full rounded border border-border bg-background px-2 py-1 text-xs"
                  value={stylesDraft.gap || ""}
                  onChange={(e) => previewStyle({ gap: e.target.value })}
                  onBlur={(e) => commitStyle({ gap: e.target.value })}
                />
              </label>
            </div>
            <div className="flex flex-wrap gap-1">
              {[
                { label: "Width Auto", patch: { width: "auto", maxWidth: "" } },
                { label: "Width 100%", patch: { width: "100%" } },
                { label: "Fit Content", patch: { width: "fit-content" } },
                { label: "Reset Pos", patch: { position: "", left: "", top: "" } },
                { label: "Reset Size", patch: { width: "", height: "", padding: "", gap: "" } },
              ].map((btn) => (
                <button
                  key={btn.label}
                  type="button"
                  onClick={() => commitStyle(btn.patch)}
                  className="px-2 py-0.5 rounded border border-border bg-background text-[10px] hover:bg-muted cursor-pointer"
                >
                  {btn.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs pt-1 border-t border-border/50">
            {(node.tag === "img" || node.textEditable !== false) && (
              <button
                type="button"
                disabled={saving}
                onClick={() => save(node, node.tag === "img" ? "src" : "text", node.tag === "img" ? node.src || "" : node.text || "")}
                className="px-2 py-1 rounded bg-emerald-600 text-white font-semibold hover:bg-emerald-700 cursor-pointer disabled:opacity-50"
              >
                Save node
              </button>
            )}
            {node.tag === "img" && onOpenPhotos && (
              <button
                type="button"
                onClick={() => onOpenPhotos(node)}
                className="px-2 py-1 rounded bg-indigo-500/15 text-indigo-400 font-semibold hover:bg-indigo-500/25 cursor-pointer"
              >
                Upload photo
              </button>
            )}
            {node.tag !== "img" && node.textEditable !== false && (
              <button type="button" disabled={saving || undoing} onClick={() => save(node, "text", "")} className="cursor-pointer hover:underline">
                Clear text
              </button>
            )}
            <button type="button" disabled={saving || undoing} onClick={() => save(node, "delete", "")} className="px-2 py-1 rounded bg-rose-500/15 text-rose-400 font-semibold hover:bg-rose-500/25 cursor-pointer disabled:opacity-50">
              🗑 Delete element
            </button>
          </div>
        </div>
      )}

      <div className="space-y-1.5">
        <label className="block text-xs">
          Theme role
          <select
            className="mt-1 block w-full rounded border border-border bg-background p-2 text-xs"
            value={role}
            onChange={(e) => setRole(e.target.value)}
          >
            {Object.entries(ROLES).map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <div className="flex items-center gap-2">
          <input
            aria-label={`${ROLES[role]} color`}
            type="color"
            value={color}
            onChange={(e) => previewAndCommitTheme(e.target.value, false)}
            onBlur={(e) => previewAndCommitTheme(e.target.value, true)}
            className="h-8 w-12 rounded border border-border bg-background cursor-pointer"
          />
          <span className="text-xs font-mono text-muted-foreground">{color}</span>
        </div>
      </div>

      {saving && <p role="status" className="text-xs">Saving selected source…</p>}
      {error && <p role="alert" className="text-xs text-red-500">{error}</p>}
      {activeDiagnostic && (
        <div role="alert" className="text-xs space-y-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-2.5">
          <p className="font-semibold text-amber-500">
            Preview compilation/import notice ({buildVerified ? "verified" : "Build is not verified"})
          </p>
          <pre className="whitespace-pre-wrap max-h-40 overflow-auto text-[11px]">{activeDiagnostic}</pre>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => onDebug?.(activeDiagnostic)}
              className="px-2.5 py-1 rounded bg-orange-600 text-white font-semibold hover:bg-orange-700 cursor-pointer"
            >
              Repair with AI
            </button>
            {onPlanAiFix && (
              <button
                type="button"
                onClick={() => onPlanAiFix(activeDiagnostic)}
                className="px-2.5 py-1 rounded border border-border bg-background font-semibold hover:bg-muted cursor-pointer"
              >
                Plan &amp; Fix in AI Editor
              </button>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
