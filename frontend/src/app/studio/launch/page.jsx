import { useEffect, useState } from "react";
import { useSearchParams, useNavigate, Link } from "react-router-dom";
import {
  Rocket,
  Globe,
  Edit3,
  ExternalLink,
  CheckCircle2,
  ArrowRight,
  ArrowLeft,
  Server,
  Layers,
  ShieldCheck,
  Download,
  Loader2,
} from "lucide-react";
import Navbar from "@/components/layout/Navbar";
import { useAppAuth } from "@/lib/auth";
import { useAuthStore } from "@/store/authStore";
import { api } from "@/lib/api";
import { useStudioBuildStore } from "@/store/studioBuildStore";
import { toast } from "sonner";
import "./Launch.css";

function StudioLaunchPage() {
  const [searchParams] = useSearchParams();
  const { getToken } = useAppAuth();
  const user = useAuthStore((s) => s.user);
  const buildStore = useStudioBuildStore();
  const userTier = String(user?.subscription_tier || "free").toLowerCase();
  const canUsePreviewEditor = Boolean(
    user?.is_pro_subscriber ||
    ["pro", "creator_pro", "extreme", "agency", "enterprise"].includes(userTier) ||
    user?.role === "admin" ||
    user?.role === "super_admin"
  );

  const templateId = searchParams.get("template") || localStorage.getItem("last_studio_template_id") || "";
  const buildId = searchParams.get("build") || "";

  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [template, setTemplate] = useState(null);

  // Persist template ID to localStorage for seamless returns
  useEffect(() => {
    if (templateId) {
      localStorage.setItem("last_studio_template_id", templateId);
    }
  }, [templateId]);

  // Fetch Template Data safely with immediate fallback
  useEffect(() => {
    if (!templateId) {
      setLoading(false);
      return;
    }

    let isMounted = true;
    const safetyTimer = setTimeout(() => {
      if (isMounted) setLoading(false);
    }, 800);

    async function fetchProject() {
      try {
        const token = await getToken();
        const data = await api.get(`/templates/${templateId}`, token);
        if (isMounted && data) {
          setTemplate(data);
        }
      } catch (err) {
        console.warn("Could not load template directly, checking build data:", err);
        if (buildId) {
          try {
            const token = await getToken();
            const buildData = await api.get(`/studio/builds/${buildId}`, token);
            if (isMounted && buildData?.template_id) {
              const fallbackTemplate = await api.get(`/templates/${buildData.template_id}`, token);
              if (isMounted && fallbackTemplate) {
                setTemplate(fallbackTemplate);
              }
            }
          } catch (bErr) {
            console.error("Failed to load build data:", bErr);
          }
        }
      } finally {
        if (isMounted) setLoading(false);
      }
    }

    fetchProject();
    return () => {
      isMounted = false;
      clearTimeout(safetyTimer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [templateId, buildId]);

  // Synthesize effective template data immediately
  const effectiveTemplate = template || {
    id: templateId || buildStore.completedTemplateId || "studio-project",
    title: buildStore.projectTitle || buildStore.plan?.title || "My Studio Website",
    short_description: buildStore.plan?.summary || "Your custom compiled website is ready for live preview, visual edits, or production deployment.",
    framework: buildStore.plan?.stack?.frontend || "html",
    pages_count: buildStore.plan?.pages?.length || 1,
    status: "draft",
    price: 0,
  };

  const testAudit = effectiveTemplate?.changelog?.test_audit;
  const sourceVerified = testAudit?.release_status === "verified";

  // Website details
  const siteTitle = effectiveTemplate?.title || "My Studio Website";
  const selectedFramework = String(effectiveTemplate?.framework || "html").toLowerCase();
  const frameworkName = selectedFramework === "react"
    ? "React + FastAPI + PostgreSQL (Full-Stack)"
    : selectedFramework === "vue"
      ? "Vue + FastAPI + PostgreSQL (Full-Stack)"
      : selectedFramework === "angular"
        ? "Angular + FastAPI + PostgreSQL (Full-Stack)"
        : "HTML5 + Modern CSS + JavaScript (Lightweight)";

  const targetIdentifier = effectiveTemplate?.id || effectiveTemplate?.slug || templateId;
  const liveDemoUrl = targetIdentifier ? `/demo/${encodeURIComponent(targetIdentifier)}` : "";
  const editorUrl = `/preview?template=${encodeURIComponent(targetIdentifier)}&mode=live${buildId ? `&build=${encodeURIComponent(buildId)}` : ""}`;
  const deployUrl = `/studio/deploy?template=${encodeURIComponent(targetIdentifier)}${buildId ? `&build=${encodeURIComponent(buildId)}` : ""}`;

  // Direct source code download for all users (no purchase gate)
  const handleDownloadWebsite = async () => {
    if (!targetIdentifier || downloading) return;
    setDownloading(true);
    try {
      const token = await getToken();
      const safeSlug = String(effectiveTemplate?.slug || siteTitle || "studio-website")
        .toLowerCase()
        .replace(/[^a-z0-9_-]+/g, "-")
        .replace(/^-+|-+$/g, "") || "studio-website";
      await api.download(
        `/templates/${encodeURIComponent(targetIdentifier)}/download-package?format=zip&license=regular`,
        token || undefined,
        `${safeSlug}.zip`
      );
      toast.success("Website source ZIP downloaded!");
    } catch (err) {
      toast.error(err?.message || "Could not download website source ZIP. Please try again.");
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="studio-launch-page">
      <Navbar />

      <main>
        {/* Navigation Breadcrumb with safe clearance below fixed navbar */}
        <div className="launch-top-bar">
          <div className="launch-breadcrumbs">
            <Link to="/studio" className="launch-crumb-link">
              <ArrowLeft size={14} /> Studio Creator
            </Link>
            <span className="launch-crumb-separator">/</span>
            <span className="launch-crumb-title">{siteTitle}</span>
            <span className="launch-crumb-separator">/</span>
            <span className="launch-crumb-badge">Launch Hub</span>
          </div>

          <div className="launch-top-actions">
            <Link to={deployUrl} className="launch-nav-btn launch-nav-btn-deploy">
              <Rocket size={14} />
              <span>Deploy Website</span>
            </Link>
            <Link to="/dashboard" className="launch-nav-btn launch-nav-btn-dash">
              Dashboard
            </Link>
          </div>
        </div>

        {/* Hero Success Card — Clean White/Light Serenity Design */}
        <div className="launch-hero-card">
          <div className="launch-status-pill">
            <CheckCircle2 size={15} />
            <span>{sourceVerified ? "Source Checks Passed" : "Website Needs Verification"}</span>
          </div>

          <h1 className="launch-site-title">{siteTitle}</h1>

          <p className="launch-site-desc">
            {effectiveTemplate?.short_description ||
              "Your custom website is completely synthesized with rich content, responsive styling, and editable source code."}
          </p>

          <div className="launch-meta-tags">
            <span className="launch-meta-pill">
              <Server size={14} className="launch-meta-icon-violet" />
              <span>{frameworkName}</span>
            </span>
            <span className="launch-meta-pill">
              <Layers size={14} className="launch-meta-icon-indigo" />
              <span>{effectiveTemplate?.pages_count || 1} Pages Generated</span>
            </span>
            <span className="launch-meta-pill">
              <ShieldCheck size={14} className="launch-meta-icon-emerald" />
              <span>Desktop & mobile acceptance testing required</span>
            </span>
            <span className="launch-meta-pill">
              <span className="text-emerald-600 font-bold flex items-center gap-1">
                ✦ Full Source Code Included
              </span>
            </span>
          </div>

          {!sourceVerified && <div role="status" className="launch-site-desc">
            <p>{testAudit?.summary || "No current verification report is available for this project."}</p>
            <ul>{(testAudit?.validation_warnings || []).map((warning, index) => <li key={index}>{warning}</li>)}</ul>
          </div>}
          {/* Primary Action Buttons Stack */}
          <div className="launch-actions-stack">
            {/* 1. Download Source Code ZIP (Available directly to all users) */}
            <button
              type="button"
              onClick={handleDownloadWebsite}
              disabled={downloading || !targetIdentifier}
              className="launch-btn-buy"
              title="Download full website source code ZIP"
            >
              {downloading ? <Loader2 size={17} className="animate-spin" /> : <Download size={17} />}
              <span>{downloading ? "Preparing Website ZIP…" : "Download Source Code"}</span>
              {!downloading && <ArrowRight size={16} />}
            </button>

            {/* 2. Deploy Website (Directly opens Cloud Deploy view) */}
            <Link to={deployUrl} className="launch-btn-deploy">
              <Rocket size={17} />
              <span>Deploy Website</span>
              <ArrowRight size={16} />
            </Link>

            {/* 3. Open Live Demo (Clean browser tab) */}
            <a
              href={liveDemoUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="launch-btn-demo"
            >
              <Globe size={16} />
              <span>Open Live Demo</span>
              <ExternalLink size={14} style={{ opacity: 0.75 }} />
            </a>

            {/* 4. Edit in Live Canvas */}
            <Link to={canUsePreviewEditor ? editorUrl : "/pricing"} className="launch-btn-edit" title={canUsePreviewEditor ? "Open Preview Editor" : "Preview Editor requires a Pro or Extreme plan"}>
              <Edit3 size={16} style={{ color: "#c89666" }} />
              <span>Edit in Live Canvas</span>
              {!canUsePreviewEditor && (
                <span style={{ marginLeft: "6px", fontSize: "10px", fontWeight: 700, padding: "2px 6px", borderRadius: "999px", background: "rgba(249,68,6,0.12)", color: "#f94406" }}>
                  Pro / Extreme
                </span>
              )}
            </Link>
          </div>
        </div>
      </main>
    </div>
  );
}

export default StudioLaunchPage;
export { StudioLaunchPage };
