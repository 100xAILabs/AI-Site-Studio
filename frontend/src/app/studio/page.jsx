"use client";

import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion, AnimatePresence } from "framer-motion";
import {
  AlertCircle, ArrowLeft, ArrowRight, Apple, Check, CheckCircle2, Cpu, Eye, FileText,
  ImagePlus, Layers, Leaf, LoaderCircle, Lock, Sparkles, Sprout, Tag, Trash2,
  TreeDeciduous, WandSparkles,
} from "lucide-react";
import Navbar from "@/components/layout/Navbar";
import { useAppAuth } from "@/lib/auth";
import { api, API_URL } from "@/lib/api";
import { useStudioBuildStore } from "@/store/studioBuildStore";
import "./Page.css";

const STUDIO_TAXONOMY = [
  { label: "Business", value: "business", subCategories: ["Corporate", "Startup", "Small Business", "Enterprise", "Consulting", "Finance", "Insurance", "Accounting", "Manufacturing", "Logistics"] },
  { label: "SaaS & Technology", value: "saas-technology", subCategories: ["SaaS", "Tech Startup", "Software", "Mobile App", "Web App", "Cyber Security", "Cloud Computing", "Data Analytics", "CRM", "DevOps"] },
  { label: "E-Commerce", value: "ecommerce", subCategories: ["Fashion", "Electronics", "Furniture", "Jewelry", "Beauty", "Grocery", "Pet Store", "Book Store", "Sports", "Digital Products", "Multi Vendor"] },
  { label: "Restaurant & Food", value: "restaurant-food", subCategories: ["Restaurant", "Cafe", "Bakery", "Fast Food", "Hotel", "Food Delivery", "Catering", "Cloud Kitchen", "Ice Cream", "Juice Bar"] },
  { label: "Healthcare", value: "healthcare", subCategories: ["Hospital", "Clinic", "Dentist", "Pharmacy", "Medical Lab", "Veterinary", "Mental Health", "Physiotherapy", "Eye Clinic", "Nursing Home"] },
  { label: "Real Estate", value: "real-estate", subCategories: ["Property Listing", "Builder", "Interior Design", "Architecture", "Home Rental", "Apartment", "Commercial Property", "Villa", "Construction"] },
  { label: "Education", value: "education", subCategories: ["School", "College", "University", "Online Courses", "Coaching Center", "LMS", "Kindergarten", "Library", "Tuition", "E-learning"] },
  { label: "Portfolio", value: "portfolio", subCategories: ["Designer", "Developer", "Photographer", "Artist", "Freelancer", "Writer", "Musician", "Architect", "Videographer", "Fashion Designer"] },
  { label: "Creative Agency", value: "creative-agency", subCategories: ["Marketing Agency", "Digital Agency", "Branding", "SEO Agency", "Advertising", "UI/UX Studio", "Creative Studio", "PR Agency"] },
  { label: "Events", value: "events", subCategories: ["Wedding", "Conference", "Event Planner", "Exhibition", "Music Festival", "Birthday", "Corporate Event", "Meetup"] },
  { label: "Travel", value: "travel", subCategories: ["Tour Agency", "Hotel Booking", "Resort", "Travel Blog", "Visa Agency", "Adventure", "Car Rental", "Airline"] },
  { label: "Fitness", value: "fitness", subCategories: ["Gym", "Yoga", "Personal Trainer", "CrossFit", "Nutrition", "Sports Club", "Martial Arts", "Dance Studio"] },
  { label: "Beauty", value: "beauty", subCategories: ["Salon", "Spa", "Makeup Artist", "Skincare", "Barber Shop", "Cosmetics", "Nail Studio"] },
  { label: "Legal", value: "legal", subCategories: ["Lawyer", "Law Firm", "Legal Consultant", "Notary", "Immigration", "Tax Consultant"] },
  { label: "NGO & Charity", value: "ngo-charity", subCategories: ["Charity", "Foundation", "Community", "Volunteer", "Donations", "Religious Organization"] },
  { label: "Automotive", value: "automotive", subCategories: ["Car Dealer", "Bike Dealer", "Auto Service", "Garage", "Car Rental", "EV Company"] },
  { label: "Blog & Magazine", value: "blog-magazine", subCategories: ["Personal Blog", "Technology", "Lifestyle", "Travel", "Food", "News", "Fashion", "Sports", "Magazine"] },
  { label: "Gaming", value: "gaming", subCategories: ["eSports", "Gaming Community", "Game Studio", "Streamer", "Gaming Shop"] },
  { label: "Finance", value: "finance", subCategories: ["Banking", "Investment", "Cryptocurrency", "Trading", "FinTech", "Loan Company"] },
  { label: "Entertainment", value: "entertainment", subCategories: ["Music", "Movies", "Podcast", "Streaming", "TV Show", "Celebrity"] },
  { label: "Landing Pages", value: "landing-pages", subCategories: ["Product Launch", "Startup", "App Landing", "Webinar", "Coming Soon", "Waitlist", "Lead Generation"] },
  { label: "Dashboards", value: "dashboards", subCategories: ["Admin Dashboard", "CRM Dashboard", "Analytics Dashboard", "Ecommerce Dashboard", "Finance Dashboard", "HR Dashboard", "LMS Dashboard"] },
  { label: "Documentation", value: "documentation", subCategories: ["API Docs", "Product Docs", "Knowledge Base", "Help Center", "Wiki"] },
  { label: "Authentication", value: "authentication", subCategories: ["Login", "Register", "Forgot Password", "OTP", "Multi-factor Authentication"] },
  { label: "Marketplace", value: "marketplace", subCategories: ["Digital Products", "Multi Vendor", "Auctions", "Freelance Marketplace", "Job Board"] },
];

const AGENTS = [
  "Planning Agent", "UI Designer Agent", "Architect Agent", "DB Schema Agent", "Backend Dev Agent",
  "Frontend Dev Agent", "SEO & A11y Agent", "Testing & Audit Agent", "Release Audit & Fix Agent", "Packaging Agent",
];

const STACK_LABELS = {
  "html-css-js": "HTML · CSS · JavaScript",
  "react-fastapi-postgresql": "React · Python (FastAPI) · PostgreSQL",
};

function normalizeStudioStack(rawStack) {
  const val = String(rawStack || "html-css-js").trim().toLowerCase();
  if (val === "react-fastapi-postgresql" || val === "vue-fastapi-postgresql" || val === "angular-fastapi-postgresql") {
    return "react-fastapi-postgresql";
  }
  return "html-css-js";
}

const DEFAULT_SHARED_SHELL = {
  navbar: {
    name: "Navbar",
    filename: "partials/navbar.html",
    purpose: "Shared sticky navigation generated separately and embedded into every page.",
    required: true,
    is_shared_partial: true,
    included: true,
    sections: [
      "Brand logo & wordmark",
      "Page navigation links",
      "Active page indicator",
      "Primary CTA button",
      "Mobile hamburger drawer",
    ],
  },
  footer: {
    name: "Footer",
    filename: "partials/footer.html",
    purpose: "Shared responsive footer generated separately and embedded into every page.",
    required: true,
    is_shared_partial: true,
    included: true,
    sections: [
      "Brand summary & tagline",
      "Quick navigation links",
      "Contact details (phone, email, address)",
      "Copyright bar",
    ],
  },
};

function normalizeSharedShell(rawShell) {
  const src = rawShell && typeof rawShell === "object" ? rawShell : {};
  const buildPart = (key) => {
    const def = DEFAULT_SHARED_SHELL[key];
    const incoming = src[key] && typeof src[key] === "object" ? src[key] : {};
    const sections = Array.isArray(incoming.sections) && incoming.sections.length > 0
      ? incoming.sections
      : [...def.sections];
    const selected = Array.isArray(incoming.selected_sections) && incoming.selected_sections.length > 0
      ? incoming.selected_sections
      : [...sections];
    return {
      ...def,
      ...incoming,
      required: true,
      is_shared_partial: true,
      included: true,
      sections,
      selected_sections: selected,
    };
  };
  return { navbar: buildPart("navbar"), footer: buildPart("footer") };
}

/* Image-upload suggestions per kind of site. First match wins (same order as before). */
const UPLOAD_FIELD_SETS = [
  [/\btea\b/i, [
    { role: "general", label: "Tea brand & menu images", hint: "Logo, tea varieties, drinks, ingredients, packaging, or menu photos", multiple: true },
    { role: "project", label: "Tea preparation & location", hint: "Your real tea service, storefront, garden, or customer experience", multiple: true },
  ]],
  [/cafe|coffee|restaurant|bakery|food|dining|menu/i, [
    { role: "general", label: "Restaurant brand & menu", hint: "Logo, signature dishes, drinks, ingredients, or menu photos", multiple: true },
    { role: "project", label: "Dining space & experience", hint: "Your real storefront, interior, kitchen, or dining experience", multiple: true },
  ]],
  [/real estate|property|realtor|estate agent/i, [
    { role: "general", label: "Agency branding", hint: "Logo and agent or office images", multiple: true },
    { role: "project", label: "Property listings", hint: "Real homes, developments, and listing images", multiple: true },
  ]],
  [/event|conference|festival|wedding/i, [
    { role: "general", label: "Event identity", hint: "Event logo, theme, and promotional imagery", multiple: true },
    { role: "project", label: "Venue & program", hint: "Venue, speakers, performers, or past event photos", multiple: true },
  ]],
  [/school|education|course|training|academy|university/i, [
    { role: "general", label: "School or program branding", hint: "Logo and learning materials", multiple: true },
    { role: "project", label: "Campus & learning", hint: "Real classrooms, courses, and student activities", multiple: true },
  ]],
  [/health|clinic|medical|dental|wellness|therapy/i, [
    { role: "general", label: "Practice branding & care", hint: "Logo, clinic, equipment, or published care information", multiple: true },
    { role: "team", label: "Practitioner & facility photos", hint: "Real staff and spaces, with permission to publish", multiple: true },
  ]],
  [/hotel|travel|tour|hospitality|accommodation/i, [
    { role: "general", label: "Property or tour identity", hint: "Logo, destination, and experience imagery", multiple: true },
    { role: "project", label: "Rooms, places & experiences", hint: "Real rooms, destinations, tours, or amenities", multiple: true },
  ]],
  [/software|saas|\bapp\b|technology|digital product/i, [
    { role: "general", label: "Product & brand assets", hint: "Logo, product interface, app screens, or feature visuals", multiple: true },
    { role: "project", label: "Screenshots & workflows", hint: "Real product screens, dashboards, or workflow examples", multiple: true },
  ]],
  [/salon|beauty|spa|barber|skincare/i, [
    { role: "general", label: "Beauty brand & services", hint: "Logo, products, treatments, or service imagery", multiple: true },
    { role: "project", label: "Space & results", hint: "Your real salon, studio, or work examples with permission", multiple: true },
  ]],
  [/fitness|gym|sports|yoga|personal trainer/i, [
    { role: "general", label: "Fitness brand & programs", hint: "Logo, classes, equipment, or training programs", multiple: true },
    { role: "project", label: "Studio & activities", hint: "Your real facility, classes, or events", multiple: true },
  ]],
  [/architecture|architect|interior design|landscape design/i, [
    { role: "general", label: "Studio & design identity", hint: "Logo, studio, plans, or material samples", multiple: true },
    { role: "project", label: "Spaces & completed work", hint: "Real buildings, interiors, landscapes, or project renders", multiple: true },
  ]],
];

function formatSectionDisplay(sec) {
  if (!sec) return { title: "Section", desc: "" };
  if (typeof sec === "object") {
    const rawTitle = sec.title || sec.name || sec.label || sec.heading || sec.id || "Section";
    const rawDesc = sec.description || sec.summary || sec.purpose || "";
    let cleanTitle = String(rawTitle).replace(/[_{}"[\]]/g, " ").replace(/\s+/g, " ").trim();
    if (cleanTitle.includes("_") || (cleanTitle.includes("-") && !cleanTitle.includes(" "))) {
      cleanTitle = cleanTitle.replace(/[_-]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
    }
    return { title: cleanTitle || "Section", desc: String(rawDesc).replace(/[{}"[\]]/g, " ").trim() };
  }
  let str = String(sec).trim();
  str = str.replace(/^`+|`+$/g, "").trim();
  if (str.startsWith("{") || str.startsWith("[")) {
    try {
      const parsed = JSON.parse(str.replace(/'/g, '"'));
      if (typeof parsed === "object" && parsed !== null) {
        const rawTitle = parsed.title || parsed.name || parsed.label || parsed.heading || "Section";
        const rawDesc = parsed.description || parsed.summary || "";
        const cleanTitle = String(rawTitle).replace(/[_{}"[\]]/g, " ").replace(/\s+/g, " ").trim();
        return { title: cleanTitle || "Section", desc: String(rawDesc).replace(/[{}"[\]]/g, " ").trim() };
      }
    } catch {
      const m = str.match(/['"](?:title|name|label)['"]\s*:\s*['"]([^'"]+)['"]/i);
      if (m) return { title: m[1].replace(/[_{}"[\]]/g, " ").trim(), desc: "" };
    }
  }
  if (str.includes("_") || (str.includes("-") && !str.includes(" "))) {
    str = str.replace(/[_-]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
  }
  return { title: str, desc: "" };
}

const EASE = [0.22, 1, 0.36, 1];

function Words({ words, delay = 0 }) {
  return words.map((word, idx) => (
    <Fragment key={word + idx}>
      <span className="studio-word-mask">
        <motion.span
          className="studio-word"
          initial={{ y: "110%", opacity: 0 }}
          animate={{ y: "0%", opacity: 1 }}
          transition={{ duration: 0.55, delay: delay + idx * 0.055, ease: EASE }}
        >
          {word}
        </motion.span>
      </span>
      {idx < words.length - 1 ? " " : ""}
    </Fragment>
  ));
}

export default function StudioPage() {
  const navigate = useNavigate();
  const { getToken } = useAppAuth();
  const [categories, setCategories] = useState([]);
  const [categoryId, setCategoryId] = useState("");
  const [genre, setGenre] = useState("");
  const [pageStructure, setPageStructure] = useState("");
  const [prompt, setPrompt] = useState("");
  const promptRef = useRef(null);
  const [plan, setPlan] = useState(null);
  const [currentStep, setCurrentStep] = useState(1);
  const [buildPrompt, setBuildPrompt] = useState("");
  const [loadingBuildPrompt, setLoadingBuildPrompt] = useState(false);
  const [answers, setAnswers] = useState({});
  const [completedQuestions, setCompletedQuestions] = useState([]);
  const [skippedQuestions, setSkippedQuestions] = useState([]);
  const [uploadedAssets, setUploadedAssets] = useState([]);
  const [uploadingImages, setUploadingImages] = useState(false);
  const [loadingPlan, setLoadingPlan] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");
  const [events, setEvents] = useState([]);
  const [activeAgent, setActiveAgent] = useState("");
  const generationInFlight = useRef(false);
  const buildSessionId = useRef("");

  const buildStore = useStudioBuildStore();
  const isGenerating = buildStore.isBuilding || generating;
  const currentActiveAgent = buildStore.activeAgent || activeAgent;
  const currentEvents = buildStore.events?.length ? buildStore.events : events;
  const liveStreamRef = useRef(null);
  const planAbortRef = useRef(null);
  const promptAbortRef = useRef(null);
  const [studioQuota, setStudioQuota] = useState(null);

  useEffect(() => () => {
    planAbortRef.current?.abort();
    promptAbortRef.current?.abort();
  }, []);

  useEffect(() => {
    let alive = true;
    getToken().then((token) => {
      if (!token) return;
      api.get("/categories", token).then((data) => {
        if (alive) setCategories(Array.isArray(data) ? data : []);
      }).catch(() => { });
      api.get("/studio/quota", token).then((q) => {
        if (alive) setStudioQuota(q);
      }).catch(() => { });
    });
    return () => { alive = false; };
  }, []); // Auth is loaded before the protected Studio route mounts.

  const displayCategories = useMemo(() => {
    const apiSlugs = new Set((categories || []).map((c) => c.slug));
    const merged = [
      ...(categories || []),
      ...STUDIO_TAXONOMY.filter((st) => !apiSlugs.has(st.value)).map((st) => ({
        id: st.value, name: st.label, slug: st.value, subCategories: st.subCategories,
      })),
    ];
    return merged.map((c) => {
      const taxonomyMatch = STUDIO_TAXONOMY.find((t) => t.value === c.slug || t.label.toLowerCase() === (c.name || "").toLowerCase());
      return { ...c, subCategories: taxonomyMatch?.subCategories || [] };
    });
  }, [categories]);

  const selectedCategory = useMemo(
    () => displayCategories.find((item) => String(item.id) === String(categoryId) || item.slug === categoryId),
    [displayCategories, categoryId],
  );
  const availableSubCategories = useMemo(() => selectedCategory?.subCategories || [], [selectedCategory]);

  const stack = normalizeStudioStack(plan?.stack);
  const stackLabel = STACK_LABELS[stack] || STACK_LABELS["html-css-js"];

  const pipelineAgents = useMemo(() => {
    if (stack === "html-css-js") {
      return AGENTS.filter((a) => !["DB Schema Agent", "Backend Dev Agent"].includes(a));
    }
    return AGENTS;
  }, [stack]);
  const getAgentState = (agentName) => {
    const agentEvents = currentEvents.filter((event) => event.agent === agentName && event.status);
    if (agentEvents.length === 0) return null;
    return agentEvents[agentEvents.length - 1].status;
  };
  const completedAgentCount = pipelineAgents.filter((agent) => getAgentState(agent) === "completed").length;
  const remainingAgentCount = Math.max(0, pipelineAgents.length - completedAgentCount);

  useEffect(() => {
    const stream = liveStreamRef.current;
    if (stream) stream.scrollTop = stream.scrollHeight;
  }, [currentEvents.length]);

  // Restore state from store if available
  useEffect(() => {
    if (buildStore.plan && !plan) {
      setPlan(buildStore.plan);
      if (buildStore.prompt && !prompt) setPrompt(buildStore.prompt);
      if (buildStore.currentStep) setCurrentStep(buildStore.currentStep);
      if (buildStore.answers) setAnswers(buildStore.answers);
      if (buildStore.buildPrompt) setBuildPrompt(buildStore.buildPrompt);
      if (buildStore.uploadedAssets?.length) setUploadedAssets(buildStore.uploadedAssets);
    }
  }, [buildStore.plan]);

  useEffect(() => {
    if (loadingPlan || (plan && !isGenerating)) {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }, [loadingPlan, plan, isGenerating, currentStep]);

  const changeStep = (newStep) => {
    setCurrentStep(newStep);
    buildStore.setCurrentStep(newStep);
  };
  const selectedSiteType = `${selectedCategory?.name || ""} ${genre}`;
  const constructionPattern = /construction|contractor|building company|roofing|remodel(?:ing)?|renovation|home improvement|(?:home|house|custom|commercial|residential) builder/i;
  const portfolioPattern = /\bportfolio\b|\bresume\b|résumé|\bcv\b|personal\s+(?:site|website)\b|photographer\s+portfolio/i;
  const promptHasProjectType = /construction|contractor|building company|roofing|remodel|renovation|home improvement|builder|portfolio|resume|résumé|\bcv\b|photographer|restaurant|cafe|coffee|\btea\b|bakery|food|dining|shop|store|e-?commerce|real estate|property|realtor|event|conference|festival|wedding|school|education|course|training|academy|university|health|clinic|medical|dental|wellness|therapy|hotel|travel|tour|hospitality|salon|beauty|fitness|gym|agency|consulting|software|saas|\bapp\b|blog|publication|nonprofit|charity/i.test(prompt);
  const isConstructionRequest = constructionPattern.test(prompt) || (!promptHasProjectType && constructionPattern.test(selectedSiteType));
  const isPortfolioRequest = !isConstructionRequest && (portfolioPattern.test(prompt) || (!promptHasProjectType && portfolioPattern.test(selectedSiteType)));
  const siteImageContext = promptHasProjectType ? prompt : `${selectedSiteType} ${prompt}`;
  const wantsSinglePageExplicit = /\b(?:single[\s\-]*page|one[\s\-]*page|one[\s\-]*pager|landing\s+page|single\s+scrolling\s+page)\b/i.test(prompt);
  const wantsMultiPageExplicit = /\b(?:multi[\s\-]*pages?|multiple\s+pages?|separate\s+pages?|several\s+pages?|different\s+pages?|sub[\s\-]*pages?)\b/i.test(prompt);
  // Default to multi_page unless the user explicitly requested a single-page / landing page
  const effectivePageStructure = pageStructure || (wantsMultiPageExplicit ? "multi_page" : wantsSinglePageExplicit ? "single_page" : "multi_page");

  async function buildPlan(event) {
    event.preventDefault();
    setError("");
    if (studioQuota && !studioQuota.can_generate) {
      setError(studioQuota.reason || "You need at least 10 AI credits to plan and generate a website. Please top up your credits or upgrade your plan.");
      return;
    }
    if (prompt.trim().length < 10) {
      setError("Add a few details about your website (at least 10 characters) to continue.");
      promptRef.current?.focus();
      return;
    }
    if (!categoryId) {
      setError("Choose a category to continue.");
      return;
    }
    if (/\[[^\]]+\]/.test(prompt)) {
      setError("Replace any bracketed placeholders with your details before planning your website.");
      promptRef.current?.focus();
      return;
    }
    setLoadingPlan(true);
    buildStore.setPlanning(true);
    buildStore.setPrompt(prompt);
    buildStore.setProjectTitle(genre || prompt.slice(0, 30));
    planAbortRef.current?.abort();
    const controller = new AbortController();
    planAbortRef.current = controller;
    try {
      const token = await getToken();
      const result = await api.post("/studio/plan", {
        prompt,
        category: selectedCategory?.name || "Website",
        genre: genre.trim() || selectedCategory?.name || "Website",
        page_structure: effectivePageStructure,
        stack: "auto",
      }, token, { timeoutMs: 180000, signal: controller.signal });
      const planArch = result.plan.architecture_type || effectivePageStructure;
      const structuredPlan = {
        ...result.plan,
        stack: normalizeStudioStack(result.plan.stack),
        shared_shell: planArch === "single_page" ? null : normalizeSharedShell(result.plan.shared_shell),
        pages: (result.plan.pages || []).map((page) => ({
          ...page,
          included: true,
          selected_sections: [...(page.sections || [])],
        })),
      };
      setPlan(structuredPlan);
      buildStore.setPlan(structuredPlan);
      const prefilled = result.plan.prefilled_answers || {};
      setAnswers(prefilled);
      buildStore.setAnswers(prefilled);
      const prefilledIds = Object.keys(prefilled).filter((k) => String(prefilled[k]).trim().length > 0);
      setCompletedQuestions(prefilledIds);
      setSkippedQuestions([]);
      setBuildPrompt("");
      changeStep(2);
    } catch (err) {
      if (err?.cancelled || controller.signal.aborted) return;
      setError(err.message || "The Planning Agent could not create a plan.");
    } finally {
      if (planAbortRef.current === controller) {
        planAbortRef.current = null;
        setLoadingPlan(false);
        buildStore.setPlanning(false);
      }
    }
  }

  async function createBuildPrompt() {
    setLoadingBuildPrompt(true);
    setError("");
    promptAbortRef.current?.abort();
    const controller = new AbortController();
    promptAbortRef.current = controller;
    try {
      const token = await getToken();
      const result = await api.post("/studio/prompt", {
        prompt,
        category: selectedCategory?.name || "Website",
        genre: genre.trim() || selectedCategory?.name || "Website",
        page_structure: plan?.architecture_type || effectivePageStructure,
        plan,
        answers,
        image_urls: [],
        image_assets: uploadedAssets,
        stack: stack || "html-css-js",
      }, token, { timeoutMs: 180000, signal: controller.signal });
      setBuildPrompt(result.build_prompt || "");
    } catch (err) {
      if (err?.cancelled || controller.signal.aborted) return;
      setError(err.message || "The Planning Agent could not create the editable build prompt.");
    } finally {
      if (promptAbortRef.current === controller) {
        promptAbortRef.current = null;
        setLoadingBuildPrompt(false);
      }
    }
  }

  async function startGeneration() {
    setError("");
    try {
      const token = await getToken();
      let effectiveBuildPrompt = (buildPrompt || "").trim();
      if (effectiveBuildPrompt.length < 100) {
        setLoadingBuildPrompt(true);
        promptAbortRef.current?.abort();
        const controller = new AbortController();
        promptAbortRef.current = controller;
        try {
          const result = await api.post("/studio/prompt", {
            prompt,
            category: selectedCategory?.name || "Website",
            genre: genre.trim() || selectedCategory?.name || "Website",
            page_structure: plan?.architecture_type || effectivePageStructure,
            plan,
            answers,
            image_urls: [],
            image_assets: uploadedAssets,
            stack: stack || "html-css-js",
          }, token, { timeoutMs: 180000, signal: controller.signal });
          effectiveBuildPrompt = (result.build_prompt || "").trim();
          setBuildPrompt(effectiveBuildPrompt);
        } finally {
          if (promptAbortRef.current === controller) {
            promptAbortRef.current = null;
            setLoadingBuildPrompt(false);
          }
        }
      }

      const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(String(categoryId || ""));
      const matchedDbCat = categories.find((c) => c.slug === selectedCategory?.slug || c.name?.toLowerCase() === (selectedCategory?.name || "").toLowerCase());
      const effectiveCatId = isUuid ? categoryId : (matchedDbCat?.id || categories[0]?.id || null);
      const effectiveCatName = selectedCategory?.name || matchedDbCat?.name || "Website";
      await buildStore.startBuild({
        prompt,
        categoryId: effectiveCatId,
        categoryName: effectiveCatName,
        genre: genre.trim() || effectiveCatName || "Website",
        buildPrompt: effectiveBuildPrompt,
        plan,
        answers,
        uploadedAssets,
        stack: stack || "html-css-js",
        token,
        navigate,
      });
    } catch (err) {
      if (err?.cancelled) return;
      setError(err.message || "Studio generation failed. Your plan and answers are still here.");
    }
  }

  function deduceImageTarget(field, fileName) {
    const fieldRole = typeof field === "object" ? field?.role : field;
    const fieldLabel = typeof field === "object" ? field?.label : "";
    const fieldHint = typeof field === "object" ? field?.hint : "";
    const combined = `${fieldRole || ""} ${fieldLabel || ""} ${fieldHint || ""} ${fileName || ""}`.toLowerCase();

    const pages = (plan?.pages || []).filter((p) => p.included !== false || p.required);

    for (const p of pages) {
      const stem = p.filename.replace(/\.html$/, "").toLowerCase();
      const pName = (p.name || "").toLowerCase();
      if (combined.includes(stem) || (pName && combined.includes(pName))) {
        return { page_target: p.filename, role: stem };
      }
    }

    if (/\b(?:room|suite|bed|accommodation|stay|chamber)\b/i.test(combined)) {
      const match = pages.find((p) => /room|suite|stay/i.test(p.filename + (p.name || "")));
      return { page_target: match ? match.filename : "rooms.html", role: "rooms" };
    }
    if (/\b(?:dining|food|dish|restaurant|menu|chef|cuisine|eatery|bar|wine)\b/i.test(combined)) {
      const match = pages.find((p) => /dining|restaurant|menu|food/i.test(p.filename + (p.name || "")));
      return { page_target: match ? match.filename : "dining.html", role: "dining" };
    }
    if (/\b(?:amenit|spa|pool|gym|fitness|wellness|conference|boardroom|meeting)\b/i.test(combined)) {
      const match = pages.find((p) => /amenit|spa|wellness|facility/i.test(p.filename + (p.name || "")));
      return { page_target: match ? match.filename : "amenities.html", role: "amenities" };
    }
    if (/\b(?:contact|reach|location|map|address|concierge|reception|lobby)\b/i.test(combined)) {
      const match = pages.find((p) => /contact|location/i.test(p.filename + (p.name || "")));
      return { page_target: match ? match.filename : "contact.html", role: "contact" };
    }
    if (/\b(?:façade|facade|exterior|entrance|building|hero|banner|cover)\b/i.test(combined)) {
      return { page_target: "index.html", role: "hero" };
    }
    if (/\b(?:logo|brand|signage)\b/i.test(combined)) {
      return { page_target: "all", role: "logo" };
    }
    if (/\b(?:portrait|profile|avatar|team|staff|founder|headshot)\b/i.test(combined)) {
      const match = pages.find((p) => /about|team/i.test(p.filename + (p.name || "")));
      return { page_target: match ? match.filename : "index.html", role: "portrait" };
    }

    return { page_target: "index.html", role: fieldRole || "general" };
  }

  async function uploadPortfolioImages(fieldOrRole, fileList) {
    const files = Array.from(fileList || []).filter((file) => file.type.startsWith("image/"));
    if (!files.length) return;
    setUploadingImages(true);
    setError("");
    try {
      const token = await getToken();
      const remaining = Math.max(0, 16 - uploadedAssets.length);
      for (const file of files.slice(0, remaining)) {
        const form = new FormData();
        form.append("file", file);
        const response = await fetch(`${API_URL}/files/upload`, {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
          body: form,
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok || !result.url) throw new Error(result.detail || `Could not upload ${file.name}.`);

        const cleanName = file.name.replace(/\.[^.]+$/, "").replace(/[-_]+/g, " ");
        const { page_target, role } = deduceImageTarget(fieldOrRole, file.name);

        let defaultTitle = cleanName;
        if (/^images?\s*\(\d+\)$/i.test(cleanName) || /^unnamed$/i.test(cleanName)) {
          const fieldLabel = typeof fieldOrRole === "object" ? fieldOrRole.label : "";
          defaultTitle = fieldLabel ? `${fieldLabel} photo` : cleanName;
        }

        setUploadedAssets((current) => [
          ...current,
          {
            url: result.url,
            name: file.name,
            role,
            page_target,
            title: defaultTitle,
            alt: defaultTitle,
            caption: "",
            section_target: "content",
          },
        ]);
        setBuildPrompt("");
      }
    } catch (err) {
      setError(err.message || "Image upload failed.");
    } finally {
      setUploadingImages(false);
    }
  }

  function updateAnswer(id, value) {
    setAnswers((current) => ({ ...current, [id]: value }));
    setBuildPrompt("");
  }

  function submitClarification(question, index) {
    const id = question.id || `q-${index}`;
    const value = String(answers[id] || "").trim();
    if (!value && question.required) return;
    if (value) setCompletedQuestions((current) => [...new Set([...current, id])]);
    else setSkippedQuestions((current) => [...new Set([...current, id])]);
  }

  function togglePlanPage(filename) {
    setBuildPrompt("");
    setPlan((current) => ({
      ...current,
      pages: current.pages.map((page) => page.filename === filename && !page.required
        ? { ...page, included: page.included === false }
        : page),
    }));
  }

  function togglePageSection(filename, section) {
    setBuildPrompt("");
    setPlan((current) => ({
      ...current,
      pages: current.pages.map((page) => {
        if (page.filename !== filename) return page;
        const selected = page.selected_sections || page.sections || [];
        if (selected.includes(section) && selected.length <= 1) return page;
        return {
          ...page,
          selected_sections: selected.includes(section)
            ? selected.filter((item) => item !== section)
            : [...selected, section],
        };
      }),
    }));
  }

  function toggleAllSectionsForPage(filename, selectAll) {
    setBuildPrompt("");
    setPlan((current) => ({
      ...current,
      pages: current.pages.map((page) => page.filename !== filename ? page : {
        ...page,
        selected_sections: selectAll ? [...(page.sections || [])] : (page.sections || []).slice(0, 1),
      }),
    }));
  }

  function toggleSharedShellSection(shellKey, section) {
    setBuildPrompt("");
    setPlan((current) => {
      if ((current?.architecture_type || effectivePageStructure) === "single_page") return current;
      const shell = normalizeSharedShell(current.shared_shell);
      const part = shell[shellKey];
      if (!part) return current;
      const selected = part.selected_sections || part.sections || [];
      if (selected.includes(section) && selected.length <= 1) return current;
      return {
        ...current,
        shared_shell: {
          ...shell,
          [shellKey]: {
            ...part,
            selected_sections: selected.includes(section)
              ? selected.filter((item) => item !== section)
              : [...selected, section],
          },
        },
      };
    });
  }

  function toggleAllSharedShellSections(shellKey, selectAll) {
    setBuildPrompt("");
    setPlan((current) => {
      if ((current?.architecture_type || effectivePageStructure) === "single_page") return current;
      const shell = normalizeSharedShell(current.shared_shell);
      const part = shell[shellKey];
      if (!part) return current;
      return {
        ...current,
        shared_shell: {
          ...shell,
          [shellKey]: {
            ...part,
            selected_sections: selectAll ? [...(part.sections || [])] : (part.sections || []).slice(0, 1),
          },
        },
      };
    });
  }

  const isSinglePagePlan = (plan?.architecture_type || effectivePageStructure) === "single_page";
  const sharedShellEntries = (() => {
    if (isSinglePagePlan) return [];
    const shell = normalizeSharedShell(plan?.shared_shell);
    return [
      { key: "navbar", ...shell.navbar },
      { key: "footer", ...shell.footer },
    ];
  })();

  const selectedPageCount = plan?.pages?.filter((page) => page.included !== false || page.required).length || 0;
  const clarificationQuestions = plan?.questions || [];
  const hasQuestions = clarificationQuestions.length > 0;
  const activeClarificationIndex = clarificationQuestions.findIndex((question, index) => {
    const id = question.id || `q-${index}`;
    return !completedQuestions.includes(id) && !skippedQuestions.includes(id);
  });
  const clarificationsComplete = activeClarificationIndex < 0;
  const answeredCount = completedQuestions.length + skippedQuestions.length;

  const palette = plan?.design_system || {};
  const safeColor = (value, fallback) => /^#[0-9a-f]{6}$/i.test(String(value || "")) ? value : fallback;
  const previewImage = uploadedAssets[0]?.url;

  const defaultUploadFields = [
    { role: "general", label: `${genre || selectedCategory?.name || "Project"} brand & key images`, hint: "Logo, products, location, or key visuals relevant to this project", multiple: true },
    { role: "project", label: `${genre || selectedCategory?.name || "Project"} photos & examples`, hint: "Real work, services, spaces, or examples relevant to this project", multiple: true },
  ];
  const uploadFields = plan?.image_uploads?.length ? plan.image_uploads
    : isPortfolioRequest ? [
      { role: "portrait", label: "Portrait", hint: "Your profile photo or headshot", multiple: false },
      { role: "skills", label: "Skills & tools", hint: "Logos for your skills or tools", multiple: true },
      { role: "project", label: "Projects", hint: "Screenshots or photos of your work", multiple: true },
    ]
      : isConstructionRequest ? [
        { role: "project", label: "Completed projects", hint: "Real site photos or project images", multiple: true },
        { role: "team", label: "Team", hint: "Your real crew or team photos", multiple: true },
        { role: "equipment", label: "Equipment & work sites", hint: "Your equipment or active job-site photos", multiple: true },
      ]
        : (UPLOAD_FIELD_SETS.find(([pattern]) => pattern.test(siteImageContext))?.[1] || defaultUploadFields);

  /* ── Journey rail: which stage is the person on? ── */
  const stages = [
    { key: "idea", step: 1, label: "Your idea", icon: Sprout },
    { key: "pages", step: 2, label: "Pages & design", icon: Leaf },
    ...(hasQuestions ? [{ key: "questions", step: 3, label: `Questions ${completedQuestions.length}/${clarificationQuestions.length}`, icon: TreeDeciduous }] : []),
    { key: "build", step: 4, label: "Assets & build", icon: Apple },
  ];
  const stageIndex = isGenerating ? stages.length - 1 : !plan ? 0 : Math.max(0, stages.findIndex((s) => s.step === currentStep));

  const quotaBlocked = !!(studioQuota && !studioQuota.can_generate);
  const compactHero = !!plan || loadingPlan;

  return (
    <div className="studio-app">
      <div className="studio-sun" aria-hidden="true" />
      <div className="studio-meadow" aria-hidden="true" />
      <Navbar />
      <main className="studio-main">
        <motion.button
          type="button"
          onClick={() => navigate("/marketplace")}
          initial={{ opacity: 0, x: -10 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.35, ease: EASE }}
          className="studio-back"
        >
          <ArrowLeft size={15} /> Back to marketplace
        </motion.button>

        {/* ── Hero ── */}
        <header className={`studio-hero ${compactHero ? "is-compact" : ""}`}>
          <div className="studio-hero-copy">
            <motion.p
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, ease: EASE }}
              className="studio-hero-badge"
            >
              <span className="studio-beacon" aria-hidden="true" />
              Your private automated website studio
            </motion.p>
            <h1>
              <Words words={["From", "a", "rough", "idea"]} delay={0.06} />
              <br />
              <span className="studio-hero-accent"><Words words={["to", "a", "complete", "website."]} delay={0.28} /></span>
            </h1>
            {!compactHero && (
              <>
                <motion.p
                  className="studio-hero-lede"
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.5, delay: 0.48, ease: EASE }}
                >
                  Shape the plan, tune your colors live, and let nine specialized agents grow a responsive website or full-stack app from your brief.
                </motion.p>
                <motion.ul
                  className="studio-hero-points"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.45, delay: 0.58, ease: EASE }}
                >
                  <li><Cpu size={14} /> 9 synthesis engines</li>
                  <li><Layers size={14} /> Multi-page and full-stack</li>
                  <li><Eye size={14} /> Live visual preview</li>
                  <li><CheckCircle2 size={14} /> Zero-placeholder audit</li>
                </motion.ul>
              </>
            )}
          </div>
          {!compactHero && (
            <div className="studio-hero-art" aria-hidden="true">
              <span className="studio-orb-sun" />
              <span className="studio-leaf studio-leaf-a" />
              <span className="studio-leaf studio-leaf-b" />
              <span className="studio-leaf studio-leaf-c" />
              <span className="studio-stem" />
            </div>
          )}
        </header>

        {/* ── Journey rail ── */}
        {!isGenerating && !loadingPlan && (
          <nav className="studio-journey" aria-label="Progress" style={{ "--p": stages.length > 1 ? stageIndex / (stages.length - 1) : 0 }}>
            <div className="studio-journey-track" aria-hidden="true"><i /></div>
            <ol>
              {stages.map((s, i) => {
                const Icon = s.icon;
                const done = i < stageIndex;
                const clickable = !!plan && i > 0;
                return (
                  <li key={s.key}>
                    <button
                      type="button"
                      disabled={!clickable}
                      aria-current={i === stageIndex ? "step" : undefined}
                      onClick={() => clickable && setCurrentStep(s.step)}
                      className={`studio-stage ${i === stageIndex ? "is-active" : ""} ${done ? "is-done" : ""}`}
                    >
                      <span className="studio-stage-icon">{done ? <Check size={16} /> : <Icon size={16} />}</span>
                      <span className="studio-stage-label">{s.label}</span>
                    </button>
                  </li>
                );
              })}
            </ol>
          </nav>
        )}

        {loadingPlan ? (
          /* ── Planning loader ── */
          <motion.section
            initial={{ opacity: 0, scale: 0.985, y: 14 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            transition={{ duration: 0.4, ease: EASE }}
            className="studio-card studio-loader"
            aria-live="polite"
          >
            <div className="studio-grow" aria-hidden="true">
              <span className="studio-grow-ring" />
              <span className="studio-grow-ring is-delayed" />
              <Sprout size={34} />
            </div>
            <p className="studio-badge is-live"><LoaderCircle size={14} className="animate-spin" /> Planning Agent is working</p>
            <h2>Planning your website</h2>
            <p className="studio-lede">
              Reading your brief for <strong>{genre || selectedCategory?.name || "your website"}</strong> to decide on pages, sections, and a creative direction.
            </p>
            <ul className="studio-loader-steps">
              {[
                { label: "Understanding your requirements and audience", state: "done" },
                { label: "Choosing between a static site and a full-stack app", state: "active" },
                { label: "Drafting pages and section components", state: "pending" },
                { label: "Picking typography and a color palette", state: "pending" },
              ].map((item, i) => (
                <motion.li
                  key={item.label}
                  initial={{ opacity: 0, x: -10 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ duration: 0.35, delay: 0.05 + i * 0.08 }}
                  className={`is-${item.state}`}
                >
                  {item.state === "done" ? <Check size={16} /> : item.state === "active" ? <LoaderCircle size={16} className="animate-spin" /> : <span className="studio-dot" />}
                  <span>{item.label}</span>
                </motion.li>
              ))}
            </ul>
          </motion.section>
        ) : !plan ? (
          /* ── Step 1: brief ── */
          <motion.form
            onSubmit={buildPlan}
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.48, delay: 0.18, ease: EASE }}
            className="studio-brief-layout"
          >
            <div className="studio-card studio-brief-main">
              <div className="studio-field">
                <div className="studio-field-head">
                  <label htmlFor="studio-website-brief">Tell us about your website</label>
                  <span>At least 10 characters</span>
                </div>
                <p className="studio-hint">A few notes are enough. You can refine the details in the next step.</p>
                <textarea
                  ref={promptRef}
                  id="studio-website-brief"
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  rows={6}
                  placeholder={"I need a website for [business or project].\nIt is for [the people you want to reach].\nPlease include [important pages, content, or features].\nThe main thing visitors should do is [action].\nI want it to feel [style, mood, or colors]."}
                  className="studio-textarea"
                />
                <div className="studio-field-foot">
                  <span>Helpful details: audience, what you offer, key content, and visual style.</span>
                  <span>{prompt.length.toLocaleString()} characters · Unlimited</span>
                </div>
              </div>

              <fieldset className="studio-fieldset">
                <legend>How many pages should your website have?</legend>
                <div className="studio-arch-grid">
                  {[
                    { value: "single_page", title: "Single page", description: "One scrolling page with all content and sections." },
                    { value: "multi_page", title: "Multiple pages", description: "Separate pages for the main parts of your website." },
                  ].map((option) => (
                    <label key={option.value} className={`studio-arch ${effectivePageStructure === option.value ? "is-selected" : ""}`}>
                      <input className="sr-only" type="radio" name="page-structure" value={option.value} checked={effectivePageStructure === option.value} onChange={() => setPageStructure(option.value)} required />
                      <span className="studio-radio" aria-hidden="true" />
                      <span>
                        <strong>{option.title}</strong>
                        <small>{option.description}</small>
                      </span>
                    </label>
                  ))}
                </div>
              </fieldset>

              <div className="studio-two-col">
                <div className="studio-field">
                  <label htmlFor="studio-category-select">Marketplace category</label>
                  <select
                    id="studio-category-select"
                    value={categoryId}
                    onChange={(e) => {
                      const newId = e.target.value;
                      setCategoryId(newId);
                      const cat = displayCategories.find((c) => String(c.id) === String(newId) || c.slug === newId);
                      if (cat?.subCategories?.length && !genre) setGenre(cat.subCategories[0]);
                    }}
                    className="studio-select"
                  >
                    <option value="">Choose a category ({displayCategories.length} available)</option>
                    {displayCategories.map((item) => (
                      <option key={item.id || item.slug} value={item.id || item.slug}>{item.name}</option>
                    ))}
                  </select>
                </div>
                <div className="studio-field">
                  <label htmlFor="studio-genre-input">Genre or site type</label>
                  <input
                    id="studio-genre-input"
                    value={genre}
                    onChange={(e) => setGenre(e.target.value)}
                    maxLength={100}
                    placeholder="e.g. Resort hotel, coffee shop, SaaS dashboard"
                    className="studio-input"
                  />
                </div>
              </div>

              <AnimatePresence>
                {availableSubCategories.length > 0 && (
                  <motion.div
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -4 }}
                    transition={{ duration: 0.25 }}
                    className="studio-specialties"
                  >
                    <p><Tag size={14} /> Popular {selectedCategory?.name} specialties. Pick one to fill in the site type.</p>
                    <div className="studio-chips">
                      {availableSubCategories.map((sub) => (
                        <motion.button
                          key={sub}
                          type="button"
                          whileHover={{ y: -1 }}
                          whileTap={{ scale: 0.96 }}
                          onClick={() => setGenre(sub)}
                          className={`studio-chip ${genre.toLowerCase() === sub.toLowerCase() ? "is-active" : ""}`}
                        >
                          {sub}
                        </motion.button>
                      ))}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>

              <p className="studio-status" role="status" aria-live="polite">
                {prompt.trim().length < 10
                  ? "Add at least 10 characters of detail so the planner can use your requirements."
                  : !categoryId
                    ? "Choose a category to continue."
                    : /\[[^\]]+\]/.test(prompt)
                      ? "Replace any bracketed placeholders with your details."
                      : "Your brief is ready. You can still refine the content in the next step."}
              </p>
              {error && <p role="alert" className="studio-alert is-error">{error}</p>}
              <motion.button
                type="submit"
                whileHover={{ y: -1.5 }}
                whileTap={{ scale: 0.985 }}
                disabled={loadingPlan || quotaBlocked || !categoryId || !effectivePageStructure || prompt.trim().length < 10}
                className="studio-btn is-primary"
              >
                {quotaBlocked ? (
                  <><Lock size={17} /><span>Need 10 credits to plan</span></>
                ) : (
                  <><WandSparkles size={17} /><span>Plan my website</span><ArrowRight size={16} /></>
                )}
              </motion.button>
            </div>

            {/* Aside: credits + what will be built */}
            <aside className="studio-brief-aside">
              {studioQuota && (quotaBlocked ? (
                <div className="studio-side-card is-warn">
                  <AlertCircle size={20} />
                  <div>
                    <strong>Credits depleted ({studioQuota.ai_credits ?? 0} of 10 needed)</strong>
                    <p>{studioQuota.reason || "You need at least 10 credits to plan or generate a website. Buy credits or upgrade your plan."}</p>
                    <button type="button" onClick={() => navigate("/pricing")} className="studio-btn is-dark is-small">Buy credits or upgrade</button>
                  </div>
                </div>
              ) : (
                <div className="studio-side-card is-ok">
                  <Sparkles size={20} />
                  <div>
                    <strong>{studioQuota.ai_credits ?? 0} credits available</strong>
                    <p>Generating a complete website uses 10 credits.</p>
                  </div>
                </div>
              ))}

              <div className="studio-side-card">
                <h3>What Studio will build</h3>
                <dl className="studio-facts">
                  <div><dt>Stack</dt><dd>Decided after planning</dd></div>
                  <div><dt>Structure</dt><dd>{effectivePageStructure === "single_page" ? "Single page" : "Multiple pages"}</dd></div>
                  <div><dt>Category</dt><dd>{selectedCategory?.name || "Not chosen yet"}</dd></div>
                  <div><dt>Site type</dt><dd>{genre || "Not set"}</dd></div>
                </dl>
                <p className="studio-hint">After planning your pages and features, Studio checks whether Full-Stack (React · Python · PostgreSQL) is needed or Static (HTML · CSS · JS) is best.</p>
              </div>
            </aside>
          </motion.form>
        ) : isGenerating ? (
          /* ── Live generation ── */
          <motion.section
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4, ease: EASE }}
            className="studio-card studio-gen"
          >
            <div className="studio-card-head">
              <div className="studio-gen-title">
                <span className="studio-section-icon is-big"><LoaderCircle size={22} className="animate-spin" /></span>
                <div>
                  <p className="studio-kicker">Building in progress</p>
                  <h2>{currentActiveAgent || "Nine focused agents at work"}</h2>
                </div>
              </div>
              <span className="studio-badge">{completedAgentCount} of {pipelineAgents.length} agents done</span>
            </div>

            <div className="studio-pipeline">
              {pipelineAgents.map((agentName, idx) => {
                const latestStatus = getAgentState(agentName);
                const failed = latestStatus === "failed";
                const warned = latestStatus === "warning" || latestStatus === "skipped";
                const completed = latestStatus === "completed";
                const isActive = !failed && !warned && !completed && currentActiveAgent === agentName;
                const isDone = completed;
                return (
                  <div key={agentName} className={`studio-node ${failed ? "is-failed" : warned ? "is-warning" : isActive ? "is-active" : isDone ? "is-done" : ""}`}>
                    <span className="studio-node-mark">
                      {failed || warned ? "!" : isActive ? <LoaderCircle size={13} className="animate-spin" /> : isDone ? <Check size={13} /> : idx + 1}
                    </span>
                    <span>
                      <strong>{agentName.replace(/\s+Agent$/, "")}</strong>
                      <small>{failed ? "Failed" : warned ? "Warning" : isActive ? "Working" : isDone ? "Done" : "Queued"}</small>
                    </span>
                  </div>
                );
              })}
            </div>

            <div className="studio-stream-panel">
              <div className="studio-stream-head">
                <div>
                  <h3>Live agent stream</h3>
                  <p>Real-time progress and file outputs.</p>
                </div>
                <span className="studio-live"><i /> Live</span>
              </div>
              <div className="studio-progress" aria-live="polite">
                <div>
                  <strong>{completedAgentCount} of {pipelineAgents.length} agents complete</strong>
                  <span>{remainingAgentCount} remaining</span>
                </div>
                <div className="studio-progress-track" role="progressbar" aria-valuemin={0} aria-valuemax={pipelineAgents.length} aria-valuenow={completedAgentCount} aria-label="Agent completion progress">
                  <i style={{ width: `${pipelineAgents.length ? (completedAgentCount / pipelineAgents.length) * 100 : 0}%` }} />
                </div>
              </div>
              <div ref={liveStreamRef} className="studio-stream" aria-live="polite" aria-relevant="additions text">
                {currentEvents.length === 0 ? (
                  <p className="studio-stream-empty">Starting your build session…</p>
                ) : (
                  currentEvents.map((event) => {
                    const agentLabel = event.agent || (event.type === "page" ? "Frontend Dev Agent" : "Pipeline");
                    const detailText = event.detail || (event.type === "page" && event.name ? `Building ${event.name} page (${event.filename || "HTML"})…` : event.name || event.message || event.type);
                    const stateClass = event.status === "failed" ? "is-failed" : event.status === "warning" || event.status === "skipped" ? "is-warning" : event.status === "completed" ? "is-completed" : "is-active";
                    return (
                      <div key={event.key} className={`studio-event ${stateClass}`}>
                        <b>{agentLabel}</b> {detailText}
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          </motion.section>
        ) : (
          <AnimatePresence mode="wait">
            {/* ── Step 2: pages & design ── */}
            {currentStep === 2 && (
              <motion.div
                key="step-2"
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.3, ease: EASE }}
                className="studio-step"
              >
                <section className="studio-card">
                  <div className="studio-card-head">
                    <div>
                      <p className="studio-kicker">Proposal from the Planning Agent</p>
                      <h2>{plan.title}</h2>
                      <p className="studio-lede">{plan.summary}</p>
                    </div>
                    <span className="studio-badge">{selectedPageCount} of {plan.pages.length} {plan.pages.length === 1 ? "page" : "pages"}</span>
                  </div>

                  <div className="studio-subhead">
                    <h3>Pages and sections</h3>
                    <p>
                      {isSinglePagePlan
                        ? "All content lives in one scrolling page (index.html) with in-page section navigation and an inline header and footer. Choose which sections to include below."
                        : "Navbar and Footer are generated separately as shared partials and embedded into every page after generation. Toggle pages or sections below."}
                    </p>
                  </div>

                  {!isSinglePagePlan && sharedShellEntries.length > 0 && (
                    <div className="studio-pages is-grid studio-shell-cards">
                      {sharedShellEntries.map((part) => {
                        const selectedSections = part.selected_sections || part.sections || [];
                        return (
                          <article key={part.filename} className="studio-page is-shared">
                            <div className="studio-page-top">
                              <label className="studio-page-check">
                                <input type="checkbox" checked={true} disabled={true} readOnly />
                                <span>{part.name}</span>
                              </label>
                              <span className="studio-pill is-shared">Shared &bull; Embedded</span>
                            </div>
                            <p className="studio-page-purpose">
                              {part.purpose} <code>{part.filename}</code>
                            </p>
                            <div className="studio-sections">
                              <div className="studio-sections-head">
                                <span>Sections <em>{selectedSections.length}/{part.sections.length}</em></span>
                                {part.sections.length > 2 && (
                                  <span className="studio-link-group">
                                    <button type="button" onClick={() => toggleAllSharedShellSections(part.key, true)}>Select all</button>
                                    <button type="button" onClick={() => toggleAllSharedShellSections(part.key, false)}>Reset</button>
                                  </span>
                                )}
                              </div>
                              <div className="studio-chips" role="group" aria-label={`Sections for ${part.name}`}>
                                {part.sections.map((section, sIdx) => {
                                  const info = formatSectionDisplay(section);
                                  const selected = selectedSections.some((s) => formatSectionDisplay(s).title.toLowerCase() === info.title.toLowerCase() || s === section);
                                  return (
                                    <button
                                      key={info.title + "-" + sIdx}
                                      type="button"
                                      role="checkbox"
                                      aria-checked={selected}
                                      onClick={() => toggleSharedShellSection(part.key, section)}
                                      title={info.desc ? `${info.title}: ${info.desc}` : info.title}
                                      className={`studio-chip is-section ${selected ? "is-active" : ""}`}
                                    >
                                      {selected && <Check size={12} />}
                                      {info.title}
                                    </button>
                                  );
                                })}
                              </div>
                            </div>
                          </article>
                        );
                      })}
                    </div>
                  )}

                  <div className={`studio-pages ${plan.pages.length > 1 ? "is-grid" : ""}`}>
                    {plan.pages.map((page) => {
                      const selectedSections = page.selected_sections || page.sections || [];
                      return (
                        <article key={page.filename} className={`studio-page ${page.included === false ? "is-excluded" : ""}`}>
                          <div className="studio-page-top">
                            <label className="studio-page-check">
                              <input
                                type="checkbox"
                                checked={page.included !== false || page.required}
                                disabled={!!page.required}
                                onChange={() => togglePlanPage(page.filename)}
                              />
                              <span>{page.name}</span>
                            </label>
                            <span className={`studio-pill ${page.required ? "is-required" : page.included === false ? "is-off" : "is-optional"}`}>
                              {page.required ? "Required" : page.included === false ? "Excluded" : "Optional"}
                            </span>
                          </div>
                          <p className="studio-page-purpose">{page.purpose}</p>
                          {!!page.sections?.length && (
                            <div className="studio-sections">
                              <div className="studio-sections-head">
                                <span>Sections <em>{selectedSections.length}/{page.sections.length}</em></span>
                                {page.sections.length > 2 && page.included !== false && (
                                  <span className="studio-link-group">
                                    <button type="button" onClick={() => toggleAllSectionsForPage(page.filename, true)}>Select all</button>
                                    <button type="button" onClick={() => toggleAllSectionsForPage(page.filename, false)}>Reset</button>
                                  </span>
                                )}
                              </div>
                              <div className="studio-chips" role="group" aria-label={`Sections for ${page.name}`}>
                                {page.sections.map((section, sIdx) => {
                                  const info = formatSectionDisplay(section);
                                  const selected = selectedSections.some((s) => formatSectionDisplay(s).title.toLowerCase() === info.title.toLowerCase() || s === section);
                                  return (
                                    <button
                                      key={info.title + "-" + sIdx}
                                      type="button"
                                      role="checkbox"
                                      aria-checked={selected}
                                      disabled={page.included === false}
                                      onClick={() => togglePageSection(page.filename, section)}
                                      title={info.desc ? `${info.title}: ${info.desc}` : info.title}
                                      className={`studio-chip is-section ${selected ? "is-active" : ""}`}
                                    >
                                      {selected && <Check size={12} />}
                                      {info.title}
                                    </button>
                                  );
                                })}
                              </div>
                            </div>
                          )}
                        </article>
                      );
                    })}
                  </div>

                  {plan.design_direction && (
                    <aside className="studio-direction">
                      <h3><Leaf size={16} /> Creative direction</h3>
                      <p>{plan.design_direction}</p>
                    </aside>
                  )}
                </section>

                {/* Visual concept */}
                <section className="studio-card">
                  <div className="studio-card-head">
                    <div>
                      <p className="studio-kicker">UI Designer Agent</p>
                      <h2>Visual direction and colors</h2>
                    </div>
                    {palette.aesthetic_direction && (
                      <span className={`studio-badge ${palette.aesthetic_direction === "dark_luxe" ? "is-dark" : ""}`}>
                        {palette.aesthetic_direction === "dark_luxe" ? "Dark luxe contrast" : "Clean modern editorial"}
                      </span>
                    )}
                  </div>
                  <div className="studio-concept" style={{ backgroundColor: safeColor(palette.background, "#f7f3ec"), color: safeColor(palette.text, "#111111") }}>
                    <div className="studio-concept-bar">
                      <strong>{plan.title}</strong>
                      <span>{plan.pages.filter((page) => page.included !== false || page.required).slice(0, 3).map((page) => <em key={page.filename}>{page.name}</em>)}</span>
                    </div>
                    <div className="studio-concept-body">
                      <div>
                        <small style={{ color: safeColor(palette.primary, "#f94406") }}>{genre || selectedCategory?.name || "Website"}</small>
                        <h3>{plan.preview?.headline || plan.title}</h3>
                        <p>{plan.preview?.subheadline || plan.summary}</p>
                        <span className="studio-concept-cta" style={{ backgroundColor: safeColor(palette.primary, "#f94406") }}>
                          {(() => {
                            const act = plan.preview?.primary_action;
                            if (!act) return "Explore";
                            if (typeof act === "object") return act.label || act.text || "Explore";
                            const str = String(act).trim();
                            if (str.startsWith("{") && str.includes("label")) {
                              const m = str.match(/['"]label['"]\s*:\s*['"]([^'"]+)['"]/);
                              if (m) return m[1];
                            }
                            return str;
                          })()}
                        </span>
                      </div>
                      <div className="studio-concept-media" style={{ background: `linear-gradient(135deg, ${safeColor(palette.primary, "#f94406")}55, ${safeColor(palette.accent, "#ff6b2b")}66)` }}>
                        {previewImage && <img src={previewImage} alt="Selected visual direction" />}
                        <i style={{ background: `linear-gradient(135deg, ${safeColor(palette.primary, "#f94406")}55, transparent 75%)` }} />
                        <span style={{ backgroundColor: `${safeColor(palette.surface, "#ffffff")}44` }}>{palette.image_treatment || "Visual story"}</span>
                      </div>
                    </div>
                  </div>

                  <div className="studio-palette-row">
                    <div className="studio-palette">
                      <span>Customize palette</span>
                      {[
                        { label: "Primary", color: palette.primary || "#f94406" },
                        { label: "Accent", color: palette.accent || "#ff6b2b" },
                        { label: "Surface", color: palette.surface || "#ffffff" },
                        { label: "Canvas", color: palette.background || "#111111" },
                      ].map((item) => (
                        <label key={item.label} className="studio-color-control" title={`Change ${item.label.toLowerCase()} color`}>
                          <span>{item.label}</span>
                          <input
                            type="color"
                            aria-label={`${item.label} color`}
                            value={safeColor(item.color, "#f94406")}
                            onChange={(event) => {
                              const scrollY = window.scrollY;
                              const key = item.label === "Canvas" ? "background" : item.label.toLowerCase();
                              const color = event.target.value;
                              setPlan((current) => ({
                                ...current,
                                design_system: { ...(current.design_system || {}), [key]: color },
                              }));
                              setBuildPrompt("");
                              requestAnimationFrame(() => {
                                requestAnimationFrame(() => window.scrollTo(0, scrollY));
                              });
                            }}
                          />
                          <code>{item.color}</code>
                        </label>
                      ))}
                    </div>
                    <div className="studio-meta-tags">
                      <span>Fluid type: <code>{palette.fluid_heading_clamp ? "clamp()" : "responsive"}</code></span>
                      <span>Touch targets: <strong>{palette.min_touch_target || "44px"}</strong></span>
                      <span className="is-good">No horizontal overflow</span>
                    </div>
                  </div>
                </section>

                <div className="studio-actions">
                  <button type="button" onClick={() => { setPlan(null); changeStep(1); }} className="studio-btn is-ghost">
                    <ArrowLeft size={15} /> Edit project brief
                  </button>
                  <button type="button" onClick={() => changeStep(hasQuestions ? 3 : 4)} className="studio-btn is-primary">
                    <span>{hasQuestions ? "Continue to questions" : "Continue to assets and build"}</span>
                    <ArrowRight size={15} />
                  </button>
                </div>
              </motion.div>
            )}

            {/* ── Step 3: clarification questions ── */}
            {currentStep === 3 && (
              <motion.div
                key="step-3"
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.3, ease: EASE }}
                className="studio-step"
              >
                <section className="studio-card">
                  <div className="studio-card-head">
                    <div>
                      <p className="studio-kicker">A few quick questions</p>
                      <h2>Help the agents get the details right</h2>
                      <p className="studio-lede">Your answers shape the copy, sections, and tone of your site.</p>
                    </div>
                    <span className="studio-badge">{answeredCount} of {clarificationQuestions.length} answered</span>
                  </div>

                  <div className="studio-chat">
                    {clarificationQuestions.map((question, index) => {
                      const id = question.id || `q-${index}`;
                      const wasAnswered = completedQuestions.includes(id);
                      const wasSkipped = skippedQuestions.includes(id);
                      if (!wasAnswered && !wasSkipped) return null;
                      return (
                        <motion.div key={id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }} className="studio-chat-pair">
                          <div className="studio-chat-q"><span className="studio-avatar"><Leaf size={14} /></span>{question.question}</div>
                          <div className="studio-chat-a">{wasSkipped ? "Skipped for now" : answers[id]}</div>
                        </motion.div>
                      );
                    })}

                    {activeClarificationIndex >= 0 ? (() => {
                      const question = clarificationQuestions[activeClarificationIndex];
                      const id = question.id || `q-${activeClarificationIndex}`;
                      const value = answers[id] || "";
                      return (
                        <motion.div key={id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }} className="studio-active-q">
                          <p className="studio-active-count">Question {answeredCount + 1} of {clarificationQuestions.length}</p>
                          <label htmlFor={`active-${id}`}>
                            {question.question}{question.required && <abbr title="Required" className="studio-req">*</abbr>}
                          </label>
                          {question.input_type === "select" ? (
                            <select id={`active-${id}`} value={value} onChange={(event) => updateAnswer(id, event.target.value)} className="studio-select">
                              <option value="">Choose an answer</option>
                              {(question.options || []).map((option) => <option key={option} value={option}>{option}</option>)}
                            </select>
                          ) : question.input_type === "textarea" ? (
                            <textarea id={`active-${id}`} value={value} onChange={(event) => updateAnswer(id, event.target.value)} placeholder={question.placeholder || "Type your answer…"} rows={4} className="studio-textarea" />
                          ) : (
                            <input id={`active-${id}`} value={value} onChange={(event) => updateAnswer(id, event.target.value)} placeholder={question.placeholder || "Type your answer…"} className="studio-input" />
                          )}
                          <div className="studio-actions is-end">
                            {!question.required && (
                              <button type="button" onClick={() => submitClarification(question, activeClarificationIndex)} className="studio-btn is-ghost is-small">Skip</button>
                            )}
                            <button type="button" onClick={() => submitClarification(question, activeClarificationIndex)} disabled={!value.trim()} className="studio-btn is-primary is-small">
                              <span>Next</span><ArrowRight size={14} />
                            </button>
                          </div>
                        </motion.div>
                      );
                    })() : (
                      <div className="studio-alert is-ok studio-done-note">
                        <CheckCircle2 size={22} />
                        <div>
                          <strong>All questions answered</strong>
                          <p>You can now add images and review your build brief.</p>
                        </div>
                      </div>
                    )}
                  </div>
                </section>

                <div className="studio-actions">
                  <button type="button" onClick={() => changeStep(2)} className="studio-btn is-ghost">
                    <ArrowLeft size={15} /> Back to pages and design
                  </button>
                  <button type="button" onClick={() => changeStep(4)} className="studio-btn is-primary">
                    <span>Continue to assets and build</span><ArrowRight size={15} />
                  </button>
                </div>
              </motion.div>
            )}

            {/* ── Step 4: assets & build ── */}
            {currentStep === 4 && (
              <motion.div
                key="step-4"
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.3, ease: EASE }}
                className="studio-step"
              >
                <header className="studio-card studio-build-head">
                  <div>
                    <p className="studio-kicker">Final review</p>
                    <h2>Assets and build brief</h2>
                    <p className="studio-lede">Add your images, review the instructions, then start the build. Your original brief and answers are included.</p>
                  </div>
                  <span className="studio-stack-pill"><Cpu size={15} /> {stackLabel}</span>
                </header>

                <div className="studio-build-grid">
                  <section className="studio-card">
                    <div className="studio-section-heading">
                      <span className="studio-section-icon"><ImagePlus size={18} /></span>
                      <div>
                        <h3>Add project images</h3>
                        <p>Optional, up to 16 images</p>
                      </div>
                    </div>
                    <p className="studio-hint">Add a logo, screenshots, or photos that belong to your project. Leave this empty and Studio will choose relevant stock photos.</p>
                    <div className="studio-meter" aria-label={`${uploadedAssets.length} of 16 images uploaded`}>
                      <span><b>{uploadedAssets.length}</b> of 16 images</span>
                      <div><i style={{ width: `${Math.min(100, (uploadedAssets.length / 16) * 100)}%` }} /></div>
                    </div>

                    <div className="studio-upload-list">
                      {uploadFields.map((field) => (
                        <label key={`${field.role}-${field.label}`} className="studio-upload-field">
                          <span className="studio-upload-icon"><ImagePlus size={16} /></span>
                          <span className="studio-upload-copy">
                            <strong>{field.label}</strong>
                            <span>{field.hint}</span>
                          </span>
                          <input className="studio-file-input" type="file" accept="image/*" multiple={field.multiple} disabled={uploadingImages || uploadedAssets.length >= 16} onChange={(event) => { uploadPortfolioImages(field, event.target.files); event.target.value = ""; }} />
                        </label>
                      ))}
                    </div>

                    {uploadingImages && <p className="studio-upload-status"><LoaderCircle size={14} className="animate-spin" /> Uploading images…</p>}

                    {uploadedAssets.length > 0 && (
                      <div className="studio-uploaded">
                        <h4>Added images <span>{uploadedAssets.length}</span></h4>
                        <div className="studio-uploaded-list">
                          {uploadedAssets.map((asset, index) => (
                            <div key={`${asset.url}-${index}`} className="studio-uploaded-item">
                              <img src={asset.url} alt="" />
                              <div>
                                <strong>{asset.title || "Custom image"}</strong>
                                <span>{asset.role} for {asset.page_target || "index.html"}</span>
                              </div>
                              <button type="button" aria-label={`Remove ${asset.title || "image"}`} onClick={() => setUploadedAssets((curr) => curr.filter((_, i) => i !== index))}>
                                <Trash2 size={15} />
                              </button>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </section>

                  <section className="studio-card">
                    <div className="studio-brief-head">
                      <div className="studio-section-heading">
                        <span className="studio-section-icon"><WandSparkles size={18} /></span>
                        <div>
                          <h3>Ready to generate your website</h3>
                          <p>Your pages, colors, answers, and assets are locked in</p>
                        </div>
                      </div>
                      <span className="studio-pill is-ready"><CheckCircle2 size={13} /> Ready to build</span>
                    </div>
                    <label className="studio-hint" htmlFor="studio-framework">Website framework</label>
                    <select id="studio-framework" className="studio-framework-select" value={stack} onChange={(event) => {
                      const next = event.target.value;
                      const updated = { ...plan, stack: next };
                      setPlan(updated);
                      buildStore.setPlan(updated);
                      setBuildPrompt("");
                    }}>
                      {Object.entries(STACK_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                    </select>
                    <p className="studio-hint">{stack === "html-css-js" ? "Static HTML, CSS, and JavaScript. Server features require an external service." : "Full-stack React frontend with FastAPI and PostgreSQL."}</p>

                    <div className="studio-brief-empty">
                      <Sparkles size={26} />
                      <div>
                        <strong>{selectedPageCount} {selectedPageCount === 1 ? "page" : "pages"} · {stackLabel}</strong>
                        <span>
                          {uploadedAssets.length > 0
                            ? `${uploadedAssets.length} custom ${uploadedAssets.length === 1 ? "image" : "images"} attached`
                            : "Curated stock photography will be matched automatically"}
                        </span>
                      </div>
                    </div>

                    {error && (
                      <div role="alert" className="studio-alert is-error">
                        <p>{error}</p>
                        {(error.toLowerCase().includes("credit") || error.toLowerCase().includes("upgrade") || error.toLowerCase().includes("free website")) && (
                          <button type="button" onClick={() => navigate("/pricing")} className="studio-btn is-dark is-small">
                            <Sparkles size={14} /> Buy credits or upgrade
                          </button>
                        )}
                      </div>
                    )}

                    <div className="studio-build-action">
                      <button type="button" onClick={startGeneration} disabled={loadingBuildPrompt} className="studio-btn is-primary is-large">
                        {loadingBuildPrompt ? <LoaderCircle size={18} className="animate-spin" /> : <WandSparkles size={18} />}
                        <span>{loadingBuildPrompt ? "Preparing & starting build…" : "Build my website"}</span>
                        {!loadingBuildPrompt && <ArrowRight size={17} />}
                      </button>
                      <p>Your agents will build, review, and package the project automatically.</p>
                    </div>
                  </section>
                </div>

                <div className="studio-actions">
                  <button type="button" onClick={() => changeStep(hasQuestions ? 3 : 2)} className="studio-btn is-ghost">
                    <ArrowLeft size={15} /> {hasQuestions ? "Back to questions" : "Back to pages and design"}
                  </button>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        )}
      </main>
    </div>
  );
}
