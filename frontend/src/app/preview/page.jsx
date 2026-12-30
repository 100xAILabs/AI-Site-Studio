"use client";

/**
 * Live Preview Editor Page — Full-Bleed 3-Column Studio Layout
 * 
 * Incorporates User Feedback:
 *   1. No "Storybook Studio" branding in header. The header shows the active Template Name & Monogram.
 *   2. Directly beside the template title are the 2 mode buttons:
 *        [ 🛠️ 1. Manual Edit ] (This is the Storybook visual editor with live output view & component controls)
 *        [ 🤖 2. AI Edit ] (Natural language prompt assistant with live code refactoring & auto-fix)
 *   3. Left Filter Column lively inspects the template's actual code/pages (only displays sections that exist in this template).
 *   4. Right Column displays the actual component names and properties used in that specific template.
 */

import React, { useState, useEffect, useRef, useMemo, useCallback } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import {
  Image, UploadCloud, Palette, Paintbrush,
  Monitor, Laptop, Tablet, Smartphone, Sun, Moon, Grid, ZoomIn, ZoomOut,
  RefreshCw, Zap, Layers, FileText, Sparkles, Star, Mail,
  Shield, AlertCircle, Edit3, Trash2, Eraser, Plus, Check,
  Copy, RotateCcw, ArrowLeft, Sliders, Globe, Bot, Send,
  CheckCircle2, Play, Code, Search, X, Wand2, ArrowUpRight,
  ChevronRight, ChevronLeft, ChevronDown, MoreVertical, Menu, Eye, Phone, MapPin, Clock, ShoppingBag, ShoppingCart, Share2, Upload,
  Link2, ExternalLink, Lock, Coins, Maximize2, Minimize2, PanelRight
} from "lucide-react";
import { cn, formatPrice } from "@/lib/utils";
import { api } from "@/lib/api";
import CanvasInspector from "@/components/CanvasInspector";
import { computeDeviceMetrics } from "@/components/DeviceFrameShell";
import { useCartStore } from "@/store";
import { useAuthStore } from "@/store/authStore";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { getFallbackTemplate } from "@/data/popularTemplatesData";
import "./Page.css";
import "../storybook/Page.css";

import { API_BASE } from "@/lib/apiBase";

// 1-Click Business Presets for Instant Copy Transformation
const BUSINESS_PRESETS = [
  {
    id: "saas",
    name: "🚀 SaaS / Tech",
    data: {
      navbar: { brandName: "CloudPulse SaaS", logoText: "PULSE", link1: "Platform", link2: "Solutions", link3: "Pricing", ctaText: "Start Free Trial" },
      hero: { badgeText: "⚡ Next-Gen Cloud Platform", headline: "Automate Workflows & Scale Operations 10x Faster", subheadline: "The modern all-in-one developer workspace designed to streamline cloud infrastructure and deployment pipelines.", primaryCta: "Start Free Trial", secondaryCta: "Book Live Demo", stat1Value: "99.99%", stat1Label: "Cloud Uptime", stat2Value: "12,000+", stat2Label: "Teams Shipping" },
      services: { sectionTitle: "Engineered for High-Velocity Teams", sectionSubtitle: "Everything you need to ship resilient cloud apps with zero configuration.", s1Title: "Real-Time Telemetry", s1Desc: "Monitor latency, throughput, and error budgets across all distributed microservices.", s2Title: "Automated Deployments", s2Desc: "Git push to production with canary rollouts and automated rollback safeguards.", s3Title: "SOC2 Compliance", s3Desc: "Enterprise-grade encryption, audit trails, and strict role-based access control." },
      about: { badgeText: "About CloudPulse", title: "Building the Operating System for Distributed Teams", story: "Founded by former cloud architects, CloudPulse was built to eliminate deployment friction. We empower over 12,000 engineering teams worldwide.", mission: "To make cloud orchestration as simple as writing a single line of code.", teamCount: "48 Core Engineers" },
      pricing: { title: "Simple, Predictable Cloud Pricing", subtitle: "Pay only for what you build. Scale seamlessly as your traffic grows.", tier1Name: "Developer", tier1Price: "$29", tier1Period: "/ month", tier2Name: "Pro Team", tier2Price: "$99", tier2Period: "/ month", tier3Name: "Enterprise", tier3Price: "$299", tier3Period: "/ month" },
      testimonials: { sectionTitle: "Loved by Top Engineering Leaders", quote: "CloudPulse replaced three separate deployment tools for us and cut our CI/CD pipeline time from 45 minutes to 4 minutes.", author: "David Chen", role: "VP of Engineering", company: "Aura FinTech", rating: "5" },
      contact: { title: "Talk to Our Solutions Engineers", subtitle: "Schedule a customized technical demo or get help migrating your existing clusters.", email: "sales@cloudpulse.io", phone: "+1 (888) 555-0142", address: "100 Montgomery St, Suite 1400, San Francisco, CA", hours: "Mon - Fri: 8:00 AM - 6:00 PM PST" },
      announcement: { badge: "Product Update", title: "v4.2 Kubernetes Autoscaling is Live", message: "Deploy dynamic node pools with 40% lower memory footprint. Read release notes.", ctaText: "See What's New" },
      footer: { brandName: "CloudPulse Technologies Inc.", tagline: "The modern developer workspace for cloud orchestration and continuous delivery.", copyright: "© 2026 CloudPulse Inc. All rights reserved." }
    }
  },
  {
    id: "ecommerce",
    name: "🛍️ Online Store",
    data: {
      navbar: { brandName: "Luxe Atelier", logoText: "LUXE", link1: "New Arrivals", link2: "Collections", link3: "Best Sellers", ctaText: "Shop Collection" },
      hero: { badgeText: "✨ Spring Summer 2026 Collection", headline: "Timeless Luxury Crafted for Everyday Elegance", subheadline: "Discover handcrafted apparel and minimalist accessories sustainably made from the finest organic Italian textiles.", primaryCta: "Shop New Arrivals", secondaryCta: "Explore Lookbook", stat1Value: "100%", stat1Label: "Sustainable Silk & Linen", stat2Value: "48h", stat2Label: "Worldwide Express Shipping" },
      services: { sectionTitle: "The Luxe Craftsmanship Standard", sectionSubtitle: "Every single garment is individually numbered and hand-finished by master artisans.", s1Title: "Artisanal Tailoring", s1Desc: "Custom-draped patterns and hand-stitched French seams built to last decades.", s2Title: "Ethical Sourcing", s2Desc: "100% GOTS-certified organic cotton and traceable Italian virgin wool.", s3Title: "Complimentary Alterations", s3Desc: "Enjoy bespoke tailoring adjustments at any of our global flagship boutiques." },
      about: { badgeText: "Our Heritage", title: "Crafted in Florence, Cherished Worldwide", story: "Born in a family-run atelier in Florence, Luxe Atelier blends traditional Italian craftsmanship with contemporary minimalist silhouettes.", mission: "Creating sustainable, heirloom-quality garments that transcend fleeting trends.", teamCount: "35 Master Artisans" },
      pricing: { title: "Exclusive Membership & Styling", subtitle: "Unlock seasonal priority access and personal wardrobe consultations.", tier1Name: "Silver Club", tier1Price: "$45", tier1Period: "/ season", tier2Name: "Gold VIP", tier2Price: "$120", tier2Period: "/ season", tier3Name: "Atelier Bespoke", tier3Price: "$350", tier3Period: "/ season" },
      testimonials: { sectionTitle: "What Our Patrons Say", quote: "The fabric drape and attention to detail is extraordinary. Truly the finest garments in my wardrobe.", author: "Camille Moreau", role: "Fashion Director", company: "Vogue Paris", rating: "5" },
      contact: { title: "Concierge & Private Appointments", subtitle: "Book a private VIP fitting session or inquire about bespoke orders.", email: "concierge@luxepatelier.com", phone: "+33 1 42 68 55 00", address: "24 Rue du Faubourg Saint-Honoré, Paris, France", hours: "Mon - Sat: 10:00 AM - 7:00 PM CET" },
      announcement: { badge: "Limited Offer", title: "Complimentary Monogramming This Week", message: "Receive complimentary hand-embroidered initials on all bespoke cashmere pieces.", ctaText: "Claim Monogram" },
      footer: { brandName: "Luxe Atelier Paris", tagline: "Sustainable luxury apparel and handcrafted accessories from Florence to the world.", copyright: "© 2026 Luxe Atelier Paris. All rights reserved." }
    }
  },
  {
    id: "bakery",
    name: "☕ Café & Bakery",
    data: {
      navbar: { brandName: "Café de Paris", logoText: "PARIS", link1: "Fresh Pastries", link2: "Artisan Coffee", link3: "Catering", ctaText: "Order Online" },
      hero: { badgeText: "🥐 Fresh Out of the Oven Daily", headline: "Authentic French Pastries & Woodfire Roasted Coffee", subheadline: "Warm flaky croissants, delicate macarons, and organic single-origin roasts baked with love every morning at 5:00 AM.", primaryCta: "View Today's Menu", secondaryCta: "Order Pickup", stat1Value: "5:00 AM", stat1Label: "Fresh Daily Bake", stat2Value: "4.9 ★", stat2Label: "Over 2,400 Reviews" },
      services: { sectionTitle: "Our Daily Delights", sectionSubtitle: "Traditional French viennoiserie made with 100% Normandy butter.", s1Title: "Artisan Croissants", s1Desc: "72-hour slow-fermented dough layered with French AOP butter for unmatched flakiness.", s2Title: "Specialty Espresso", s2Desc: "Ethically sourced Ethiopian and Colombian beans roasted weekly on site.", s3Title: "Celebration Cakes", s3Desc: "Custom multi-tiered berry tarts and chocolate ganache creations for memorable events." },
      about: { badgeText: "Our Story", title: "A Taste of Saint-Germain in Your Neighborhood", story: "Chef Pierre brought his third-generation Parisian recipes to our community in 2018, using stone-ground flour and Normandy butter.", mission: "To bring warmth, connection, and the authentic aroma of Parisian mornings to every guest.", teamCount: "12 Dedicated Bakers" },
      pricing: { title: "Breakfast & Coffee Subscriptions", subtitle: "Freshly roasted beans and warm pastries delivered to your door each week.", tier1Name: "Morning Bean Box", tier1Price: "$22", tier1Period: "/ month", tier2Name: "Pastry & Roast Club", tier2Price: "$48", tier2Period: "/ month", tier3Name: "Executive Office Box", tier3Price: "$140", tier3Period: "/ month" },
      testimonials: { sectionTitle: "From Our Morning Regulars", quote: "The almond croissants here rival any bakery on the Left Bank in Paris. Absolutely divine with a café au lait.", author: "Sophie Dubois", role: "Food Critic", company: "Le Figaro", rating: "5" },
      contact: { title: "Visit Us or Plan an Event", subtitle: "We cater corporate breakfasts, wedding dessert bars, and weekend brunches.", email: "bonjour@cafedeparis.com", phone: "+1 (555) 019-3388", address: "142 Boulevard Saint-Germain, Paris / 820 Oak Ave", hours: "Daily: 6:00 AM - 5:00 PM" },
      announcement: { badge: "Chef's Special", title: "Warm Pistachio Croissants are Back!", message: "Limited daily batches available until 11:00 AM. Stop by early!", ctaText: "Reserve Pastry" },
      footer: { brandName: "Café de Paris & Pâtisserie", tagline: "Fresh artisanal baking, organic roasts, and French culinary tradition since 2018.", copyright: "© 2026 Café de Paris. All rights reserved." }
    }
  },
  {
    id: "medical",
    name: "🏥 Health & Clinic",
    data: {
      navbar: { brandName: "Aura Medical Care", logoText: "AURA", link1: "Specialties", link2: "Our Doctors", link3: "Patient Portal", ctaText: "Book Appointment" },
      hero: { badgeText: "🌿 Modern Compassionate Medicine", headline: "Comprehensive Healthcare Centered Around You", subheadline: "Award-winning physicians, state-of-the-art diagnostic imaging, and seamless telehealth consultations when you need it most.", primaryCta: "Schedule Visit", secondaryCta: "Meet Our Physicians", stat1Value: "98.7%", stat1Label: "Patient Satisfaction", stat2Value: "15 min", stat2Label: "Average Wait Time" },
      services: { sectionTitle: "Our Clinical Specialties", sectionSubtitle: "Preventative wellness, diagnostics, and dedicated primary care.", s1Title: "Family Medicine", s1Desc: "Routine wellness exams, immunizations, and chronic disease management for all ages.", s2Title: "Digital Diagnostics", s2Desc: "Low-dose digital X-rays, 3D ultrasounds, and rapid in-house lab results in under 2 hours.", s3Title: "Telehealth Consultations", s3Desc: "Secure video visits with your dedicated physician from the comfort of your home." },
      about: { badgeText: "Our Practice", title: "Redefining the Patient Healthcare Experience", story: "Founded in 2016 by board-certified physicians, Aura Medical bridges modern medical technology with empathetic, personalized bedside care.", mission: "To empower our community with accessible, compassionate, and evidence-based wellness care.", teamCount: "32 Board-Certified Doctors" },
      pricing: { title: "Transparent Wellness Plans", subtitle: "Affordable direct primary care memberships with zero surprise bills.", tier1Name: "Individual Care", tier1Price: "$69", tier1Period: "/ month", tier2Name: "Family Wellness", tier2Price: "$159", tier2Period: "/ month", tier3Name: "Executive Health", tier3Price: "$280", tier3Period: "/ month" },
      testimonials: { sectionTitle: "Words from Our Patients", quote: "Dr. Alvarez took the time to truly listen to my concerns. The clinic is pristine, modern, and appointments always run on time.", author: "Elena Rostova", role: "Patient for 4 Years", company: "Local Community Member", rating: "5" },
      contact: { title: "Schedule an In-Person or Telehealth Visit", subtitle: "Same-day urgent appointments available for registered patients.", email: "care@auramedical.org", phone: "+1 (800) 555-0199", address: "450 Medical Arts Plaza, Suite 300, Beverly Hills, CA", hours: "Mon - Fri: 8:00 AM - 7:00 PM" },
      announcement: { badge: "Flu Season Notice", title: "Walk-in Flu Vaccines Available Today", message: "No appointment needed. Free with most insurance cards at our downtown center.", ctaText: "Clinic Hours" },
      footer: { brandName: "Aura Medical & Dental Group", tagline: "Compassionate, patient-centered medical and preventative care for the entire family.", copyright: "© 2026 Aura Medical Group. All rights reserved." }
    }
  },
  {
    id: "agency",
    name: "💎 Creative Agency",
    data: {
      navbar: { brandName: "Apex Design Studio", logoText: "APEX", link1: "Selected Work", link2: "Capabilities", link3: "Case Studies", ctaText: "Start a Project" },
      hero: { badgeText: "🚀 Digital Product & Brand Studio", headline: "We Craft High-Impact Brands & Digital Flagships", subheadline: "Partnering with visionary founders and enterprise market leaders to design iconic identities, web applications, and immersive mobile apps.", primaryCta: "View Our Work", secondaryCta: "Book Capabilities Call", stat1Value: "42+", stat1Label: "Design Awards Won", stat2Value: "$350M", stat2Label: "Client Value Generated" },
      services: { sectionTitle: "Disciplines & Capabilities", sectionSubtitle: "End-to-end design engineering from initial concept to global launch.", s1Title: "Brand Architecture", s1Desc: "Comprehensive visual systems, custom typography, tone of voice, and brand guidelines.", s2Title: "Digital Product Design", s2Desc: "UX research, interactive prototypes, and production-ready Figma component systems.", s3Title: "Web Engineering", s3Desc: "High-performance Next.js and WebGL web experiences with 60fps micro-animations." },
      about: { badgeText: "Our Agency", title: "Where World-Class Craft Meets Commercial Impact", story: "Founded in 2020, Apex is an independent studio of senior strategists, art directors, and frontend engineers obsessed with pushing digital design forward.", mission: "To transform ambitious companies into iconic market leaders through design excellence.", teamCount: "22 Senior Designers" },
      pricing: { title: "Engagement Retainers", subtitle: "Dedicated senior team capacity reserved exclusively for your company.", tier1Name: "Sprint Advisory", tier1Price: "$4,500", tier1Period: "/ sprint", tier2Name: "Product Retainer", tier2Price: "$9,500", tier2Period: "/ month", tier3Name: "Full Studio Pod", tier3Price: "$18,000", tier3Period: "/ month" },
      testimonials: { sectionTitle: "Client Endorsements", quote: "Apex completely reimagined our digital product and brand identity. Our conversion rate surged 64% in the first quarter post-launch.", author: "Marcus Vance", role: "CEO & Co-Founder", company: "Hyperion Robotics", rating: "5" },
      contact: { title: "Let's Build Something Exceptional", subtitle: "Tell us about your upcoming project timeline, goals, and scope.", email: "inquiries@apexstudio.design", phone: "+1 (415) 555-0182", address: "550 Battery St, 4th Floor, San Francisco, CA", hours: "Mon - Fri: 9:00 AM - 6:00 PM PST" },
      announcement: { badge: "Award Recognition", title: "Apex named 2026 Agency of the Year", message: "Honored by Awwwards and FWA for our recent work with Hyperion Robotics.", ctaText: "Read Case Study" },
      footer: { brandName: "Apex Design Studio LLC", tagline: "Independent brand design and digital product development studio.", copyright: "© 2026 Apex Design Studio. All rights reserved." }
    }
  }
];

// Preset Prompts for AI Edit
const AI_PRESETS = [
  { label: "⚡ Dark Glassmorphism", prompt: "Convert theme to a sleek dark mode with glassmorphic cards and neon violet accents." },
  { label: "☕ Parisian Coffee & Bakery", prompt: "Rebrand content for 'Café de Paris', a luxury French bakery in Paris serving organic roast coffee and warm croissants." },
  { label: "🚀 High-Converting B2B SaaS", prompt: "Rewrite hero and about copy into high-converting tech SaaS copy for a cloud workflow automation startup." },
  { label: "🏥 Modern Dental & Health", prompt: "Rebrand for 'Aura Medical & Dental', a modern luxury wellness clinic in Beverly Hills with emerald green accents." },
  { label: "🌿 Emerald Green & Gold", prompt: "Change brand palette to emerald green (#059669) and gold (#d97706) with elegant serif typography." },
];

/**
 * ⚡ Dynamic Section Detector:
 * Checks the template's actual code/files/pages lively!
 * Only returns the sections that exist in this specific template.
 */
const SECTION_ICONS = {
  navbar: Monitor,
  hero: Zap,
  board: Layers,
  dossier: Shield,
  timeline: Clock,
  services: Layers,
  about: FileText,
  pricing: Sparkles,
  testimonials: Star,
  contact: Mail,
  footer: Shield
};

const ICON_MAP = {
  Monitor, Zap, Layers, Shield, Clock, FileText, Sparkles, Star, Mail, Globe, Code, Sliders, Phone, Share2,
  Briefcase: Layers, User: FileText, Award: Sparkles, BookOpen: FileText
};

/**
 * ⚡ Client-Side Universal DOM Extractor:
 * Parses template HTML directly using native browser DOMParser.
 * Dynamically extracts brand, navigation, sections, cards, and forms directly from code.
 */
function extractTemplateFromHtml(htmlString) {
  if (!htmlString || typeof htmlString !== "string") return null;
  try {
    const parser = new DOMParser();
    const doc = parser.parseFromString(htmlString, "text/html");

    const title = doc.querySelector("title")?.textContent?.trim() || "";
    let brandName = title.split(/[—–\-|]/)[0]?.trim() || "Website Studio";
    let logoText = brandName.replace(/[^a-zA-Z0-9]/g, "").slice(0, 8).toUpperCase() || "SITE";

    const ssBrandText = doc.querySelector(".ss-header .ss-brand-text, .ss-footer .ss-brand-text");
    const ssBrandMark = doc.querySelector(".ss-header .ss-brand-mark, .ss-footer .ss-brand-mark");
    const navBrand = ssBrandText || doc.querySelector("header .brand, header .logo, .navbar-brand, nav .brand, nav .logo, nav a");
    if (navBrand && navBrand.textContent.trim().length > 1) {
      brandName = navBrand.textContent.trim();
    }
    if (ssBrandMark && ssBrandMark.textContent.trim()) {
      logoText = ssBrandMark.textContent.trim();
    }

    let primaryColor = "#b5804f";
    const styles = doc.querySelectorAll("style");
    styles.forEach((st) => {
      const text = st.textContent || "";
      const redMatch = text.match(/--red:\s*(#[0-9a-fA-F]{3,8})/);
      const priMatch = text.match(/--(?:primary|accent|brand)(?:-color)?:\s*(#[0-9a-fA-F]{3,8})/);
      if (redMatch) primaryColor = redMatch[1];
      else if (priMatch) primaryColor = priMatch[1];
    });

    const sections = {};
    const sections_list = [];

    // 1. Navigation
    const navEl = doc.querySelector("header.ss-header, header, nav");
    if (navEl) {
      const ssLinks = Array.from(navEl.querySelectorAll(".ss-nav-link, [data-ss-nav-link]"))
        .map((a) => a.textContent.trim())
        .filter((t) => t.length > 0 && t.length < 40);
      const links = ssLinks.length > 0
        ? ssLinks
        : Array.from(navEl.querySelectorAll("a, button"))
            .map((a) => a.textContent.trim())
            .filter((t) => t.length > 0 && t.length < 30);
      const navCtaEl = navEl.querySelector("[data-ss-nav-cta], .ss-cta-btn, button, .btn, a[class*='btn'], a[class*='cta']");
      const navCta = navCtaEl?.textContent?.trim();
      const navCtaLink = navCtaEl?.getAttribute("href") || "";
      sections.navbar = {
        brandName,
        logoText,
        navLinks: links.length > 0 ? links : ["Home", "About", "Services", "Contact"],
        ctaText: navCta || "Get Started",
        ctaLink: navCtaLink,
        themeColor: primaryColor,
        stickyGlass: true
      };
      sections_list.push({
        id: "navbar",
        name: "Navigation Header",
        category: "Header & Nav",
        icon: "Monitor",
        desc: "Top navigation bar with logo and navigation links",
        targetSection: "navbar"
      });
    }

    // 2. Discover Sections
    const rawSections = Array.from(doc.querySelectorAll("section, main > div[id], body > div[id], .section"));
    rawSections.forEach((sec, idx) => {
      const secId = sec.id || sec.getAttribute("data-section") || `section_${idx}`;
      if (secId === "navbar" || secId.includes("nav")) return;

      const heading = sec.querySelector("h1, h2, h3, .title, .display")?.textContent?.trim() || "";
      const badge = sec.querySelector(".tag, .badge, .pill, [class*='badge'], [class*='tag']")?.textContent?.trim() || "";
      const paragraphs = Array.from(sec.querySelectorAll("p"))
        .map((p) => p.textContent.trim())
        .filter((t) => t.length > 20);
      const fullBio = paragraphs.join(" ");

      const cardEls = Array.from(sec.querySelectorAll(".card, .item, .box, article, .exhibit, .print, .feature, [class*='card']"));
      const cards = [];
      cardEls.slice(0, 8).forEach((c) => {
        const cTitle = c.querySelector("h3, h4, h5, .card-title, .title, strong")?.textContent?.trim();
        const cDesc = c.querySelector("p, .desc, .text")?.textContent?.trim();
        const cTag = c.querySelector(".tag, .badge, [class*='tag']")?.textContent?.trim();
        const cStack = c.querySelector(".stack, .tags, [class*='stack']")?.textContent?.trim();
        if (cTitle || cDesc) {
          cards.push({
            title: cTitle || "Feature Item",
            desc: cDesc || "",
            tag: cTag || "",
            stack: cStack || ""
          });
        }
      });

      const formEl = sec.querySelector("form");
      const hasForm = Boolean(formEl || sec.querySelector("input, textarea"));
      const submitBtn = sec.querySelector("button[type='submit'], .submit, form button")?.textContent?.trim();

      const secText = sec.textContent || "";
      const phoneMatch = secText.match(/(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}/);
      const emailMatch = secText.match(/[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/);

      const secData = {
        title: heading || secId.charAt(0).toUpperCase() + secId.slice(1),
        headline: heading,
        badgeText: badge,
        subheadline: fullBio || paragraphs[0] || "",
        description: fullBio || paragraphs[0] || "",
        story: fullBio,
        themeColor: primaryColor
      };

      if (cards.length > 0) {
        secData.cards = cards;
      }

      if (hasForm || secId.includes("contact")) {
        secData.hasForm = true;
        secData.buttonText = submitBtn || "Send Message";
        if (emailMatch) secData.email = emailMatch[0];
        if (phoneMatch) secData.phone = phoneMatch[0];
      }

      const metaEls = sec.querySelectorAll(".meta, .stat, [class*='meta']");
      metaEls.forEach((m) => {
        const txt = m.textContent;
        if (/role/i.test(txt)) secData.role = txt.replace(/role/i, "").trim();
        if (/years/i.test(txt)) secData.yearsActive = txt.replace(/years(?:\s*active)?/i, "").trim();
        if (/status/i.test(txt)) secData.status = txt.replace(/status/i, "").trim();
      });

      sections[secId] = secData;

      let icon = "Layers";
      let category = "Content";
      if (secId === "hero" || secId === "home" || idx === 0) {
        icon = "Zap"; category = "Hero & Banner";
      } else if (hasForm || secId.includes("contact")) {
        icon = "Mail"; category = "Inquiry & Leads";
      } else if (secId.includes("skill") || secId.includes("dossier")) {
        icon = "Shield"; category = "Skills & Capabilities";
      } else if (secId.includes("timeline") || secId.includes("log") || secId.includes("history") || secId.includes("resume")) {
        icon = "Clock"; category = "Historical Record";
      } else if (secId.includes("service") || secId.includes("offering")) {
        icon = "Layers"; category = "Services & Features";
      } else if (secId.includes("work") || secId.includes("board") || secId.includes("project")) {
        icon = "Layers"; category = "Portfolio & Case Files";
      }

      sections_list.push({
        id: secId,
        name: heading || secId.charAt(0).toUpperCase() + secId.slice(1),
        category,
        icon,
        desc: fullBio?.slice(0, 80) || `Template component for ${heading || secId}`,
        targetSection: secId
      });
    });

    // 3. Footer
    const footerEl = doc.querySelector("footer");
    const footerText = footerEl?.textContent?.trim() || "";
    const copyMatch = footerText.match(/©[^.\n]+/);
    sections.footer = {
      brandName,
      tagline: footerText.slice(0, 100) || `${brandName} all rights reserved.`,
      copyright: copyMatch ? copyMatch[0] : `© ${new Date().getFullYear()} ${brandName}. All rights reserved.`,
      themeColor: primaryColor
    };
    sections_list.push({
      id: "footer",
      name: "Website Footer",
      category: "Footer & Record",
      icon: "Shield",
      desc: "Site footer with brand info and copyright record",
      targetSection: "footer"
    });

    return {
      status: "success",
      brand: {
        business_name: brandName,
        logo_text: logoText,
        primary_color: primaryColor
      },
      sections,
      sections_list
    };
  } catch (err) {
    console.warn("Client DOM extractor error:", err);
    return null;
  }
}

/**
 * ⚡ Dynamic Section Detector:
 * Checks the template's actual code/files/pages lively!
 * Dynamically maps any template sections without hardcoded template names.
 */
function detectTemplateSections(templateData, pages) {
  if (pages && typeof pages === "object" && Object.keys(pages).length > 0) {
    return Object.entries(pages).map(([id, data]) => {
      let icon = Globe;
      if (id === "navbar" || id.includes("nav")) icon = Monitor;
      else if (id === "hero" || id === "home") icon = Zap;
      else if (id === "contact" || id.includes("lead") || id.includes("mail")) icon = Mail;
      else if (id === "footer") icon = Shield;
      else if (id.includes("skill") || id.includes("dossier") || id.includes("tech")) icon = Shield;
      else if (id.includes("work") || id.includes("project") || id.includes("board") || id.includes("evidence") || id.includes("service") || id.includes("offering") || id.includes("feature")) icon = Layers;
      else if (id.includes("time") || id.includes("log") || id.includes("history") || id.includes("resume")) icon = Clock;
      else if (id.includes("about") || id.includes("story")) icon = FileText;
      else if (id.includes("price") || id.includes("plan")) icon = Sparkles;
      else if (id.includes("review") || id.includes("testim")) icon = Star;

      const cleanName = data.name || data.title || data.headline || (id.charAt(0).toUpperCase() + id.slice(1));
      let category = "Content";
      if (id === "navbar" || id.includes("nav")) category = "Header & Nav";
      else if (id === "hero" || id === "home") category = "Hero & Banner";
      else if (id === "footer" || id.includes("foot")) category = "Footer & Record";
      else if (id === "contact" || id.includes("lead")) category = "Inquiry & Leads";
      else if (id.includes("work") || id.includes("project") || id.includes("board") || id.includes("evidence")) category = "Portfolio & Projects";
      else if (id.includes("skill") || id.includes("dossier")) category = "Skills & Capabilities";
      else if (id.includes("service") || id.includes("offering") || id.includes("feature")) category = "Services & Features";

      return {
        id,
        name: cleanName,
        category,
        icon,
        desc: data.description || data.subheadline || data.subtitle || `Template component for ${cleanName}`,
        targetSection: id
      };
    });
  }

  const includedPages = (templateData?.included_pages || []).map((p) =>
    typeof p === "string" ? p.toLowerCase().trim() : (p.name || p.filename || "").toLowerCase().trim()
  );

  const detected = [
    {
      id: "navbar",
      name: "Navigation Header",
      category: "Header & Nav",
      icon: Monitor,
      desc: "Top navigation bar with logo and navigation links",
      targetSection: "navbar"
    },
    {
      id: "hero",
      name: "Hero Section",
      category: "Hero & Banner",
      icon: Zap,
      desc: "Primary headline, badges, and introductory narrative",
      targetSection: "hero"
    }
  ];

  includedPages.forEach((p) => {
    const clean = p.replace(/\.(html|jsx|js|tsx|ts)$/, "").trim().toLowerCase();
    const standard = ["home", "index", "navbar", "footer"];
    const isGarbage = clean.includes("gemini") || clean.includes("temp") || clean.includes("preview") || clean.includes("code") || /\d{4,}/.test(clean) || clean.length < 3;
    if (clean && !standard.includes(clean) && !isGarbage && !detected.some((d) => d.id === clean)) {
      const displayName = clean.charAt(0).toUpperCase() + clean.slice(1);
      let icon = Layers;
      let category = "Content";
      if (clean.includes("contact")) { icon = Mail; category = "Inquiry & Leads"; }
      else if (clean.includes("skill")) { icon = Shield; category = "Skills & Capabilities"; }
      else if (clean.includes("time") || clean.includes("log") || clean.includes("resume")) { icon = Clock; category = "Historical Record"; }
      else if (clean.includes("about")) { icon = FileText; category = "Content"; }
      else if (clean.includes("price")) { icon = Sparkles; category = "Conversion"; }
      else if (clean.includes("review")) { icon = Star; category = "Social Proof"; }

      detected.push({
        id: clean,
        name: displayName,
        category,
        icon,
        desc: `Component for ${displayName}`,
        targetSection: clean
      });
    }
  });

  if (!detected.some((d) => d.id === "contact")) {
    detected.push({
      id: "contact",
      name: "Contact & Inquiries",
      category: "Inquiry & Leads",
      icon: Mail,
      desc: "Inquiry form and contact channels",
      targetSection: "contact"
    });
  }

  detected.push({
    id: "footer",
    name: "Website Footer",
    category: "Footer & Record",
    icon: Shield,
    desc: "Site footer with brand info and legal record",
    targetSection: "footer"
  });

  return detected;
}

export const dispatchLiveIframeColor = (color, extraTokens = null) => {
  const tokens = { ...(extraTokens && typeof extraTokens === "object" ? extraTokens : {}) };
  if (/^#[0-9a-f]{3}([0-9a-f]{3})?$/i.test(color || "")) {
    const value = color.length === 4 ? "#" + [...color.slice(1)].map((c) => c + c).join("") : color;
    tokens["--btn-primary-bg"] = value;
    tokens["--accent"] = value;
  }
  if (!Object.keys(tokens).length) return;
  document.querySelectorAll("iframe").forEach((frame) => frame.contentWindow?.postMessage({
    type: "STUDIO_THEME_TOKENS", tokens,
  }, "*"));
};

export const dispatchLiveSectionScroll = (sectionId) => {
  try {
    if (!sectionId) return;
    const iframes = document.querySelectorAll("iframe");
    iframes.forEach((frame) => {
      try {
        frame.contentWindow?.postMessage({ type: "SCROLL_TO_SECTION", sectionId }, "*");
      } catch (_) {}
    });
  } catch (_) {}
};

export const dispatchLiveContentUpdate = (sectionId, key, value, prevValue = null, extra = null) => {
  try {
    if (typeof value === "undefined") return;
    const payload = {
      type: "UPDATE_CONTENT",
      sectionId,
      key,
      value,
      prevValue,
      ...(extra && typeof extra === "object" ? extra : {})
    };
    const iframes = document.querySelectorAll("iframe");
    iframes.forEach((frame) => {
      try {
        frame.contentWindow?.postMessage(payload, "*");
      } catch (_) {}
    });
  } catch (err) {
    console.warn("Could not dispatch live content update:", err);
  }
};

export const dispatchLiveSectionToggle = (type, sectionId, meta = null) => {
  try {
    if (!type || !sectionId) return;
    const payload = {
      type,
      sectionId,
      ...(meta && typeof meta === "object" ? meta : {})
    };
    const iframes = document.querySelectorAll("iframe");
    iframes.forEach((frame) => {
      try {
        frame.contentWindow?.postMessage(payload, "*");
      } catch (_) {}
    });
  } catch (err) {
    console.warn("Could not dispatch live section toggle:", err);
  }
};

function resolvePreviewAccessUrl(value) {
  if (typeof value !== "string" || !value.trim()) return "";
  try {
    // The backend can return a root-relative capability URL. Resolve it against
    // the API host so the preview iframe does not accidentally request it from
    // the frontend dev server (which produces an empty SPA shell).
    const apiOrigin = new URL(API_BASE, window.location.origin).origin;
    return new URL(value, `${apiOrigin}/`).toString();
  } catch (_) {
    return value;
  }
}

export default function PreviewPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const searchParams = new URLSearchParams(location.search);
  const activeTemplateId = searchParams.get("template") || searchParams.get("templateId") || searchParams.get("slug") || "default";
  const studioBuildId = searchParams.get("build") || "";
  const [customDraftId, setCustomDraftId] = useState(null);
  const effectiveTemplateId = customDraftId || activeTemplateId;

  // Template Data State
  const [templateData, setTemplateData] = useState(null);
  const [loadingTemplate, setLoadingTemplate] = useState(false);

  // Authentication & AI Token State
  const isLoaded = useAuthStore((s) => s.isLoaded);
  const isSignedIn = useAuthStore((s) => s.isSignedIn);
  const authToken = useAuthStore((s) => s.token);
  const user = useAuthStore((s) => s.user);
  const [previewAccessUrl, setPreviewAccessUrl] = useState("");
  const [previewAccessError, setPreviewAccessError] = useState("");
  const [previewAccessRetry, setPreviewAccessRetry] = useState(0);
  const previewAccessTemplateRef = useRef(null);
  const [userTokens, setUserTokens] = useState(user?.ai_credits ?? 0);
  const [showTokensDepletedModal, setShowTokensDepletedModal] = useState(false);

  useEffect(() => {
    let active = true;
    if (previewAccessTemplateRef.current !== effectiveTemplateId || !authToken) {
      setPreviewAccessUrl("");
    }
    previewAccessTemplateRef.current = effectiveTemplateId;
    setPreviewAccessError("");
    if (!effectiveTemplateId || effectiveTemplateId === "default" || !isLoaded) {
      return () => { active = false; };
    }
    if (!authToken && templateData && templateData.status !== "published") {
      setPreviewAccessError("Your sign-in session is missing. Sign in again to load this live preview.");
      return () => { active = false; };
    }
    api.previewAccess(effectiveTemplateId, authToken || undefined)
      .then((result) => {
        if (!active) return;
        const url = resolvePreviewAccessUrl(result?.url);
        if (!url) {
          setPreviewAccessError("The preview service did not return a preview address.");
          return;
        }
        setPreviewAccessUrl((previous) => {
          // Keep a valid capability URL so token refresh does not reload the iframe.
          const expiry = Number(previous.match(/~(\d+)\./)?.[1] || 0);
          return expiry > Date.now() / 1000 + 60 ? previous : url;
        });
      })
      .catch((error) => {
        if (active) {
          setPreviewAccessUrl("");
          setPreviewAccessError(error?.message || "Could not authorize the live preview. Please retry.");
        }
      });
    return () => { active = false; };
  }, [effectiveTemplateId, authToken, isLoaded, previewAccessRetry]);

  useEffect(() => {
    const expiry = Number(previewAccessUrl.match(/~(\d+)\./)?.[1] || 0);
    if (!expiry) return undefined;
    const timer = setTimeout(() => setPreviewAccessRetry((n) => n + 1),
      Math.max(1000, expiry * 1000 - Date.now() - 60000));
    return () => clearTimeout(timer);
  }, [previewAccessUrl]);

  useEffect(() => {
    if (typeof user?.ai_credits === "number") {
      setUserTokens(user.ai_credits);
    }
  }, [user?.ai_credits]);

  const handleBackToMarketplace = () => {
    if (hasUnfinalizedChanges) {
      setShowExitConfirmModal(true);
      return;
    }
    navigate("/marketplace");
  };

  // Cart integration
  const addToCart = useCartStore((s) => s.addItem);
  const isInCart = useCartStore((s) => s.isInCart);

  // Cart state
  const [addedToCart, setAddedToCart] = useState(false);
  const [showSaveSuccess, setShowSaveSuccess] = useState(false);
  const templateId = customDraftId || activeTemplateId;

  const handleAddToCart = () => {
    const targetId = customDraftId || activeTemplateId;
    const catItem = getFallbackTemplate(targetId) || getFallbackTemplate(activeTemplateId);
    const resolvedPrice = Number(templateData?.price) > 0 ? Number(templateData.price) : (catItem?.price || 49);
    const item = {
      templateId: targetId,
      id: targetId,
      template_id: targetId,
      original_template_id: activeTemplateId,
      title: templateData?.title || catItem?.displayName || catItem?.title || brand?.business_name || `Template #${targetId}`,
      price: resolvedPrice,
      price_currency: templateData?.price_currency || catItem?.price_currency || "USD",
      thumbnail: templateData?.thumbnail_url || templateData?.thumbnail || catItem?.thumbnail_url || "/landing/template_saas.png",
      thumbnail_url: templateData?.thumbnail_url || catItem?.thumbnail_url || "/landing/template_saas.png",
      framework: templateData?.framework || catItem?.framework || "React 19 + Tailwind",
      seller_id: templateData?.seller_id,
      licenseType: "regular",
      is_free: false,
    };
    addToCart(item);
    setAddedToCart(true);
    setNotice(`✓ "${item.title}" added to cart! Proceed to checkout.`);
    setTimeout(() => {
      setNotice("");
      setAddedToCart(false);
    }, 4000);
  };

  const handleBuyNow = () => {
    handleAddToCart();
    navigate("/checkout");
  };

  // Query user orders to determine if user has purchased this template
  const { data: userOrders = [] } = useQuery({
    queryKey: ["user-orders-preview"],
    queryFn: async () => {
      const tok = authToken || useAuthStore.getState()?.token;
      if (!tok) return [];
      try {
        const res = await api.get("/orders", tok);
        return res?.orders || res?.data || (Array.isArray(res) ? res : []);
      } catch (_) {
        return [];
      }
    },
    enabled: Boolean(isSignedIn),
    staleTime: 1000 * 60 * 3,
  });

  const hasPurchased = useMemo(() => {
    if (templateData?.is_purchased) return true;
    if (!templateData?.id || !userOrders.length) return false;
    const targetIds = [String(templateData.id)];
    if (templateData.forked_from_template_id) {
      targetIds.push(String(templateData.forked_from_template_id));
    }
    return userOrders.some(
      (ord) =>
        ord.status === "completed" &&
        Number(ord.total ?? ord.amount ?? 0) > 0 &&
        ord.items?.some((item) => targetIds.includes(String(item.template_id)))
    );
  }, [templateData, userOrders]);

  const userSubTier = (user?.subscription_tier || "free").toLowerCase();
  const isSubActive = !user?.subscription_expires_at || new Date(user.subscription_expires_at) > new Date();
  const isUserExtreme = isSubActive && ["extreme", "agency", "enterprise"].includes(userSubTier);
  const isUserPro = Boolean(user?.is_pro_subscriber || (isSubActive && ["pro", "creator_pro"].includes(userSubTier)));
  const isUserAdmin = user?.role === "admin" || user?.role === "super_admin";
  const isPaidOrder = Boolean(hasPurchased && !templateData?.is_free && Number(templateData?.price || 0) > 0);

  const hasEditorAccess = Boolean(
    isUserAdmin ||
    isUserExtreme ||
    isUserPro ||
    isPaidOrder
  );

  // 2 Top Mode Buttons State: "manual" | "ai" | "assets"
  const [editorMode, setEditorMode] = useState("manual");
  const [isFullscreenEditor, setIsFullscreenEditor] = useState(false);
  const [fullscreenInspectorOpen, setFullscreenInspectorOpen] = useState(false);
  const [projectAssets, setProjectAssets] = useState([]);
  const [loadingAssets, setLoadingAssets] = useState(false);
  const [assetFilter, setAssetFilter] = useState("all"); // "all" | "missing"
  const [selectedPhotoNode, setSelectedPhotoNode] = useState(null);
  const [brokenPreviewPaths, setBrokenPreviewPaths] = useState(() => new Set());
  const [loadedPreviewKeys, setLoadedPreviewKeys] = useState(() => new Set());
  const [replacingAssetPath, setReplacingAssetPath] = useState(null);
  const [restoringAssetPath, setRestoringAssetPath] = useState(null);
  const [replacedAssetPaths, setReplacedAssetPaths] = useState(new Set());
  const [assetTimestamp, setAssetTimestamp] = useState(Date.now());
  const assetFileInputRef = useRef(null);
  const [selectedAssetForUpload, setSelectedAssetForUpload] = useState(null);

  const cleanAssetTargetPath = (rawSrc) =>
    String(rawSrc || "")
      .split("?")[0]
      .split("#")[0]
      .replace(/^https?:\/\/[^/]+/i, "")
      .replace(/^\/api\/v1\/preview\/live\/[^/]+\//i, "")
      .replace(/^\.?\//, "")
      .trim()
      .toLowerCase();

  const doesAssetMatchPhotoTarget = useCallback((asset, targetNode) => {
    if (!asset || !targetNode) return false;
    const rawTarget = String(targetNode.src || "").trim();
    const normTarget = cleanAssetTargetPath(rawTarget);
    const targetBase = normTarget.split("/").pop() || "";
    const candidates = [asset.rel_path, asset.code_ref, asset.filename]
      .filter(Boolean)
      .map((c) => cleanAssetTargetPath(c));
    if (normTarget && candidates.some((c) => c === normTarget || c.endsWith("/" + normTarget) || normTarget.endsWith("/" + c))) {
      return true;
    }
    if (targetBase && candidates.some((c) => c.split("/").pop() === targetBase)) {
      return true;
    }
    if (targetNode.alt && asset.alt && String(asset.alt).trim().toLowerCase() === String(targetNode.alt).trim().toLowerCase()) {
      return true;
    }
    return false;
  }, []);

  const missingAssetCount = useMemo(
    () => projectAssets.filter((a) => a.is_missing || a.is_placeholder || brokenPreviewPaths.has(a.rel_path)).length,
    [projectAssets, brokenPreviewPaths]
  );

  const displayedProjectAssets = useMemo(() => {
    const filtered = assetFilter === "missing"
      ? projectAssets.filter((a) => a.is_missing || a.is_placeholder || brokenPreviewPaths.has(a.rel_path))
      : projectAssets;
    if (!selectedPhotoNode) return filtered;
    return [...filtered].sort((a, b) => {
      const aMatch = doesAssetMatchPhotoTarget(a, selectedPhotoNode) ? 1 : 0;
      const bMatch = doesAssetMatchPhotoTarget(b, selectedPhotoNode) ? 1 : 0;
      return bMatch - aMatch;
    });
  }, [projectAssets, assetFilter, brokenPreviewPaths, selectedPhotoNode, doesAssetMatchPhotoTarget]);

  const fetchProjectAssets = async (explicitTemplateId = null) => {
    const targetId = explicitTemplateId || effectiveTemplateId || templateId;
    if (!targetId || targetId === "default") return;
    setLoadingAssets(true);
    try {
      const assetsEndpoint = (!explicitTemplateId && previewAccessUrl)
        ? `${previewAccessUrl.replace(/\/+$/, "")}/assets`
        : `${API_BASE}/preview/live/${targetId}/assets`;
      const headers = authToken ? { Authorization: `Bearer ${authToken}` } : {};
      const res = await fetch(assetsEndpoint, { headers, credentials: "include" });
      if (res.ok) {
        const data = await res.json();
        setProjectAssets(data.assets || []);
        setBrokenPreviewPaths(new Set());
        setLoadedPreviewKeys(new Set());
      }
    } catch (err) {
      console.warn("Could not fetch project assets:", err);
    } finally {
      setLoadingAssets(false);
    }
  };

  useEffect(() => {
    if ((effectiveTemplateId && effectiveTemplateId !== "default") || previewAccessUrl) {
      fetchProjectAssets();
    }
  }, [effectiveTemplateId, previewAccessUrl, authToken]);

  const handleTriggerReplaceAsset = (asset) => {
    setSelectedAssetForUpload(asset);
    if (assetFileInputRef.current) {
      assetFileInputRef.current.value = "";
      assetFileInputRef.current.click();
    }
  };

  const [lastEditedFieldKey, setLastEditedFieldKey] = useState(null);

  const handleAssetFileSelected = async (e) => {
    const file = e.target.files?.[0];
    if (!file || !selectedAssetForUpload || !templateId) return;

    // Subscription Tier Enforcement:
    // 1. Free: Requires credits or plan upgrade
    // 2. Pro: Maximum 2 image replacements per template
    // 3. Extreme: Unlimited image changes multiple times
    const userTier = (user?.subscription_tier || "free").toLowerCase();
    const isExtreme = ["extreme", "agency", "enterprise"].includes(userTier);
    const isPro = userTier === "pro";
    const isAdmin = user?.role === "admin" || user?.role === "super_admin";

    if (!isExtreme && !isPro && !isAdmin) {
      if ((user?.ai_credits || 0) < 5) {
        alert("On the Free Tier, image replacements require purchasing credits or upgrading your plan. Upgrade to the Pro Plan (up to 2 image replacements per template) or Extreme Plan (unlimited image changes) to modify templates.");
        return;
      }
    }

    if (isPro && !isExtreme && !isAdmin) {
      const alreadyReplacedThis = replacedAssetPaths.has(selectedAssetForUpload.rel_path);
      if (!alreadyReplacedThis && replacedAssetPaths.size >= 2) {
        alert("Your Pro Plan includes up to 2 image replacements per template. You have already customized 2 photos for this template! Upgrade to the Extreme Plan for unlimited image and asset replacements multiple times.");
        return;
      }
    }

    setReplacingAssetPath(selectedAssetForUpload.rel_path);
    try {
      const draftId = await ensureUserDraftCopy();
      if (!draftId || !authToken) throw new Error("Sign in to edit this asset. Your changes are saved to a private draft.");
      const formData = new FormData();
      formData.append("target_rel_path", selectedAssetForUpload.rel_path);
      if (selectedAssetForUpload.code_ref) {
        formData.append("code_ref", selectedAssetForUpload.code_ref);
      }
      if (selectedAssetForUpload.element_id) {
        formData.append("element_id", selectedAssetForUpload.element_id);
      }
      if (selectedAssetForUpload.found_in) {
        formData.append("found_in", selectedAssetForUpload.found_in);
      }
      if (selectedAssetForUpload.is_placeholder) {
        formData.append("is_placeholder", "true");
        if (typeof selectedAssetForUpload.placeholder_index === "number") {
          formData.append("placeholder_index", String(selectedAssetForUpload.placeholder_index));
        }
      }
      formData.append("file", file);
      const res = await fetch(`${API_BASE}/preview/live/${draftId}/assets/replace`, {
        method: "POST",
        headers: { Authorization: `Bearer ${authToken}` },
        body: formData,
      });
      const data = await res.json();
      if (res.ok && data.success) {
        if (typeof data.ai_credits === "number") {
          setUserTokens(data.ai_credits);
        }
        const newTs = Date.now();
        setAssetTimestamp(newTs);
        setIframeKey((k) => k + 1);
        setHasUnfinalizedChanges(true);
        setReplacedAssetPaths((prev) => new Set([...prev, selectedAssetForUpload.rel_path]));
        setBrokenPreviewPaths((prev) => {
          const next = new Set(prev);
          next.delete(selectedAssetForUpload.rel_path);
          return next;
        });
        setLoadedPreviewKeys((prev) => {
          const next = new Set(prev);
          for (const k of next) {
            if (k.startsWith(`${selectedAssetForUpload.rel_path}|`)) next.delete(k);
          }
          return next;
        });
        setProjectAssets((prev) =>
          prev.map((a) => (a.rel_path === selectedAssetForUpload.rel_path ? { ...a, is_missing: false, is_placeholder: false, status: "ok", has_backup: true, preview_url: data.preview_url || a.preview_url, timestamp: newTs } : a))
        );
        const wasSlotUpload = Boolean(selectedAssetForUpload.is_missing || selectedAssetForUpload.is_placeholder);
        setNotice(wasSlotUpload
          ? `✓ Uploaded image for "${selectedAssetForUpload.filename}" and linked it in your page!`
          : `✓ Replaced photo "${selectedAssetForUpload.filename}" in your draft.`);
        setTimeout(() => setNotice(""), 4000);
        await fetchProjectAssets(draftId);
      } else {
        if (res.status === 402 || data?.detail?.includes("token") || data?.detail?.includes("credit")) {
          setShowTokensDepletedModal(true);
        } else {
          alert(data.detail || "Failed to replace asset.");
        }
      }
    } catch (err) {
      alert("Error uploading asset replacement: " + err.message);
    } finally {
      setReplacingAssetPath(null);
      setSelectedAssetForUpload(null);
    }
  };

  const handleRestoreAsset = async (asset) => {
    if (!asset || !templateId) return;
    setRestoringAssetPath(asset.rel_path);
    try {
      const draftId = customDraftId || effectiveTemplateId || activeTemplateId;
      const res = await fetch(`${API_BASE}/preview/live/${draftId}/assets/restore`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
        },
        body: JSON.stringify({ target_rel_path: asset.rel_path }),
      });
      const data = await res.json();
      if (res.ok && data.success) {
        const newTs = Date.now();
        setAssetTimestamp(newTs);
        setIframeKey((k) => k + 1);
        setReplacedAssetPaths((prev) => {
          const next = new Set(prev);
          next.delete(asset.rel_path);
          return next;
        });
        setBrokenPreviewPaths((prev) => {
          const next = new Set(prev);
          next.delete(asset.rel_path);
          return next;
        });
        setLoadedPreviewKeys((prev) => {
          const next = new Set(prev);
          for (const k of next) {
            if (k.startsWith(`${asset.rel_path}|`)) next.delete(k);
          }
          return next;
        });
        setProjectAssets((prev) =>
          prev.map((a) =>
            a.rel_path === asset.rel_path
              ? {
                  ...a,
                  has_backup: false,
                  timestamp: newTs,
                  ...(data.preview_url ? { preview_url: data.preview_url } : {}),
                  ...(data.restored_code_ref ? { preview_url: data.restored_code_ref, code_ref: data.restored_code_ref } : {}),
                }
              : a
          )
        );
        setNotice(`✓ Returned original photo for "${asset.filename}"!`);
        setTimeout(() => setNotice(""), 4000);
        await fetchProjectAssets(draftId);
      } else {
        alert(data.detail || "Failed to return asset.");
      }
    } catch (err) {
      alert("Error returning asset: " + err.message);
    } finally {
      setRestoringAssetPath(null);
    }
  };
  const [mobilePanel, setMobilePanel] = useState("preview");
  const [leftSidebarCollapsed, setLeftSidebarCollapsed] = useState(false);
  const [rightSidebarCollapsed, setRightSidebarCollapsed] = useState(false);
  const [showMobileActionMenu, setShowMobileActionMenu] = useState(false);

  const handleTogglePhotosMode = () => {
    if (isFullscreenEditor && fullscreenInspectorOpen && editorMode === "assets") {
      setFullscreenInspectorOpen(false);
      return;
    }
    const nextMode = !isFullscreenEditor && editorMode === "assets" ? "manual" : "assets";
    setEditorMode(nextMode);
    if (nextMode === "assets" && !loadingAssets) {
      fetchProjectAssets();
    }
    if (mobilePanel === "sections") setMobilePanel("edit");
    if (isFullscreenEditor) setFullscreenInspectorOpen(true);
  };

  const handleToggleAiMode = () => {
    const userTier = (user?.subscription_tier || "free").toLowerCase();
    const isExtreme = ["extreme", "agency", "enterprise"].includes(userTier);
    const isAdmin = user?.role === "admin" || user?.role === "super_admin";
    if (!isExtreme && !isAdmin) {
      if (window.confirm("The Smart Synthesis Editor is an exclusive feature of the Extreme Plan. It allows conversational code refactoring, full-stack generation, and automated multi-site healing. Would you like to view the Extreme Plan now?")) {
        navigate("/pricing");
      }
      return;
    }
    if (isFullscreenEditor && fullscreenInspectorOpen && editorMode === "ai") {
      setFullscreenInspectorOpen(false);
      return;
    }
    const nextMode = !isFullscreenEditor && editorMode === "ai" ? "manual" : "ai";
    setEditorMode(nextMode);
    if (mobilePanel === "sections") setMobilePanel("edit");
    if (isFullscreenEditor) setFullscreenInspectorOpen(true);
  };

  const handleToggleInspectorDrawer = () => {
    if (!isFullscreenEditor) return;
    if (fullscreenInspectorOpen && editorMode === "manual") {
      setFullscreenInspectorOpen(false);
      return;
    }
    setEditorMode("manual");
    setFullscreenInspectorOpen(true);
  };

  useEffect(() => {
    if (!isFullscreenEditor) return;
    const onKeyDown = (e) => {
      if (e.key !== "Escape") return;
      const target = e.target;
      const tag = target?.tagName?.toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable) {
        return;
      }
      if (fullscreenInspectorOpen) {
        setFullscreenInspectorOpen(false);
      } else {
        setIsFullscreenEditor(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isFullscreenEditor, fullscreenInspectorOpen]);

  // Center Stage Viewport & Theme State
  const [viewMode, setViewMode] = useState(() => {
    if (typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      const mode = sp.get("mode");
      if (mode === "live") return "live";
      if (mode === "designed") return "designed";
      const tmpl = sp.get("template") || sp.get("templateId") || sp.get("slug");
      if (tmpl && tmpl !== "default") return "live";
    }
    return "designed";
  });
  const [canvasViewport, setCanvasViewport] = useState("desktop"); // "desktop" | "laptop" | "tablet" | "mobile"
  const [canvasBg, setCanvasBg] = useState("light"); // "light" | "dark" | "grid"
  const [canvasZoom, setCanvasZoom] = useState(1); // 0.5 .. 1.5
  const stageAreaRef = useRef(null);
  const [stageSize, setStageSize] = useState({ width: 0, height: 0, top: 92 });

  useEffect(() => {
    const el = stageAreaRef.current;
    if (!el) return;
    const measure = () => {
      const w = Math.floor(el.clientWidth || 0);
      const h = Math.floor(el.clientHeight || 0);
      const rectTop = typeof el.getBoundingClientRect === "function" ? Math.round(el.getBoundingClientRect().top || 0) : 0;
      const top = Math.max(84, rectTop + 8);
      setStageSize((prev) => (prev.width === w && prev.height === h && prev.top === top ? prev : { width: w, height: h, top }));
    };
    measure();
    const rafId = typeof requestAnimationFrame !== "undefined" ? requestAnimationFrame(measure) : null;
    const settleTimer = setTimeout(measure, 280);
    let ro = null;
    if (typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(measure);
      ro.observe(el);
    }
    window.addEventListener("resize", measure);
    return () => {
      if (rafId !== null && typeof cancelAnimationFrame !== "undefined") cancelAnimationFrame(rafId);
      clearTimeout(settleTimer);
      if (ro) ro.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [leftSidebarCollapsed, rightSidebarCollapsed, mobilePanel, isFullscreenEditor, fullscreenInspectorOpen]);

  const viewportMetrics = useMemo(
    () => computeDeviceMetrics(canvasViewport, stageSize.width, stageSize.height, canvasZoom),
    [canvasViewport, canvasZoom, stageSize.width, stageSize.height]
  );
  const [notice, setNotice] = useState("");
  const [hasUnfinalizedChanges, setHasUnfinalizedChanges] = useState(false);
  const [isRevoking, setIsRevoking] = useState(false);
  const [showExitConfirmModal, setShowExitConfirmModal] = useState(false);
  const [isCopied, setIsCopied] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [iframeKey, setIframeKey] = useState(0);

  // Multi-Page Visual AI Studio State (populated strictly from real physical template pages once loaded)
  const [pages, setPages] = useState([
    { id: "index.html", title: "Home", icon: "🏠", sectionKey: "hero", path: "index.html" },
  ]);
  const [activePage, setActivePage] = useState(() => searchParams.get("page") || "index.html");
  const pageSelectionRef = useRef(0);
  const savedDraftIdRef = useRef(null);
  useEffect(() => {
    if (savedDraftIdRef.current !== activeTemplateId) {
      editHistoryRef.current = [];
      setUndoStepCount(0);
    }
    savedDraftIdRef.current = null;
    pageSelectionRef.current += 1;
  }, [activeTemplateId]);
  const [showAddPageModal, setShowAddPageModal] = useState(false);
  const [newPageName, setNewPageName] = useState("");
  const [newPagePreset, setNewPagePreset] = useState("content");
  const [newPagePrompt, setNewPagePrompt] = useState("");
  const [addPageError, setAddPageError] = useState("");
  const [creatingPage, setCreatingPage] = useState(false);
  const [pageBuildStage, setPageBuildStage] = useState(0);
  const [pageBuildResult, setPageBuildResult] = useState(null);

  useEffect(() => {
    if (!creatingPage) return undefined;
    setPageBuildStage(0);
    const t1 = setTimeout(() => setPageBuildStage(1), 1600);
    const t2 = setTimeout(() => setPageBuildStage(2), 5500);
    const t3 = setTimeout(() => setPageBuildStage(3), 12000);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
      clearTimeout(t3);
    };
  }, [creatingPage]);

  const handleSelectPage = async (page) => {
    if (page.id === activePage) return;
    const selection = ++pageSelectionRef.current;
    // Save the current page before its section data is replaced by another page.
    if (dirtySectionsRef.current.size || saveInFlightRef.current) {
      if (autoSaveTimerRef.current) clearTimeout(autoSaveTimerRef.current);
      const started = Date.now();
      while (saveInFlightRef.current && Date.now() - started < 30000) {
        await new Promise((resolve) => setTimeout(resolve, 60));
      }
      if (saveInFlightRef.current) {
        setNotice("A save is still running. Please try switching pages again.");
        return;
      }
      if (dirtySectionsRef.current.size && !(await latestSaveRef.current?.(false, true))) return;
      if (dirtySectionsRef.current.size) return;
    }
    if (selection !== pageSelectionRef.current) return;
    const isFile = page.id && !page.id.startsWith("#");
    setActivePage(page.id);
    setEditorMode("manual");
    setSelectedPhotoNode(null);
    if (isFile) {
      // Force fresh reload of the canvas iframe for the selected subpage file
      setIframeKey((k) => k + 1);
      // Fetch dynamic extracted sections and component fields for this specific active page
      try {
        const targetId = savedDraftIdRef.current || effectiveTemplateId || templateId || initialTemplateId;
        if (targetId && targetId !== "default") {
          const effectiveToken = authToken || useAuthStore.getState()?.token;
          const extRes = await api.get(`/preview/live/${targetId}/extracted-data?page=${encodeURIComponent(page.id)}`, effectiveToken);
          if (selection !== pageSelectionRef.current) return;
          if (extRes && extRes.status === "success" && extRes.sections) {
            setSectionProps(extRes.sections);
            initialSectionPropsRef.current = JSON.parse(JSON.stringify(extRes.sections));
            dirtySectionsRef.current.clear();
            dirtyFieldsRef.current.clear();
            deletedSectionsRef.current.clear();
            deletedCardsRef.current = [];
            deletedSectionNamesRef.current = {};
            setRemovedSections(Array.isArray(extRes.removed_sections) ? extRes.removed_sections : []);
            setRemovedCards(Array.isArray(extRes.removed_cards) ? extRes.removed_cards : []);
            setHasUnfinalizedChanges(false);
            if (extRes.brand && typeof extRes.brand === "object") {
              setBrand((prev) => ({ ...prev, ...extRes.brand }));
            }
            if (extRes.sections_list && extRes.sections_list.length > 0) {
              const realDetected = extRes.sections_list.map((s) => ({
                ...s,
                icon: ICON_MAP[s.icon] || SECTION_ICONS[s.id] || Globe
              }));
              setSections(realDetected);
              setSelectedSectionId((prev) => realDetected.some((s) => s.id === prev) ? prev : realDetected[0].id);
            }
          }
        }
      } catch (err) {
        console.warn("Could not fetch page-specific extracted data:", err);
      }
    } else {
      const sId = page.id.replace("#", "");
      setSelectedSectionId(sId);
      dispatchLiveSectionScroll(sId);
    }
    if (page.sectionKey && sections.some((s) => s.id === page.sectionKey)) {
      setSelectedSectionId(page.sectionKey);
    }
    setNotice(`✓ Switched to "${page.title}" (${page.path || page.id})`);
    setTimeout(() => setNotice(""), 3000);
  };

  const handleConfirmAddPage = async () => {
    const title = newPageName.trim();
    if (!title || creatingPage) return;
    const cleanSlug = title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    if (!cleanSlug) {
      setAddPageError("Use at least one letter or number in the page title.");
      return;
    }

    const targetId = customDraftId || activeTemplateId;
    if (!targetId || targetId === "default") {
      setAddPageError("Open a real template draft to create persistent pages.");
      return;
    }

    setAddPageError("");
    setPageBuildResult(null);
    setCreatingPage(true);
    try {
      const effectiveToken = authToken || useAuthStore.getState()?.token;
      const res = await api.post(
        `/preview/live/${targetId}/pages`,
        {
          title,
          preset: newPagePreset,
          description: newPagePrompt.trim() || undefined,
        },
        effectiveToken,
        { timeoutMs: 240000 }
      );
      const nextDraftId = res?.template_id || targetId;
      if (nextDraftId && nextDraftId !== customDraftId) {
        setCustomDraftId(nextDraftId);
        try {
          const u = new URL(window.location.href);
          u.searchParams.set("template", nextDraftId);
          window.history.replaceState(null, "", u.pathname + u.search);
        } catch (_) {}
      }
      if (Array.isArray(res?.pages) && res.pages.length > 0) {
        setPages(res.pages);
      }
      const createdId = res?.page?.id || `${cleanSlug.replace(/-page$/, "")}.html`;
      setPageBuildStage(4);
      setPageBuildResult({
        title,
        pageId: createdId,
        createdFile: res?.created_file || createdId,
        connectedFiles: Array.isArray(res?.connected_files) ? res.connected_files : [],
        message: res?.message || `Created "${title}" and connected it to your template.`,
      });
      setActivePage(createdId);
      setIframeKey((k) => k + 1);
      setHasUnfinalizedChanges(false);
      try {
        queryClient.invalidateQueries({ queryKey: ["seller-templates"] });
        queryClient.invalidateQueries({ queryKey: ["my-templates"] });
        queryClient.invalidateQueries({ queryKey: ["creator-templates"] });
      } catch (_) {}
      // Load real extracted sections for the newly created page
      try {
        const extRes = await api.get(`/preview/live/${nextDraftId}/extracted-data?page=${encodeURIComponent(createdId)}`, effectiveToken);
        if (extRes?.status === "success" && extRes?.sections) {
          setSectionProps((prev) => ({ ...prev, ...extRes.sections }));
          initialSectionPropsRef.current = { ...initialSectionPropsRef.current, ...extRes.sections };
          if (extRes.sections_list?.length > 0) {
            const realDetected = extRes.sections_list.map((s) => ({
              ...s,
              icon: ICON_MAP[s.icon] || SECTION_ICONS[s.id] || Globe,
            }));
            setSections(realDetected);
            setSelectedSectionId(realDetected[0].id);
          }
        }
      } catch (_) {}
      setNotice(res?.message || `✓ AI created "${title}" and connected it to your website!`);
      setTimeout(() => setNotice(""), 5500);
    } catch (err) {
      console.warn("Could not create real template page:", err);
      setAddPageError(err?.message || "Could not create the new page. Please try again.");
    } finally {
      setCreatingPage(false);
    }
  };

  // Master Brand State
  const [brand, setBrand] = useState({
    business_name: "Apex Design Studio",
    tagline: "Next-Generation Web & Design Solutions",
    logo_text: "APEX",
    primary_color: "#b5804f",
    secondary_color: "#0ea5e9",
    contact_email: "hello@apex-studio.com",
    contact_phone: "+1 (800) 555-0199",
  });

  // Master Section Props State
  const [sectionProps, setSectionProps] = useState({
    navbar: {
      brandName: "Apex Design Studio",
      logoText: "APEX",
      navLinks: ["Templates", "Features", "Pricing", "About"],
      ctaText: "Get Started",
      stickyGlass: true,
      themeColor: "#b5804f"
    },
    hero: {
      badgeText: "🚀 Next-Gen Web Studio",
      headline: "Build Production-Ready Web Apps 10x Faster",
      subheadline: "Deploy beautifully engineered templates pre-configured with dynamic components, responsive layouts, and modern design tokens.",
      primaryCta: "Explore Templates",
      secondaryCta: "Watch Product Demo",
      stat1Value: "99.9%",
      stat1Label: "Uptime SLA",
      stat2Value: "450k+",
      stat2Label: "Active Users",
      themeColor: "#b5804f"
    },
    services: {
      sectionTitle: "Comprehensive Digital Capabilities",
      sectionSubtitle: "Everything your business needs to launch, scale, and thrive online with modern code.",
      s1Title: "Dynamic Code Generation",
      s1Desc: "Instant React & HTML layout synthesis powered by advanced pipelines.",
      s2Title: "Smart Copywriting",
      s2Desc: "Niche-tailored, high-converting copy and localized metatags.",
      s3Title: "SEO & Performance",
      s3Desc: "Lighthouse 100 optimization with automated schema markup.",
      themeColor: "#b5804f"
    },
    about: {
      badgeText: "About Apex Studio",
      title: "Crafting the Future of Agentic Web Design",
      story: "Founded in 2024, our studio bridges the gap between dynamic code generation and human craft. We provide creators, developers, and enterprises with production-ready website templates.",
      mission: "To empower every creator to build, customize, and launch world-class digital experiences effortlessly.",
      teamCount: "24 Engineers & Designers",
      themeColor: "#b5804f"
    },
    pricing: {
      title: "Flexible Transparent Pricing",
      subtitle: "Choose the perfect plan for your project size.",
      tier1Name: "Starter License",
      tier1Price: "$49",
      tier1Period: "/ license",
      tier2Name: "Commercial License",
      tier2Price: "$129",
      tier2Period: "/ license",
      tier3Name: "Extended License",
      tier3Price: "$299",
      tier3Period: "/ license",
      popular: true,
      themeColor: "#b5804f"
    },
    testimonials: {
      sectionTitle: "Trusted by Creators & Agencies Worldwide",
      quote: "AI Site Studio saved our agency over 60 engineering hours on our latest client redesign. The code quality is immaculate.",
      author: "Sarah Jenkins",
      role: "VP of Product",
      company: "CloudScale Inc.",
      rating: "5",
      themeColor: "#b5804f"
    },
    contact: {
      title: "Get in Touch with Our Team",
      subtitle: "Have questions about our templates or need custom design assistance? Reach out anytime.",
      email: "hello@apex-studio.com",
      phone: "",
      address: "",
      hours: "Mon - Fri: 9:00 AM - 6:00 PM PST",
      buttonText: "Send Message",
      themeColor: "#b5804f"
    },
    announcement: {
      badge: "Special Offer",
      title: "Spring 2026 Collection Live",
      message: "Explore our newest production-ready templates with 20% discount using promo code SPRING26.",
      ctaText: "Explore Now",
      themeColor: "#b5804f"
    },
    footer: {
      brandName: "Apex Design Studio",
      tagline: "Empowering creators with production-ready AI templates.",
      copyright: `© ${new Date().getFullYear()} Apex Design Studio. All rights reserved.`,
      link1: "Privacy Policy",
      link2: "Terms of Service",
      link3: "Support Center",
      themeColor: "#b5804f"
    }
  });
  const defaultSectionPropsRef = useRef(sectionProps);
  const initialSectionPropsRef = useRef(sectionProps);

  // Dynamic Section List State
  const [sections, setSections] = useState([]);
  const [selectedSectionId, setSelectedSectionId] = useState("navbar");
  const [designTokens, setDesignTokens] = useState(null);
  const [previewDiagnostics, setPreviewDiagnostics] = useState([]);
  const [buildVerified, setBuildVerified] = useState(false);
  const [editingSectionId, setEditingSectionId] = useState(null);
  const [renameInput, setRenameInput] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [showAddMenu, setShowAddMenu] = useState(false);
  const [removedSections, setRemovedSections] = useState([]);
  const [removedCards, setRemovedCards] = useState([]);
  const [restoringItemId, setRestoringItemId] = useState("");
  const deletedSectionNamesRef = useRef({});

  // Fetch Template Details on mount and lively detect template sections
  const autoForkedRootRef = useRef("");
  useEffect(() => {
    let cancelled = false;
    if (activeTemplateId && activeTemplateId !== "default") {
      setLoadingTemplate(true);
      setTemplateData(null);
      setSectionProps(defaultSectionPropsRef.current);
      setSections([]);

      // Fetch template details AND real extracted template sections in parallel
      const effectiveToken = authToken || useAuthStore.getState()?.token;
      const initialPageParam = new URLSearchParams(location.search).get("page") || "";
      const extractedUrl = initialPageParam
        ? `/preview/live/${activeTemplateId}/extracted-data?page=${encodeURIComponent(initialPageParam)}`
        : `/preview/live/${activeTemplateId}/extracted-data`;
      Promise.all([
        api.get(`/templates/${activeTemplateId}`, effectiveToken).catch((err) => {
          console.warn("Could not load template detail:", err);
          return getFallbackTemplate(activeTemplateId) || null;
        }),
        api.get(extractedUrl, effectiveToken).catch((err) => {
          console.warn("Could not load extracted data:", err);
          return null;
        })
      ]).then(async ([data, extracted]) => {
        // If extracted-data endpoint didn't succeed, extract directly in frontend via live preview HTML!
        if (!extracted || extracted.status !== "success") {
          try {
            const rawUrl = initialPageParam
              ? `${API_BASE}/preview/live/${activeTemplateId}/${initialPageParam.replace(/^\/+/, "")}`
              : `${API_BASE}/preview/live/${activeTemplateId}`;
            const rawRes = await fetch(rawUrl);
            if (rawRes.ok) {
              const liveHtml = await rawRes.text();
              if (typeof liveHtml === "string" && liveHtml.length > 50) {
                extracted = extractTemplateFromHtml(liveHtml);
              }
            }
          } catch (e) {
            console.warn("Frontend DOM extraction fallback error:", e);
          }
        }

        if (cancelled) return;
        let initialProps = { ...defaultSectionPropsRef.current };
        let primaryColor = "#c89666";

        // Check local storage for persistent user custom color first!
        try {
          const cachedColor = localStorage.getItem(`studio_theme_color_${activeTemplateId}`) || localStorage.getItem(`studio_theme_color_${effectiveTemplateId}`);
          if (cachedColor && /^#[0-9a-fA-F]{3,8}$/.test(cachedColor)) {
            primaryColor = cachedColor;
          }
        } catch (_) {}

        if (data) {
          setTemplateData(data);

          const forkSubTier = (user?.subscription_tier || "free").toLowerCase();
          const forkSubActive = !user?.subscription_expires_at || new Date(user.subscription_expires_at) > new Date();
          const forkPaidPlan = Boolean(
            user?.role === "admin" ||
            user?.role === "super_admin" ||
            user?.is_pro_subscriber ||
            (forkSubActive && ["pro", "creator_pro", "extreme", "agency", "enterprise"].includes(forkSubTier))
          );
          const dataIds = [String(data.id), ...(data.forked_from_template_id ? [String(data.forked_from_template_id)] : [])];
          const forkPaidOrder = Boolean(
            !data.is_free &&
            Number(data.price || 0) > 0 &&
            (data.is_purchased || userOrders.some((ord) => ord.status === "completed" && Number(ord.total ?? ord.amount ?? 0) > 0 && ord.items?.some((item) => dataIds.includes(String(item.template_id)))))
          );
          const canForkAndEdit = Boolean(isSignedIn && (forkPaidPlan || forkPaidOrder));

          // If the user holds editor rights and the template is already an owned custom draft, bind directly;
          // otherwise fork into a private isolated draft only when the user actually has Preview Editor access.
          const isOwnedEditableDraft =
            data.status === "draft" &&
            data.template_origin !== "studio" &&
            user?.id &&
            data.seller_id === user.id;
          if (isOwnedEditableDraft) {
            setCustomDraftId(data.id);
          } else if (canForkAndEdit && (!customDraftId || customDraftId === activeTemplateId) && autoForkedRootRef.current !== activeTemplateId) {
            autoForkedRootRef.current = activeTemplateId;
            api.post(`/preview/live/${activeTemplateId}/fork-draft?fresh=1`, {}, effectiveToken).then((fRes) => {
              const dId = fRes?.draft_id || fRes?.data?.draft_id;
              if (dId && !cancelled) {
                setCustomDraftId(dId);
                savedDraftIdRef.current = dId;
                const qParams = new URLSearchParams(location.search);
                const qPage = qParams.get("page") || "";
                const qMode = qParams.get("mode") || "live";
                const pageQ = qPage ? `&page=${encodeURIComponent(qPage)}` : "";
                navigate(`/preview?template=${dId}&mode=${encodeURIComponent(qMode)}${pageQ}`, { replace: true });
              }
            }).catch(() => {
              if (autoForkedRootRef.current === activeTemplateId) {
                autoForkedRootRef.current = "";
              }
            });
          }

          const fwStr = (data.framework || "").toLowerCase();
          const isReactTemplate = fwStr.includes("react") || fwStr.includes("next");
          const isVueTemplate = fwStr.includes("vue");
          const homePageFile = isReactTemplate ? "App.jsx" : isVueTemplate ? "App.vue" : "index.html";

          // Only fall back to DB plan/included_pages if live source extraction didn't return physical pages
          if (!(extracted?.status === "success" && Array.isArray(extracted.pages) && extracted.pages.length > 0)) {
            if (data.changelog?.plan?.pages && Array.isArray(data.changelog.plan.pages) && data.changelog.plan.pages.length > 0) {
              const dynamicPages = data.changelog.plan.pages.map((p, idx) => {
                const baseName = (p.name || "page").toLowerCase().replace(/[^a-z0-9]+/g, "-");
                const isHome = idx === 0 || p.filename === "index.html" || (p.name || "").toLowerCase() === "home";
                const targetFname = isHome
                  ? homePageFile
                  : isReactTemplate
                  ? `${(p.name || "Page").replace(/[^a-zA-Z0-9]/g, "")}.jsx`
                  : isVueTemplate
                  ? `${(p.name || "Page").replace(/[^a-zA-Z0-9]/g, "")}.vue`
                  : (p.filename || `${baseName}.html`);
                return {
                  id: targetFname,
                  title: isHome ? (isReactTemplate ? "App (Home)" : isVueTemplate ? "App (Home)" : "Home") : (p.name || targetFname.replace(/\.[a-z]+$/, "").replace(/[-_]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())),
                  icon: isHome ? (isReactTemplate ? "⚛️" : isVueTemplate ? "🟢" : "🏠") : (isReactTemplate ? "⚛️" : isVueTemplate ? "🟢" : "📄"),
                  path: targetFname,
                  sectionKey: targetFname.replace(/\.[a-z]+$/, ""),
                };
              });
              setPages(dynamicPages);
              setActivePage(homePageFile);
            } else if (data.included_pages && Array.isArray(data.included_pages) && data.included_pages.length > 0) {
              const dynamicPages = data.included_pages.map((pName, idx) => {
                const clean = String(pName);
                const isHome = idx === 0 || clean.toLowerCase() === "home" || clean.toLowerCase() === (data.title || "").toLowerCase();
                const targetFname = isHome
                  ? homePageFile
                  : isReactTemplate
                  ? `${clean.replace(/[^a-zA-Z0-9]/g, "")}.jsx`
                  : isVueTemplate
                  ? `${clean.replace(/[^a-zA-Z0-9]/g, "")}.vue`
                  : (clean.endsWith(".html") ? clean : `${clean.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.html`);
                return {
                  id: targetFname,
                  title: isHome ? (isReactTemplate ? "App (Home)" : isVueTemplate ? "App (Home)" : "Home") : clean.replace(/\.[a-z]+$/, "").replace(/[-_]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()),
                  icon: isHome ? (isReactTemplate ? "⚛️" : isVueTemplate ? "🟢" : "🏠") : (isReactTemplate ? "⚛️" : isVueTemplate ? "🟢" : "📄"),
                  path: targetFname,
                  sectionKey: targetFname.replace(/\.[a-z]+$/, ""),
                };
              });
              setPages(dynamicPages);
              setActivePage(homePageFile);
            }
          }

          if (primaryColor === "#c89666" && data.color_scheme) {
            if (data.color_scheme.trim().startsWith("#")) {
              primaryColor = data.color_scheme.trim();
            } else {
              const schemeLower = data.color_scheme.toLowerCase();
              if (schemeLower.includes("red")) primaryColor = "#dc2626";
              else if (schemeLower.includes("green")) primaryColor = "#059669";
              else if (schemeLower.includes("blue")) primaryColor = "#2563eb";
            }
          }

          const bName = data.title || "Apex Design Studio";
          const lText = data.title ? data.title.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 8) : "APEX";

          setBrand((prev) => ({
            ...prev,
            business_name: bName,
            logo_text: lText,
            tagline: data.short_description || prev.tagline,
            primary_color: primaryColor,
          }));

          setSectionProps((prev) => ({
            ...prev,
            navbar: { ...prev.navbar, brandName: bName, logoText: lText, themeColor: primaryColor },
            hero: { ...prev.hero, headline: `Welcome to ${bName}`, subheadline: data.short_description || data.description || prev.hero.subheadline, themeColor: primaryColor },
            about: { ...prev.about, title: `About ${bName}`, story: data.description || prev.about.story, themeColor: primaryColor },
            footer: { ...prev.footer, brandName: bName, themeColor: primaryColor }
          }));
          initialProps = {
            ...initialProps,
            navbar: { ...initialProps.navbar, brandName: bName, logoText: lText, themeColor: primaryColor },
            hero: { ...initialProps.hero, headline: `Welcome to ${bName}`, subheadline: data.short_description || data.description || initialProps.hero.subheadline, themeColor: primaryColor },
            about: { ...initialProps.about, title: `About ${bName}`, story: data.description || initialProps.about.story, themeColor: primaryColor },
            footer: { ...initialProps.footer, brandName: bName, themeColor: primaryColor },
          };
        }

        // Apply extracted brand & section props directly from template source files
        if (extracted && extracted.status === "success") {
          if (extracted.framework) {
            setTemplateData((prev) => prev ? { ...prev, framework: extracted.framework } : { framework: extracted.framework });
          }
          const diskColor = extracted.brand?.primary_color;
          if (diskColor && diskColor.startsWith("#") && primaryColor === "#c89666") {
            primaryColor = diskColor;
          }

          if (extracted.brand) {
            setBrand((prev) => ({
              ...prev,
              ...extracted.brand,
              business_name: extracted.brand.business_name || prev.business_name,
              logo_text: extracted.brand.logo_text || prev.logo_text,
              primary_color: primaryColor,
            }));
          }
          if (extracted.sections) {
            setSectionProps((prev) => ({
              ...prev,
              ...extracted.sections
            }));
            initialProps = { ...initialProps, ...extracted.sections };
          }
          initialSectionPropsRef.current = initialProps;
          setDesignTokens(extracted.tokens && typeof extracted.tokens === "object" ? extracted.tokens : null);
          setPreviewDiagnostics(Array.isArray(extracted.diagnostics) ? extracted.diagnostics : []);
          setBuildVerified(Boolean(extracted.build_verified));
          setRemovedSections(Array.isArray(extracted.removed_sections) ? extracted.removed_sections : []);
          setRemovedCards(Array.isArray(extracted.removed_cards) ? extracted.removed_cards : []);
          if (extracted.sections_list && extracted.sections_list.length > 0) {
            const realDetected = extracted.sections_list.map((s) => ({
              ...s,
              icon: ICON_MAP[s.icon] || SECTION_ICONS[s.id] || Globe
            }));
            setSections(realDetected);
            setSelectedSectionId((prev) => realDetected.some((s) => s.id === prev) ? prev : realDetected[0].id);

            // Populate top multi-page switcher with real extracted template pages
            if (extracted.pages && Array.isArray(extracted.pages) && extracted.pages.length > 0) {
              setPages(extracted.pages);
              const qPage = searchParams.get("page");
              const targetPage = qPage && extracted.pages.some((p) => p.id === qPage)
                ? qPage
                : (extracted.active_page || extracted.pages[0].id);
              setActivePage(targetPage);
            } else {
              setPages((prevPages) => {
                if (!prevPages || prevPages.length <= 1) {
                  const currentFw = (extracted.framework || templateData?.framework || "").toLowerCase();
                  const isReact = currentFw.includes("react") || currentFw.includes("next");
                  const isVue = currentFw.includes("vue");
                  const rootPageId = isReact ? "App.jsx" : isVue ? "App.vue" : "index.html";
                  const rootTitle = isReact ? "App (Home)" : isVue ? "App (Home)" : "Home";
                  const rootIcon = isReact ? "⚛️" : isVue ? "🟢" : "🏠";
                  const sectionPages = [
                    { id: rootPageId, title: rootTitle, icon: rootIcon, path: rootPageId, sectionKey: "navbar" }
                  ];
                  realDetected.forEach((sec) => {
                    if (sec.id !== "navbar" && sec.id !== "footer") {
                      sectionPages.push({
                        id: `#${sec.id}`,
                        title: sec.name,
                        icon: "📑",
                        path: `#${sec.id}`,
                        sectionKey: sec.id
                      });
                    }
                  });
                  return sectionPages;
                }
                return prevPages;
              });
            }
            return;
          }
        }

        // Fallback detection using extracted sections or template data
        const detected = detectTemplateSections(data, extracted?.sections || null);
        initialSectionPropsRef.current = initialProps;
        setSections(detected);
        if (detected.length > 0) {
          setSelectedSectionId((prev) => detected.some((s) => s.id === prev) ? prev : detected[0].id);
        }
      }).finally(() => {
        if (!cancelled) setLoadingTemplate(false);
      });
    } else {
      // Default demo mode: inspect lively
      const detected = detectTemplateSections(null, null);
      setTemplateData(null);
      setSectionProps(defaultSectionPropsRef.current);
      initialSectionPropsRef.current = defaultSectionPropsRef.current;
      setSections(detected);
      setLoadingTemplate(false);
    }
    return () => { cancelled = true; };
  }, [activeTemplateId, authToken]);

  // Active section item
  const currentSection = useMemo(() => {
    return sections.find((s) => s.id === selectedSectionId) || sections[0] || { id: "navbar", name: "Navigation Header" };
  }, [sections, selectedSectionId]);

  const currentProps = useMemo(() => {
    return sectionProps[currentSection.id] || sectionProps.navbar || {};
  }, [sectionProps, currentSection.id]);

  const forkingRef = useRef(false);

  const ensureUserDraftCopy = useCallback(async () => {
    if (customDraftId) return customDraftId;
    if (forkingRef.current) return null;
    if (templateData?.status === "draft" && templateData.template_origin !== "studio") {
      setCustomDraftId(templateData.id);
      return templateData.id;
    }
    if (!activeTemplateId || activeTemplateId === "default") return null;

    forkingRef.current = true;
    try {
      const res = await api.post(`/preview/live/${activeTemplateId}/fork-draft`);
      const newDraftId = res?.draft_id || res?.data?.draft_id || res?.template_id;
      if (newDraftId) {
        setCustomDraftId(newDraftId);
        try {
          const u = new URL(window.location.href);
          u.searchParams.set("template", newDraftId);
          window.history.replaceState(null, "", u.pathname + u.search);
        } catch (_) {}
        setNotice("📁 Cloned template to your private draft. Marketplace template is protected.");
        setTimeout(() => setNotice(""), 4500);
        return newDraftId;
      }
    } catch (err) {
      console.warn("Could not auto-fork draft:", err);
    } finally {
      forkingRef.current = false;
    }
    return null;
  }, [customDraftId, templateData, activeTemplateId]);

  // ─────────────────────────────────────────────────────────────────────────
  // Field Edit Handler: Natural Backspace & Typing (In-place live canvas DOM update)
  // ─────────────────────────────────────────────────────────────────────────
  const autoSaveTimerRef = useRef(null);
  const dirtySectionsRef = useRef(new Map());
  const dirtyFieldsRef = useRef(new Map());
  const deletedSectionsRef = useRef(new Set());
  const deletedCardsRef = useRef([]);
  const latestSaveRef = useRef(null);
  const editHistoryRef = useRef([]);
  const [undoStepCount, setUndoStepCount] = useState(0);
  const lastHistoryGroupRef = useRef({ sectionId: "", key: "", page: "", ts: 0 });

  const pushEditHistory = (sectionId, key = "") => {
    if (!sectionId) return;
    const now = Date.now();
    const prev = lastHistoryGroupRef.current;
    const isPairedField = (now - prev.ts) < 60 && prev.sectionId === sectionId;
    const isSameTypingBurst =
      key &&
      !key.toLowerCase().includes("color") &&
      key !== "cards" &&
      key !== "tagElements" &&
      prev.sectionId === sectionId &&
      prev.page === activePage &&
      prev.key === key &&
      (now - prev.ts) < 800;

    lastHistoryGroupRef.current = { sectionId, key, page: activePage, ts: now };
    if (isPairedField || isSameTypingBurst) return;

    const currentSnapshot = sectionProps[sectionId];
    if (!currentSnapshot) return;
    const secName = sections.find((s) => s.id === sectionId)?.name || sectionId;
    editHistoryRef.current = [
      ...editHistoryRef.current.slice(-49),
      {
        sectionId,
        sectionName: secName,
        page: activePage,
        prevProps: JSON.parse(JSON.stringify(currentSnapshot)),
      },
    ];
    setUndoStepCount(editHistoryRef.current.length);
  };

  const handleFieldChange = (key, value) => {
    pushEditHistory(currentSection?.id, key);
    dirtySectionsRef.current.set(currentSection.id, (dirtySectionsRef.current.get(currentSection.id) || 0) + 1);
    const fields = dirtyFieldsRef.current.get(currentSection.id) || new Set();
    fields.add(key);
    dirtyFieldsRef.current.set(currentSection.id, fields);
    const prevVal = sectionProps[currentSection?.id]?.[key];
    setHasUnfinalizedChanges(true);
    setLastEditedFieldKey(key);
    setSectionProps((prev) => ({
      ...prev,
      [currentSection.id]: {
        ...prev[currentSection.id],
        [key]: value
      }
    }));

    // If changing themeColor, instantly propagate to all live preview iframes via postMessage
    if (key === "themeColor" && typeof value === "string") {
      try {
        if (effectiveTemplateId) {
          localStorage.setItem(`studio_theme_color_${effectiveTemplateId}`, value);
          localStorage.setItem(`studio_theme_color_${activeTemplateId}`, value);
        }
      } catch (_) {}
      dispatchLiveIframeColor(value);
    } else {
      // Instantly dispatch live content update to center demo iframe without reloading
      const origVal = initialSectionPropsRef.current?.[currentSection?.id]?.[key];
      dispatchLiveContentUpdate(
        currentSection?.id,
        key,
        value,
        prevVal,
        typeof origVal === "string" && origVal.trim() ? { originalText: origVal } : null
      );
    }

    // Debounced silent background auto-save to user's database copy (Zero frontend refresh)
    if (autoSaveTimerRef.current) {
      clearTimeout(autoSaveTimerRef.current);
    }
    autoSaveTimerRef.current = setTimeout(() => {
      latestSaveRef.current?.(false, true);
    }, 3000);
  };

  // ─────────────────────────────────────────────────────────────────────────
  // Section Row Actions: Rename, Erase, Permanently Delete, Add Section
  // ─────────────────────────────────────────────────────────────────────────
  const handleStartRename = (sec, e) => {
    if (e) e.stopPropagation();
    setEditingSectionId(sec.id);
    setRenameInput(sec.name);
  };

  const handleSaveRename = (secId, e) => {
    if (e) e.stopPropagation();
    if (!renameInput.trim()) {
      setEditingSectionId(null);
      return;
    }
    setSections((prev) => prev.map((s) => (s.id === secId ? { ...s, name: renameInput.trim() } : s)));
    setEditingSectionId(null);
    setNotice(`Renamed this editor section to "${renameInput.trim()}". The source template label is unchanged.`);
    setTimeout(() => setNotice(""), 3000);
  };

  const handleCancelRename = (e) => {
    if (e) e.stopPropagation();
    setEditingSectionId(null);
  };

  const handleEraseSectionContent = (secId, e) => {
    if (e) e.stopPropagation();
    pushEditHistory(secId, "__erase__");
    setHasUnfinalizedChanges(true);
    setSectionProps((prev) => {
      const current = prev[secId] || {};
      const cleared = {};
      Object.keys(current).forEach((k) => {
        if (typeof current[k] === "boolean") cleared[k] = false;
        else if (k === "themeColor") cleared[k] = current[k];
        else cleared[k] = "";
      });
      return { ...prev, [secId]: cleared };
    });
    setNotice(`🧹 Cleared text fields for "${sections.find((s) => s.id === secId)?.name || secId}". Use backspace and type fresh!`);
    setTimeout(() => setNotice(""), 3500);
  };

  const handleDeleteSection = (secId, e) => {
    if (e) e.stopPropagation();
    const targetIdx = sections.findIndex((s) => s.id === secId);
    if (targetIdx === -1) return;
    const target = sections[targetIdx];
    if (sections.length === 1) {
      setNotice("Keep at least one section in the editor.");
      return;
    }

    const prevSnapshot = sectionProps[secId]
      ? JSON.parse(JSON.stringify(sectionProps[secId]))
      : {};
    editHistoryRef.current = [
      ...editHistoryRef.current.slice(-49),
      {
        kind: "delete_section",
        sectionId: secId,
        sectionName: target.name,
        sectionObj: target,
        sectionIndex: targetIdx,
        page: activePage,
        prevProps: prevSnapshot,
        persisted: false,
      },
    ];
    setUndoStepCount(editHistoryRef.current.length);

    setHasUnfinalizedChanges(true);
    const remaining = sections.filter((s) => s.id !== secId);
    setSections(remaining);
    if (selectedSectionId === secId && remaining.length > 0) {
      setSelectedSectionId(remaining[0].id);
    }

    deletedSectionsRef.current.add(secId);
    deletedSectionNamesRef.current[secId] = target.name;
    dirtySectionsRef.current.set(secId, (dirtySectionsRef.current.get(secId) || 0) + 1);

    dispatchLiveSectionToggle("REMOVE_SECTION", secId, {
      title: prevSnapshot.headline || prevSnapshot.title || prevSnapshot.sectionTitle || ""
    });

    if (autoSaveTimerRef.current) {
      clearTimeout(autoSaveTimerRef.current);
    }
    autoSaveTimerRef.current = setTimeout(() => {
      latestSaveRef.current?.(false, true);
    }, 350);

    const scopeNote = (secId === "navbar" || secId === "footer")
      ? "across all pages"
      : "from this page";
    setNotice(`Deleted "${target.name}" ${scopeNote} — restorable from Removed Sections.`);
    setTimeout(() => setNotice(""), 3500);
  };

  const handleAddSection = (sec) => {
    if (sections.some((s) => s.id === sec.id)) return;
    if (deletedSectionsRef.current.has(sec.id)) {
      deletedSectionsRef.current.delete(sec.id);
      dispatchLiveSectionToggle("RESTORE_SECTION", sec.id);
    }
    setHasUnfinalizedChanges(true);
    setEditorMode("manual");
    const updated = [...sections, sec];
    setSections(updated);
    setSelectedSectionId(sec.id);
    setShowAddMenu(false);
    setNotice(`Added "${sec.name}" to this editor session. The source template is unchanged.`);
    setTimeout(() => setNotice(""), 3000);
  };

  const handleRemoveCard = (sectionId, cardIdx, cardObj) => {
    if (!sectionId || !cardObj) return;
    pushEditHistory(sectionId, "cards");
    const cardTitle = cardObj.title || "";
    const cardDesc = cardObj.desc || cardObj.description || "";
    deletedCardsRef.current.push({
      section_id: sectionId,
      title: cardTitle,
      desc: cardDesc,
      tag: cardObj.tag || "",
      link: cardObj.link || cardObj.href || cardObj.url || ""
    });
    dirtySectionsRef.current.set(sectionId, (dirtySectionsRef.current.get(sectionId) || 0) + 1);
    const currentCards = Array.isArray(sectionProps[sectionId]?.cards) ? sectionProps[sectionId].cards : [];
    const updatedCards = currentCards.filter((_, idx) => idx !== cardIdx);
    setHasUnfinalizedChanges(true);
    setSectionProps((prev) => ({
      ...prev,
      [sectionId]: {
        ...prev[sectionId],
        cards: updatedCards
      }
    }));
    dispatchLiveContentUpdate(sectionId, "cards", updatedCards, null, {
      removedCardIndex: cardIdx,
      removedCardTitle: cardTitle,
      removedCardDesc: cardDesc
    });
    if (autoSaveTimerRef.current) {
      clearTimeout(autoSaveTimerRef.current);
    }
    autoSaveTimerRef.current = setTimeout(() => {
      latestSaveRef.current?.(false, true);
    }, 600);
    setNotice(`Removed "${cardTitle || `Item #${cardIdx + 1}`}" — restorable from Removed Items.`);
    setTimeout(() => setNotice(""), 3000);
  };

  const handleRestoreSection = async (secId, secName) => {
    if (!secId || restoringItemId) return;
    const targetId = savedDraftIdRef.current || customDraftId || activeTemplateId;
    if (!targetId || targetId === "default") return;
    setRestoringItemId(`sec:${secId}`);
    setNotice(`↩ Restoring "${secName || secId}"...`);
    try {
      const effectiveToken = authToken || useAuthStore.getState()?.token;
      const res = await api.post(
        `/preview/live/${targetId}/restore-section`,
        { section_id: secId, page: activePage || undefined },
        effectiveToken
      );
      if (res?.status === "success") {
        const nextDraftId = res.template_id || targetId;
        savedDraftIdRef.current = nextDraftId;
        if (nextDraftId !== customDraftId) setCustomDraftId(nextDraftId);
        setRemovedSections(Array.isArray(res.removed_sections) ? res.removed_sections : []);
        setRemovedCards(Array.isArray(res.removed_cards) ? res.removed_cards : []);
        const pageQuery = activePage ? `?page=${encodeURIComponent(activePage)}` : "";
        const extRes = await api.get(`/preview/live/${nextDraftId}/extracted-data${pageQuery}`, effectiveToken).catch(() => null);
        if (extRes?.status === "success" && extRes.sections) {
          setSectionProps(extRes.sections);
          initialSectionPropsRef.current = JSON.parse(JSON.stringify(extRes.sections));
          if (Array.isArray(extRes.sections_list) && extRes.sections_list.length > 0) {
            const restoredList = extRes.sections_list.map((s) => ({
              ...s,
              icon: ICON_MAP[s.icon] || SECTION_ICONS[s.id] || Globe
            }));
            setSections(restoredList);
            if (restoredList.some((s) => s.id === secId)) setSelectedSectionId(secId);
          }
          if (Array.isArray(extRes.removed_sections)) setRemovedSections(extRes.removed_sections);
          if (Array.isArray(extRes.removed_cards)) setRemovedCards(extRes.removed_cards);
        }
        setIframeKey((prev) => prev + 1);
        setNotice(`✓ Restored "${secName || secId}" back into your page!`);
      } else {
        setNotice(`Could not restore "${secName || secId}".`);
      }
    } catch (err) {
      setNotice(`Could not restore "${secName || secId}": ${err?.message || "Please try again."}`);
    } finally {
      setRestoringItemId("");
      setTimeout(() => setNotice(""), 3500);
    }
  };

  const handleRestoreCard = async (cardId, cardTitle) => {
    if (!cardId || restoringItemId) return;
    const targetId = savedDraftIdRef.current || customDraftId || activeTemplateId;
    if (!targetId || targetId === "default") return;
    setRestoringItemId(`card:${cardId}`);
    setNotice(`↩ Restoring "${cardTitle || "item"}"...`);
    try {
      const effectiveToken = authToken || useAuthStore.getState()?.token;
      const res = await api.post(
        `/preview/live/${targetId}/restore-card`,
        { card_id: cardId, page: activePage || undefined },
        effectiveToken
      );
      if (res?.status === "success") {
        const nextDraftId = res.template_id || targetId;
        savedDraftIdRef.current = nextDraftId;
        if (nextDraftId !== customDraftId) setCustomDraftId(nextDraftId);
        setRemovedSections(Array.isArray(res.removed_sections) ? res.removed_sections : []);
        setRemovedCards(Array.isArray(res.removed_cards) ? res.removed_cards : []);
        const pageQuery = activePage ? `?page=${encodeURIComponent(activePage)}` : "";
        const extRes = await api.get(`/preview/live/${nextDraftId}/extracted-data${pageQuery}`, effectiveToken).catch(() => null);
        if (extRes?.status === "success" && extRes.sections) {
          setSectionProps(extRes.sections);
          initialSectionPropsRef.current = JSON.parse(JSON.stringify(extRes.sections));
        }
        setIframeKey((prev) => prev + 1);
        setNotice(`✓ Restored "${cardTitle || "item"}"!`);
      } else {
        setNotice(`Could not restore "${cardTitle || "item"}".`);
      }
    } catch (err) {
      setNotice(`Could not restore "${cardTitle || "item"}": ${err?.message || "Please try again."}`);
    } finally {
      setRestoringItemId("");
      setTimeout(() => setNotice(""), 3500);
    }
  };

  const handleApplyBusinessPreset = (preset) => {
    setHasUnfinalizedChanges(true);
    const presetData = preset.data[currentSection.id];
    if (presetData) {
      pushEditHistory(currentSection.id, "__preset__");
      setSectionProps((prev) => ({
        ...prev,
        [currentSection.id]: {
          ...prev[currentSection.id],
          ...presetData
        }
      }));
      setNotice(`✓ Loaded "${preset.name}" copywriting for ${currentSection.name}!`);
      setTimeout(() => setNotice(""), 3500);
    }
  };

  const handleResetSection = async () => {
    if (autoSaveTimerRef.current) {
      clearTimeout(autoSaveTimerRef.current);
      autoSaveTimerRef.current = null;
    }

    // 1. Step back to the most recent in-session edit if history exists
    if (editHistoryRef.current.length > 0) {
      const nextStack = [...editHistoryRef.current];
      const lastEntry = nextStack.pop();
      editHistoryRef.current = nextStack;
      setUndoStepCount(nextStack.length);

      const { sectionId, sectionName, prevProps, kind, sectionObj, sectionIndex, persisted, templateId: stepTemplateId } = lastEntry;
      if (kind === "backend_revision") {
        const undoTargetId = stepTemplateId || savedDraftIdRef.current || customDraftId || effectiveTemplateId;
        if (undoTargetId && undoTargetId !== "default" && isSignedIn) {
          try {
            const effectiveToken = authToken || useAuthStore.getState()?.token;
            const undoRes = await api.post(`/preview/live/${undoTargetId}/undo-revision`, {}, effectiveToken);
            if (undoRes?.status === "success") {
              const targetPage =
                lastEntry.page && !String(lastEntry.page).startsWith("#") ? lastEntry.page : activePage;
              if (targetPage && targetPage !== activePage) {
                setActivePage(targetPage);
              }
              const pageQuery = targetPage ? `?page=${encodeURIComponent(targetPage)}` : "";
              const extRes = await api.get(`/preview/live/${undoTargetId}/extracted-data${pageQuery}`, effectiveToken).catch(() => null);
              if (extRes?.status === "success" && extRes.sections) {
                setSectionProps((prev) => ({ ...prev, ...extRes.sections }));
                initialSectionPropsRef.current = { ...initialSectionPropsRef.current, ...extRes.sections };
                if (extRes.tokens && typeof extRes.tokens === "object") {
                  setDesignTokens(extRes.tokens);
                }
                if (Array.isArray(extRes.diagnostics)) {
                  setPreviewDiagnostics(extRes.diagnostics);
                }
                if (Array.isArray(extRes.sections_list) && extRes.sections_list.length > 0) {
                  setSections(extRes.sections_list.map((s) => ({
                    ...s,
                    icon: ICON_MAP[s.icon] || SECTION_ICONS[s.id] || Globe
                  })));
                }
              }
              setIframeKey((prev) => prev + 1);
              const pageHint = targetPage ? ` on ${targetPage}` : "";
              setNotice(`↩ Stepped back 1 edit (${sectionName || "canvas change"}${pageHint} — ${nextStack.length} left).`);
              setTimeout(() => setNotice(""), 3500);
              return;
            }
          } catch (err) {
            console.warn("Undo canvas revision error:", err);
          }
        }
        setNotice("Could not step back the last canvas edit.");
        setTimeout(() => setNotice(""), 3000);
        return;
      }
      if (kind === "delete_section" && sectionObj) {
        if (persisted) {
          // Deletion already reached the saved draft archive — roll back one server revision to restore the real HTML.
          const undoTargetId = savedDraftIdRef.current || customDraftId || effectiveTemplateId;
          if (undoTargetId && undoTargetId !== "default" && isSignedIn) {
            try {
              const effectiveToken = authToken || useAuthStore.getState()?.token;
              const undoRes = await api.post(`/preview/live/${undoTargetId}/undo-revision`, {}, effectiveToken);
              if (undoRes?.status === "success") {
                const pageQuery = activePage ? `?page=${encodeURIComponent(activePage)}` : "";
                const extRes = await api.get(`/preview/live/${undoTargetId}/extracted-data${pageQuery}`, effectiveToken).catch(() => null);
                if (extRes?.status === "success" && extRes.sections) {
                  setSectionProps(extRes.sections);
                  initialSectionPropsRef.current = JSON.parse(JSON.stringify(extRes.sections));
                  if (Array.isArray(extRes.sections_list) && extRes.sections_list.length > 0) {
                    setSections(extRes.sections_list.map((s) => ({
                      ...s,
                      icon: ICON_MAP[s.icon] || SECTION_ICONS[s.id] || Globe
                    })));
                  }
                }
                setSelectedSectionId(sectionId);
                dirtySectionsRef.current.clear();
                dirtyFieldsRef.current.clear();
                deletedSectionsRef.current.clear();
                deletedCardsRef.current = [];
                setHasUnfinalizedChanges(false);
                setIframeKey((prev) => prev + 1);
                setNotice(`↩ Restored deleted section "${sectionName}".`);
                setTimeout(() => setNotice(""), 3500);
                return;
              }
            } catch (err) {
              console.warn("Undo deleted section revision error:", err);
            }
          }
        }
        // Not yet persisted to backend: restore straight back into editor state + iframe DOM.
        deletedSectionsRef.current.delete(sectionId);
        dirtySectionsRef.current.delete(sectionId);
        setSections((prev) => {
          if (prev.some((s) => s.id === sectionId)) return prev;
          const next = [...prev];
          const insertAt = typeof sectionIndex === "number" ? Math.min(Math.max(0, sectionIndex), next.length) : next.length;
          next.splice(insertAt, 0, sectionObj);
          return next;
        });
        setSectionProps((prev) => ({ ...prev, [sectionId]: JSON.parse(JSON.stringify(prevProps || {})) }));
        setSelectedSectionId(sectionId);
        dispatchLiveSectionToggle("RESTORE_SECTION", sectionId);
        setNotice(`↩ Restored "${sectionName}" (${nextStack.length} step${nextStack.length === 1 ? "" : "s"} left).`);
        setTimeout(() => setNotice(""), 3500);
        return;
      }

      const restoredProps = JSON.parse(JSON.stringify(prevProps || {}));
      if (lastEntry.page && !String(lastEntry.page).startsWith("#") && lastEntry.page !== activePage) {
        setActivePage(lastEntry.page);
      }
      if (sectionId !== currentSection?.id) {
        setSelectedSectionId(sectionId);
      }
      setSectionProps((prev) => ({ ...prev, [sectionId]: restoredProps }));
      dirtySectionsRef.current.set(sectionId, (dirtySectionsRef.current.get(sectionId) || 0) + 1);
      const restoredFields = dirtyFieldsRef.current.get(sectionId) || new Set();
      Object.keys(restoredProps).forEach((rk) => restoredFields.add(rk));
      dirtyFieldsRef.current.set(sectionId, restoredFields);

      // Sync reverted content & colors live to iframe DOM
      Object.entries(restoredProps).forEach(([k, v]) => {
        if (k === "tagElements" && Array.isArray(v)) {
          v.forEach((te) => {
            if (te?.selector) {
              dispatchLiveContentUpdate(sectionId, "tagElementColor", { selector: te.selector, color: te.color || "" });
              dispatchLiveContentUpdate(sectionId, "tagElementBgColor", { selector: te.selector, color: te.bgColor || "" });
            }
          });
        } else {
          dispatchLiveContentUpdate(sectionId, k, v);
        }
      });
      if (restoredProps.themeColor) {
        dispatchLiveIframeColor(restoredProps.themeColor);
      }

      const targetId = savedDraftIdRef.current || customDraftId || activeTemplateId;
      if (targetId && targetId !== "default") {
        try {
          await latestSaveRef.current?.(false, true);
        } catch (_) {}
      }
      setIframeKey((prev) => prev + 1);
      setNotice(`↩ Back to previous edit for "${sectionName}" (${nextStack.length} step${nextStack.length === 1 ? "" : "s"} left).`);
      setTimeout(() => setNotice(""), 3500);
      return;
    }

    // 2. No in-session undo left: step back one saved revision on the backend (if available)
    const targetId = savedDraftIdRef.current || customDraftId || effectiveTemplateId;
    if (targetId && targetId !== "default" && isSignedIn) {
      try {
        const effectiveToken = authToken || useAuthStore.getState()?.token;
        const undoRes = await api.post(`/preview/live/${targetId}/undo-revision`, {}, effectiveToken);
        if (undoRes?.status === "success") {
          const pageQuery = activePage ? `?page=${encodeURIComponent(activePage)}` : "";
          const extRes = await api.get(`/preview/live/${targetId}/extracted-data${pageQuery}`, effectiveToken).catch(() => null);
          if (extRes?.status === "success" && extRes.sections) {
            setSectionProps((prev) => ({ ...prev, ...extRes.sections }));
            initialSectionPropsRef.current = { ...initialSectionPropsRef.current, ...extRes.sections };
            if (Array.isArray(extRes.sections_list) && extRes.sections_list.length > 0) {
              const realDetected = extRes.sections_list.map((s) => ({
                ...s,
                icon: ICON_MAP[s.icon] || SECTION_ICONS[s.id] || Globe
              }));
              setSections(realDetected);
            }
          }
          dirtySectionsRef.current.clear();
          dirtyFieldsRef.current.clear();
          setHasUnfinalizedChanges(false);
          setIframeKey((prev) => prev + 1);
          setNotice(`↩ Back to previous saved edit (revision #${undoRes.restored_revision ?? 0}).`);
          setTimeout(() => setNotice(""), 3500);
          return;
        }
      } catch (err) {
        console.warn("Undo revision fallback notice:", err);
      }
    }

    // 3. Do NOT perform a destructive full section reset on 1-step Undo.
    setNotice("Already at earliest saved edit — nothing more to undo (use Revoke to revert all).");
    setTimeout(() => setNotice(""), 3500);
  };

  const handleCopyCode = () => {
    const code = `// ${currentSection.name} Output Data\n` + JSON.stringify(currentProps, null, 2);
    navigator.clipboard.writeText(code);
    setIsCopied(true);
    setTimeout(() => setIsCopied(false), 2000);
  };

  // Save manual edit to backend and reload live template
  // ─────────────────────────────────────────────────────────────────────────
  // Apply Theme Color directly into Website Code (CSS files & disk)
  // ─────────────────────────────────────────────────────────────────────────
  const handleApplyThemeColorToProject = async (newColor) => {
    setHasUnfinalizedChanges(true);
    let targetId = customDraftId || effectiveTemplateId;

    if (!targetId || targetId === "default") {
      setNotice("Theme color preview updated in memory.");
      return;
    }
    try {
      const res = await api.post(`/preview/live/${targetId}/apply-theme-color`, {
        primary_color: newColor
      });
      if (res?.tokens && typeof res.tokens === "object") {
        setDesignTokens(res.tokens);
      }
      setBuildVerified(Boolean(res?.build_verified));
      if (typeof res?.ai_credits === "number") {
        setUserTokens(res.ai_credits);
      }
      if (res?.draft_id && res.draft_id !== targetId) {
        setCustomDraftId(res.draft_id);
        targetId = res.draft_id;
        try {
          const u = new URL(window.location.href);
          u.searchParams.set("template", res.draft_id);
          window.history.replaceState(null, "", u.pathname + u.search);
        } catch (_) {}
      }
      // Save locally to guarantee persistence across browser refreshes
      try {
        localStorage.setItem(`studio_theme_color_${effectiveTemplateId}`, newColor);
        localStorage.setItem(`studio_theme_color_${activeTemplateId}`, newColor);
      } catch (_) {}
      // Broadcast live styling to iframes immediately
      dispatchLiveIframeColor(newColor, res?.tokens);
      // Update local state across all sections
      setSectionProps((prev) => {
        const next = { ...prev };
        Object.keys(next).forEach((k) => {
          next[k] = { ...next[k], themeColor: newColor };
        });
        return next;
      });
      setBrand((prev) => ({ ...prev, primary_color: newColor }));
      // Reload iframe from updated disk files
      setIframeKey((prev) => prev + 1);
      setNotice(`✓ Theme color ${newColor} permanently applied to website code (index.css)!`);
      setTimeout(() => setNotice(""), 6000);
      return res;
    } catch (err) {
      console.warn("Could not apply theme color to code:", err);
      if (err?.status === 402 || err?.message?.includes("token") || err?.message?.includes("credit")) {
        setShowTokensDepletedModal(true);
      }
      setNotice(`Could not save theme color: ${err?.message || "Please try again."}`);
      setTimeout(() => setNotice(""), 5000);
      throw err;
    }
  };

  const [savingManual, setSavingManual] = useState(false);
  const [savingWithAi, setSavingWithAi] = useState(false);
  const saveInFlightRef = useRef(false);
  const pendingAutoSaveRef = useRef(false);

  const handleSaveManual = async (useAi = false, isAutoSave = false) => {
    if (!isAutoSave && autoSaveTimerRef.current) {
      clearTimeout(autoSaveTimerRef.current);
      autoSaveTimerRef.current = null;
    }

    if (saveInFlightRef.current) {
      if (isAutoSave) {
        pendingAutoSaveRef.current = true;
        return false;
      }
      // Wait briefly for an in-flight background auto-save to finish before sending explicit save
      const waitStart = Date.now();
      while (saveInFlightRef.current && Date.now() - waitStart < 30000) {
        await new Promise((resolve) => setTimeout(resolve, 60));
      }
      if (saveInFlightRef.current) {
        setNotice("A save is still running. Please try again shortly.");
        return false;
      }
    }

    saveInFlightRef.current = true;
    pendingAutoSaveRef.current = false;

    if (!isAutoSave) {
      if (useAi) {
        setSavingWithAi(true);
        setNotice("⚡ Verifying codebase synthesis and saving changes...");
      } else {
        setSavingManual(true);
        setNotice("⚡ Fast-saving your changes directly...");
      }
    }
    try {
      if (activeTemplateId !== "default") {
        const targetId = savedDraftIdRef.current || customDraftId || activeTemplateId;
        const page_edits = {};
        const dirtySnapshot = new Map(dirtySectionsRef.current);
        const deletedSectionsSnapshot = [...deletedSectionsRef.current];
        const deletedSectionSet = new Set(deletedSectionsSnapshot.map((s) => String(s).toLowerCase()));
        const deletedSectionNamesSnapshot = {};
        deletedSectionsSnapshot.forEach((sid) => {
          if (deletedSectionNamesRef.current[sid]) deletedSectionNamesSnapshot[sid] = deletedSectionNamesRef.current[sid];
        });
        const deletedCardsSnapshot = [...deletedCardsRef.current];
        sections.forEach((sec) => {
          if (isAutoSave && !dirtySnapshot.has(sec.id)) return;
          const props = sectionProps[sec.id];
          if (!props) return;
          const baselineProps = initialSectionPropsRef.current?.[sec.id];
          const secDirtyFields = dirtyFieldsRef.current.get(sec.id) || new Set();
          const pickField = (keys, fallback = "") => {
            const dirtyKey = keys.find((k) => secDirtyFields.has(k) && k in props);
            if (dirtyKey) return props[dirtyKey] ?? "";
            const present = keys.find((k) => typeof props[k] === "string" && props[k].length > 0);
            return present ? props[present] : fallback;
          };
          page_edits[sec.id] = {
            ...props,
            ...(baselineProps ? { _baseline: baselineProps } : {}),
            title: pickField(["headline", "title", "sectionTitle", "brandName"]),
            subtitle: pickField(["subtitle", "subheadline", "sectionSubtitle"]),
            description: pickField(["story", "description"]),
            cta_text: pickField(["primaryCta", "ctaText", "buttonText"]),
            cta_link: props.ctaLink ?? "",
            phone: props.phone ?? "",
            email: props.email ?? "",
            address: props.address ?? "",
            tabs: props.tabs || [],
            filters: props.filters || [],
            cards: props.cards || [],
            socialLinks: props.socialLinks || [],
            textItems: props.textItems || [],
            tagElements: props.tagElements || [],
            brandName: props.brandName ?? "",
            logoText: props.logoText ?? "",
            navLinks: props.navLinks || []
          };
        });

        const hasNavbarSection = sections.some((sec) => sec.id === "navbar");
        if (hasNavbarSection && sectionProps.navbar && (!isAutoSave || dirtySnapshot.has("navbar"))) {
          page_edits["navbar"] = {
            ...sectionProps.navbar,
            ...(page_edits["navbar"] || {}),
            brandName: sectionProps.navbar.brandName ?? "",
            logoText: sectionProps.navbar.logoText ?? "",
            navLinks: sectionProps.navbar.navLinks || [],
            cta_text: sectionProps.navbar.ctaText ?? "",
            cta_link: sectionProps.navbar.ctaLink ?? ""
          };
        }

        const effectiveToken = authToken || useAuthStore.getState()?.token;
        const changedFields = new Set([...dirtySnapshot.keys()].flatMap((id) => [...(dirtyFieldsRef.current.get(id) || [])]));
        const themeSection = [...dirtySnapshot.keys()].reverse().find((id) => dirtyFieldsRef.current.get(id)?.has("themeColor"));
        const emailSection = [...dirtySnapshot.keys()].reverse().find((id) => dirtyFieldsRef.current.get(id)?.has("email"));
        const phoneSection = [...dirtySnapshot.keys()].reverse().find((id) => dirtyFieldsRef.current.get(id)?.has("phone"));
        const navbarBrandChanged =
          hasNavbarSection &&
          (dirtyFieldsRef.current.get("navbar")?.has("brandName") ||
            (typeof sectionProps.navbar?.brandName === "string" &&
              typeof initialSectionPropsRef.current?.navbar?.brandName === "string" &&
              sectionProps.navbar.brandName !== initialSectionPropsRef.current.navbar.brandName));
        const res = await api.post(`/preview/live/${targetId}/edit-manual`, {
          business_name: (navbarBrandChanged && !deletedSectionSet.has("navbar")) ? (sectionProps.navbar?.brandName ?? "") : undefined,
          about: (!isAutoSave && !deletedSectionSet.has("about") && sections.some((sec) => sec.id === "about" || sec.id === "hero")) ? sectionProps.about?.story || sectionProps.about?.description || sectionProps.hero?.subheadline || undefined : undefined,
          primary_color: themeSection ? sectionProps[themeSection]?.themeColor || brand.primary_color : undefined,
          secondary_color: undefined,
          contact_email: emailSection ? sectionProps[emailSection]?.email || sectionProps.contact?.email || sectionProps.footer?.email || brand.contact_email : (changedFields.has("email") ? sectionProps.contact?.email || sectionProps.footer?.email || brand.contact_email : undefined),
          contact_phone: phoneSection ? sectionProps[phoneSection]?.phone || sectionProps.contact?.phone || sectionProps.footer?.phone || brand.contact_phone : (changedFields.has("phone") ? sectionProps.contact?.phone || sectionProps.footer?.phone || brand.contact_phone : undefined),
          page: activePage,
          page_edits,
          deleted_sections: deletedSectionsSnapshot.length > 0 ? deletedSectionsSnapshot : undefined,
          deleted_cards: deletedCardsSnapshot.length > 0 ? deletedCardsSnapshot : undefined,
          section_names: Object.keys(deletedSectionNamesSnapshot).length > 0 ? deletedSectionNamesSnapshot : undefined,
          use_ai: !!useAi,
          is_auto_save: !!isAutoSave
        }, effectiveToken, { timeoutMs: useAi ? 240000 : 30000 });
        const newDraftId = res?.template_id || res?.data?.template_id;
        if (!newDraftId) throw new Error("The save endpoint did not return a draft ID.");
        const savedChanges = res?.saved_changes !== false;
        savedDraftIdRef.current = newDraftId;
        if (Array.isArray(res?.removed_sections)) setRemovedSections(res.removed_sections);
        if (Array.isArray(res?.removed_cards)) setRemovedCards(res.removed_cards);
        if (savedChanges || isAutoSave) {
          for (const [id, version] of dirtySnapshot) {
            if (dirtySectionsRef.current.get(id) === version) {
              dirtySectionsRef.current.delete(id);
              dirtyFieldsRef.current.delete(id);
            }
          }
          if (deletedSectionsSnapshot.length > 0) {
            deletedSectionsSnapshot.forEach((sid) => deletedSectionsRef.current.delete(sid));
            if (savedChanges) {
              editHistoryRef.current = editHistoryRef.current.map((entry) =>
                entry.kind === "delete_section" && deletedSectionSet.has(String(entry.sectionId).toLowerCase())
                  ? { ...entry, persisted: true }
                  : entry
              );
            }
          }
          if (deletedCardsSnapshot.length > 0) {
            deletedCardsRef.current = deletedCardsRef.current.slice(deletedCardsSnapshot.length);
          }
        }
        if (typeof res?.ai_credits === "number") {
          setUserTokens(res.ai_credits);
        }
        if (newDraftId !== customDraftId) {
          setCustomDraftId(newDraftId);
        }
        if (savedChanges && initialSectionPropsRef) {
          initialSectionPropsRef.current = JSON.parse(JSON.stringify(sectionProps));
        }
        if (dirtySectionsRef.current.size === 0) setHasUnfinalizedChanges(false);

        // Instantly invalidate seller and customized template query caches so dashboard updates immediately
        try {
          queryClient.invalidateQueries({ queryKey: ["seller-templates"] });
          queryClient.invalidateQueries({ queryKey: ["my-templates"] });
          queryClient.invalidateQueries({ queryKey: ["templates"] });
        } catch (_) {}

        if (!isAutoSave) {
          if (newDraftId !== activeTemplateId) {
            navigate(`/preview?template=${newDraftId}&mode=live${activePage ? `&page=${encodeURIComponent(activePage)}` : ""}`, { replace: true });
          }
          setViewMode("live");
          setIframeKey((prev) => prev + 1);
          setShowSaveSuccess(savedChanges);
          // Re-sync editor panel fields straight from the saved file so UI & live preview stay 100% matched.
          if (savedChanges && activePage && !String(activePage).startsWith("#")) {
            try {
              const savedExt = await api.get(
                `/preview/live/${newDraftId}/extracted-data?page=${encodeURIComponent(activePage)}`,
                effectiveToken
              );
              if (savedExt && savedExt.status === "success" && savedExt.sections) {
                setSectionProps(savedExt.sections);
                initialSectionPropsRef.current = JSON.parse(JSON.stringify(savedExt.sections));
                if (deletedSectionsSnapshot.length > 0 && Array.isArray(savedExt.sections_list) && savedExt.sections_list.length > 0) {
                  const syncedSections = savedExt.sections_list.map((s) => ({
                    ...s,
                    icon: ICON_MAP[s.icon] || SECTION_ICONS[s.id] || Globe
                  }));
                  setSections(syncedSections);
                  setSelectedSectionId((prev) => syncedSections.some((s) => s.id === prev) ? prev : syncedSections[0].id);
                }
                if (savedExt.brand && typeof savedExt.brand === "object") {
                  setBrand((prev) => ({ ...prev, ...savedExt.brand }));
                }
              }
            } catch (_) {}
          }
          const updatedCount = Array.isArray(res?.updated_files) ? res.updated_files.length : 0;
          if (!savedChanges) {
            setNotice("No matching source text changed — try editing a specific field or using Save This Section.");
          } else if (useAi) {
            setNotice(updatedCount > 0 ? `✓ AI Save updated ${updatedCount} file(s) in your draft. Re-run preview/build to verify.` : "✓ AI Save finished in your draft.");
          } else if (updatedCount > 1) {
            setNotice(`✓ Saved & synced across ${updatedCount} files in your project draft!`);
          } else {
            setNotice("✓ Saved directly to your private project draft!");
          }
        } else {
          // Silent auto-save: seamlessly sync URL state without reloading iframe or interrupting user typing
          try {
            const u = new URL(window.location.href);
            u.searchParams.set("template", newDraftId);
            window.history.replaceState(null, "", u.pathname + u.search);
          } catch (_) {}
          if (!savedChanges) {
            setNotice("No matching source text changed yet — edits remain in the editor.");
          } else {
            setNotice(
              deletedSectionsSnapshot.length > 0
                ? `✓ Deleted ${deletedSectionsSnapshot.length} section(s) and saved to your draft`
                : "✓ Changes auto-saved to your draft"
            );
          }
        }
        return Boolean(savedChanges);
      } else {
        setNotice("Preview changes are local to this session. Select a template to save a draft.");
      }
    } catch (e) {
      if (isAutoSave) {
        setNotice("Autosave failed. Your edits are still in the editor. Use Save to retry.");
      }
      if (!isAutoSave) {
        console.warn(e);
        if (e?.status === 402 || e?.message?.includes("token") || e?.message?.includes("credit")) {
          setShowTokensDepletedModal(true);
        }
        setNotice(`Could not save changes: ${e?.message || "Please try again."}`);
      }
    } finally {
      saveInFlightRef.current = false;
      if (!isAutoSave) {
        setSavingManual(false);
        setSavingWithAi(false);
      }
      setTimeout(() => setNotice(""), 3500);
      if (pendingAutoSaveRef.current) {
        pendingAutoSaveRef.current = false;
        autoSaveTimerRef.current = setTimeout(() => {
          latestSaveRef.current?.(false, true);
        }, 400);
      }
    }
  };
  latestSaveRef.current = handleSaveManual;
  useEffect(() => () => clearTimeout(autoSaveTimerRef.current), []);
  const handleFinalizeChanges = async (useAi = false) => {
    const res = await handleSaveManual(useAi);
    if (res !== false) {
      setHasUnfinalizedChanges(false);
    }
    return res;
  };

  const handleSaveSingleSection = async (sectionId) => {
    const secObj = sections.find((s) => s.id === sectionId) || currentSection;
    const secName = secObj?.name || sectionId;
    setNotice(`💾 Saving "${secName}" section to project...`);
    const res = await handleSaveManual(false, false);
    if (res) {
      setNotice(`✓ Saved "${secName}" section successfully!`);
      setTimeout(() => setNotice(""), 5000);
    }
  };

  const handleSaveAllSections = async () => {
    setNotice("⚡ Saving all sections at once across your website...");
    const res = await handleSaveManual(false, false);
    if (res) {
      setNotice("✓ Successfully saved all sections at once to your project draft!");
      setTimeout(() => setNotice(""), 5000);
    }
  };

  const handleAddMoreContent = () => {
    if (!currentSection?.id) return;
    setHasUnfinalizedChanges(true);

    // 1. If section has cards array: clone the last item's exact structure and content
    if (Array.isArray(currentProps.cards) && currentProps.cards.length > 0) {
      const last = currentProps.cards[currentProps.cards.length - 1] || {};
      const newIdx = currentProps.cards.length + 1;
      const newCard = {
        ...last,
        title: last.title ? `${last.title}` : `Item #${newIdx}`,
        desc: last.desc || last.description || "Detailed description of newly added content item...",
        tag: `Item #${newIdx}`,
        stack: last.stack || ""
      };
      const updated = [...currentProps.cards, newCard];
      handleFieldChange("cards", updated);
      dispatchLiveContentUpdate(currentSection.id, "cards", updated);
      setNotice(`✓ Added item #${newIdx} into ${currentSection.name}!`);
      setTimeout(() => setNotice(""), 4000);
      return;
    }

    // 2. If section has textItems array
    if (Array.isArray(currentProps.textItems)) {
      const last = currentProps.textItems[currentProps.textItems.length - 1] || {};
      const newIdx = currentProps.textItems.length + 1;
      const newItem = {
        id: `text-${Date.now()}-${newIdx}`,
        label: last.label || "<SPAN> TEXT",
        text: `New content text #${newIdx}`,
        originalText: "",
        isNew: true
      };
      const updated = [...currentProps.textItems, newItem];
      handleFieldChange("textItems", updated);
      dispatchLiveContentUpdate(currentSection.id, "textItems", updated);
      setNotice(`✓ Added new text element into ${currentSection.name}!`);
      setTimeout(() => setNotice(""), 4000);
      return;
    }

    // 3. Fallback: Initialize cards with a rich new item
    const newCard = {
      title: "New Showcase Item",
      desc: "Detailed description of newly added section item...",
      tag: "NEW"
    };
    handleFieldChange("cards", [newCard]);
    dispatchLiveContentUpdate(currentSection.id, "cards", [newCard]);
    setNotice(`✓ Added new content item into ${currentSection.name}!`);
    setTimeout(() => setNotice(""), 4000);
  };

  const handleRevokeChanges = async () => {
    setIsRevoking(true);
    setNotice("↩️ Revoking all changes and restoring original template...");
    try {
      const targetId = customDraftId || effectiveTemplateId;
      if (targetId && targetId !== "default") {
        try {
          await api.post(`/preview/live/${targetId}/revoke`);
        } catch (backendErr) {
          console.warn("Backend revoke warning:", backendErr);
        }
      }
      if (initialSectionPropsRef.current) {
        deletedSectionsRef.current.clear();
        deletedCardsRef.current = [];
        setSectionProps(JSON.parse(JSON.stringify(initialSectionPropsRef.current)));
        // Dispatch each section's reset values to live iframe DOM
        Object.entries(initialSectionPropsRef.current).forEach(([secId, sProps]) => {
          if (sProps && typeof sProps === "object") {
            Object.entries(sProps).forEach(([k, v]) => {
              dispatchLiveContentUpdate(secId, k, v);
            });
          }
        });
      }
      const origColor =
        initialSectionPropsRef.current?.navbar?.themeColor ||
        initialSectionPropsRef.current?.hero?.themeColor ||
        brand?.primary_color ||
        "#4F46E5";
      dispatchLiveIframeColor(origColor);
      setIframeKey((prev) => prev + 1);
      setHasUnfinalizedChanges(false);
      setShowSaveSuccess(false);
      setNotice("✓ Revoked all changes. Restored original template state.");
    } catch (err) {
      console.warn("Could not revoke changes:", err);
      setNotice(`Could not revoke changes: ${err?.message || "Please try again."}`);
    } finally {
      setIsRevoking(false);
      setTimeout(() => setNotice(""), 4000);
    }
  };

  const handleRevokeAndExit = async () => {
    await handleRevokeChanges();
    await endSessionAndWipe("back_nav");
    setShowExitConfirmModal(false);
    navigate("/marketplace");
  };

  const handleFinalizeAndExit = async () => {
    const res = await handleFinalizeChanges();
    if (res !== false) {
      try {
        queryClient.invalidateQueries({ queryKey: ["seller-templates"] });
        queryClient.invalidateQueries({ queryKey: ["my-templates"] });
        queryClient.invalidateQueries({ queryKey: ["templates"] });
      } catch (_) {}
      setShowExitConfirmModal(false);
      navigate("/marketplace");
    }
  };

  // ─────────────────────────────────────────────────────────────────────────
  // AI Prompt Assistant State & Handlers
  // ─────────────────────────────────────────────────────────────────────────
  const [aiInput, setAiInput] = useState("");
  const [selectedAiModel, setSelectedAiModel] = useState("studio-fast");
  const [aiScope, setAiScope] = useState("auto");
  const [aiPhase, setAiPhase] = useState("idle");
  const [isAiProcessing, setIsAiProcessing] = useState(false);
  const [aiLogs, setAiLogs] = useState([]);
  const [aiHistory, setAiHistory] = useState([
    {
      id: "init",
      role: "assistant",
      text: "Hello! Describe any change in plain text (e.g. 'Change colors to dark blue', 'Change headline to Jordan Cole', 'Make background dark red', 'Add 3 feature cards'). I will first create a multi-page editing plan across all pages, then apply it once you approve.",
      timestamp: "Just now"
    }
  ]);
  const [isDebugging, setIsDebugging] = useState(false);
  const chatEndRef = useRef(null);

  useEffect(() => {
    if (editorMode === "ai") {
      chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [aiHistory, isAiProcessing, editorMode]);

  useEffect(() => {
    if (!studioBuildId) return undefined;
    let active = true;
    api.get(`/studio/builds/${studioBuildId}`).then((build) => {
      if (!active || !Array.isArray(build?.messages)) return;
      const restored = build.messages
        .filter((message) => message.type !== "build_brief")
        .map((message) => ({
          id: message.id,
          role: message.role,
          text: message.content,
          timestamp: message.created_at ? new Date(message.created_at).toLocaleString() : "Saved",
        }));
      if (restored.length) setAiHistory(restored);
    }).catch((err) => console.warn("Could not restore Studio build chat:", err));
    return () => { active = false; };
  }, [studioBuildId]);

  const persistBuildMessage = async (role, content, message_type = "chat") => {
    if (!studioBuildId) return;
    try {
      await api.post(`/studio/builds/${studioBuildId}/messages`, { role, content, message_type });
    } catch (err) {
      console.warn("Could not save Studio build chat message:", err);
    }
  };

  const executeApprovedPlan = async (planItemId, planRecord) => {
    if (!planRecord || isAiProcessing) return;
    let targetId = customDraftId || activeTemplateId;
    if (!targetId || targetId === "default") return;

    setAiHistory((prev) =>
      prev.map((m) => (m.id === planItemId ? { ...m, planStatus: "executing" } : m))
    );
    setIsAiProcessing(true);
    setAiPhase("editing");
    const targetCount = planRecord.plan?.target_pages?.length || pages?.length || 1;
    setAiLogs([
      planRecord.scope === "current_page"
        ? `Phase 2: Editing ${activePage || "current page"}...`
        : `Phase 2: Editing across ${targetCount} page(s)...`
    ]);

    try {
      if (!customDraftId && isSignedIn) {
        const ensuredDraftId = await ensureUserDraftCopy().catch(() => null);
        if (ensuredDraftId) {
          targetId = ensuredDraftId;
          setCustomDraftId(ensuredDraftId);
        }
      }
      const res = await api.post(`/preview/live/${targetId}/edit-ai`, {
        prompt: planRecord.prompt,
        model: selectedAiModel,
        active_page: activePage || undefined,
        scope: planRecord.scope || aiScope,
        plan: planRecord.plan || undefined,
      }, undefined, { timeoutMs: 240000 });

      if (typeof res?.ai_credits === "number") {
        setUserTokens(res.ai_credits);
      }
      if (res?.status === "warning") {
        const warnMsg = res?.message || "Could not match target code for that plan. Try naming the exact section or text.";
        setAiHistory((prev) => [
          ...prev.map((m) => (m.id === planItemId ? { ...m, planStatus: "pending" } : m)),
          {
            id: (Date.now() + 1).toString(),
            role: "assistant",
            text: warnMsg,
            timestamp: "Just now",
          },
        ]);
        setNotice(warnMsg);
        await persistBuildMessage("assistant", warnMsg, "clarification");
        return;
      }

      const newDraftId = res?.template_id || res?.data?.template_id;
      if (!newDraftId) throw new Error("The editor did not return a saved draft.");
      setCustomDraftId(newDraftId);
      if (Array.isArray(res?.pages) && res.pages.length > 0) {
        setPages(res.pages);
        if (Array.isArray(res?.created_files) && res.created_files.length > 0) {
          const createdBase = res.created_files.map((f) => f.split("/").pop()?.toLowerCase());
          const matchedNewPage = res.pages.find((p) => createdBase.includes(String(p.id || "").toLowerCase()));
          if (matchedNewPage) {
            setActivePage(matchedNewPage.id);
          }
        }
      }
      const buildQuery = studioBuildId ? `&build=${encodeURIComponent(studioBuildId)}` : "";
      queryClient.invalidateQueries({ queryKey: ["seller-templates"] });
      queryClient.invalidateQueries({ queryKey: ["my-templates"] });
      queryClient.invalidateQueries({ queryKey: ["creator-templates"] });
      const pageQuery = activePage ? `&page=${encodeURIComponent(activePage)}` : "";
      navigate(`/preview?template=${newDraftId}&mode=live${buildQuery}${pageQuery}`, { replace: true });
      setViewMode("live");
      setIframeKey((k) => k + 1);
      try {
        const effToken = authToken || useAuthStore.getState()?.token;
        const pageParam = activePage && !String(activePage).startsWith("#") ? `?page=${encodeURIComponent(activePage)}` : "";
        const extRes = await api.get(`/preview/live/${newDraftId}/extracted-data${pageParam}`, effToken);
        if (extRes && extRes.status === "success" && extRes.sections) {
          setSectionProps((prev) => ({ ...prev, ...extRes.sections }));
          initialSectionPropsRef.current = { ...initialSectionPropsRef.current, ...extRes.sections };
        }
      } catch (_) {}

      const editedList = Array.isArray(res?.updated_files)
        ? res.updated_files
        : Array.isArray(res?.changed_files)
          ? res.changed_files
          : [];
      const assistantText = res?.message || `✓ Applied changes across ${editedList.length || 1} file(s). Live preview updated!`;
      setAiHistory((prev) => [
        ...prev.map((m) => (m.id === planItemId ? { ...m, planStatus: "executed" } : m)),
        {
          id: (Date.now() + 1).toString(),
          role: "assistant",
          text: editedList.length > 0 ? `${assistantText}\nFiles: ${editedList.join(", ")}` : assistantText,
          timestamp: "Just now",
        },
      ]);
      await persistBuildMessage("assistant", assistantText);
    } catch (err) {
      console.warn("AI editor execution failed:", err);
      if (err?.status === 402 || err?.message?.includes("token") || err?.message?.includes("credit")) {
        setShowTokensDepletedModal(true);
      }
      setNotice(`AI edit failed: ${err?.message || "Please try again."}`);
      await persistBuildMessage("assistant", `The edit was not completed: ${err?.message || "Please try again."}`, "error");
      setAiHistory((prev) => [
        ...prev.map((m) => (m.id === planItemId ? { ...m, planStatus: "pending" } : m)),
        {
          id: (Date.now() + 1).toString(),
          role: "assistant",
          text: `The edit was not completed: ${err?.message || "Please try again."}`,
          timestamp: "Just now",
        },
      ]);
    } finally {
      setIsAiProcessing(false);
      setAiPhase("idle");
      setAiLogs([]);
    }
  };

  const discardPlan = (planItemId) => {
    setAiHistory((prev) =>
      prev.map((m) => (m.id === planItemId ? { ...m, planStatus: "discarded" } : m))
    );
    setAiPhase("idle");
  };

  const togglePlanGlobalLayoutSync = (planItemId) => {
    setAiHistory((prev) =>
      prev.map((m) => {
        if (m.id !== planItemId || !m.plan) return m;
        return {
          ...m,
          plan: {
            ...m.plan,
            sync_layout_globally: !m.plan.sync_layout_globally,
          },
        };
      })
    );
  };

  const executeAiPrompt = async (customPrompt) => {
    const promptToRun = customPrompt || aiInput;
    if (!promptToRun.trim() || isAiProcessing) return;

    setAiHistory((prev) => [
      ...prev,
      { id: Date.now().toString(), role: "user", text: promptToRun, timestamp: "Just now" }
    ]);
    setAiInput("");
    setIsAiProcessing(true);
    setAiPhase("planning");
    setAiLogs([
      aiScope === "current_page"
        ? `Phase 1: Planning edits for ${activePage || "current page"}...`
        : aiScope === "auto"
          ? "Phase 1: Detecting target page(s) & drafting edit plan..."
          : `Phase 1: Planning edits across all ${pages?.length || 1} page(s)...`
    ]);
    await persistBuildMessage("user", promptToRun);

    let targetId = customDraftId || activeTemplateId;
    try {
      if (targetId !== "default") {
        const planRes = await api.post(`/preview/live/${targetId}/plan-ai`, {
          prompt: promptToRun,
          model: selectedAiModel,
          active_page: activePage || undefined,
          scope: aiScope,
        }, undefined, { timeoutMs: 90000 });

        if (typeof planRes?.ai_credits === "number") {
          setUserTokens(planRes.ai_credits);
        }
        const planData = planRes?.plan || {
          summary: `Apply requested changes across ${aiScope === "current_page" ? (activePage || "current page") : "all pages"}.`,
          scope: aiScope,
          target_pages: pages?.map((p) => p.file || p.id) || [],
          steps: [],
        };
        const planId = `plan-${Date.now()}`;
        setAiHistory((prev) => [...prev, {
          id: planId,
          role: "assistant",
          type: "plan",
          prompt: promptToRun,
          scope: planData.scope || aiScope,
          estimatedCost: planRes?.estimated_token_cost,
          plan: planData,
          planStatus: "pending",
          text: planData.summary,
          timestamp: "Just now",
        }]);
        setAiPhase("planned");
        await persistBuildMessage("assistant", `Plan ready: ${planData.summary}`);
        return;
      }

      // The built-in demo has no source archive or AI backend target. Support only the local presets here.
      const qLower = promptToRun.toLowerCase();
      const preset = qLower.includes("paris") || qLower.includes("bakery")
        ? BUSINESS_PRESETS.find((p) => p.id === "bakery")
        : qLower.includes("saas") || qLower.includes("tech")
          ? BUSINESS_PRESETS.find((p) => p.id === "saas")
          : qLower.includes("clinic") || qLower.includes("dental") || qLower.includes("medical")
            ? BUSINESS_PRESETS.find((p) => p.id === "medical")
            : null;
      if (preset) {
        handleApplyBusinessPreset(preset);
      } else if (qLower.includes("dark") || qLower.includes("glassmorphism")) {
        handleFieldChange("themeColor", "#d4a373");
        setCanvasBg("dark");
      } else {
        throw new Error("AI editing needs a real template draft. In demo mode, try a listed business or theme preset.");
      }
      const assistantText = "Applied a matching local demo preset. This did not call the AI service or save a draft.";
      setAiHistory((prev) => [...prev, {
        id: (Date.now() + 1).toString(),
        role: "assistant",
        text: assistantText,
        timestamp: "Just now"
      }]);
      await persistBuildMessage("assistant", assistantText);
    } catch (err) {
      console.warn("AI editor request failed:", err);
      if (err?.status === 402 || err?.message?.includes("token") || err?.message?.includes("credit")) {
        setShowTokensDepletedModal(true);
      }
      setNotice(`AI edit failed: ${err?.message || "Please try again."}`);
      await persistBuildMessage("assistant", `The edit was not completed: ${err?.message || "Please try again."}`, "error");
      setAiHistory((prev) => [...prev, {
        id: (Date.now() + 1).toString(),
        role: "assistant",
        text: `The edit was not completed: ${err?.message || "Please try again."}`,
        timestamp: "Just now"
      }]);
    } finally {
      setIsAiProcessing(false);
      setAiPhase((prev) => (prev === "planned" ? "planned" : "idle"));
      setAiLogs([]);
    }
  };

  const handleRunAIDebugger = async (diagnosticError = "") => {
    let targetId = customDraftId || activeTemplateId;
    if (!targetId || targetId === "default") return;
    setIsDebugging(true);
    try {
      if (!customDraftId && templateData?.status !== "draft") {
        const forkedId = await ensureUserDraftCopy();
        if (forkedId) targetId = forkedId;
      }
      const payload = typeof diagnosticError === "string" && diagnosticError.trim() ? { error: diagnosticError.trim() } : {};
      const res = await api.post(`/preview/live/${targetId}/ai-debug`, payload, undefined, { timeoutMs: 240000 });
      if (res?.template_id) setCustomDraftId(res.template_id);
      if (typeof res?.ai_credits === "number") {
        setUserTokens(res.ai_credits);
      }
      setBuildVerified(Boolean(res?.build_verified));
      setNotice(res.message || "✓ Autonomous Debugger analyzed and fixed syntax errors.");
      setViewMode("live");
      setIframeKey((prev) => prev + 1);
      try {
        const effTok = authToken || useAuthStore.getState()?.token;
        const pageQ = activePage && !String(activePage).startsWith("#") ? `?page=${encodeURIComponent(activePage)}` : "";
        const savedExt = await api.get(`/preview/live/${res?.template_id || targetId}/extracted-data${pageQ}`, effTok);
        if (savedExt?.status === "success") {
          setPreviewDiagnostics(Array.isArray(savedExt.diagnostics) ? savedExt.diagnostics : []);
          if (savedExt.tokens) setDesignTokens(savedExt.tokens);
        }
      } catch (_) {}
    } catch (err) {
      if (err?.status === 402 || err?.message?.includes("token") || err?.message?.includes("credit")) {
        setShowTokensDepletedModal(true);
      } else {
        alert("Auto Debugger: " + (err.message || "Failed to debug project."));
      }
    } finally {
      setIsDebugging(false);
      setTimeout(() => setNotice(""), 6000);
    }
  };

  const autoDebugAttemptedRef = useRef(new Set());
  const handleRunAIDebuggerRef = useRef(null);
  handleRunAIDebuggerRef.current = handleRunAIDebugger;

  useEffect(() => {
    const onPreviewMessage = (event) => {
      if (![...document.querySelectorAll("iframe")].some((frame) => frame.contentWindow === event.source)) return;
      const data = event?.data;
      if (!data || typeof data !== "object") return;
      const targetId = customDraftId || activeTemplateId;
      if (!targetId || targetId === "default") return;

      if (data.type === "STUDIO_PREVIEW_REQUEST_AI_FIX") {
        if (!isDebugging && typeof handleRunAIDebuggerRef.current === "function") {
          handleRunAIDebuggerRef.current();
        }
        return;
      }

      if (data.type === "STUDIO_PREVIEW_RUNTIME_ERROR") {
        const isEditableDraft = Boolean(customDraftId) || templateData?.status === "draft";
        if (
          isEditableDraft &&
          !isDebugging &&
          userTokens >= 2 &&
          !autoDebugAttemptedRef.current.has(targetId) &&
          typeof handleRunAIDebuggerRef.current === "function"
        ) {
          setNotice("Preview compilation failed. Review the inspector diagnostic and choose Repair with AI.");
        }
      }
    };
    window.addEventListener("message", onPreviewMessage);
    return () => window.removeEventListener("message", onPreviewMessage);
  }, [customDraftId, activeTemplateId, templateData?.status, isDebugging, userTokens]);

  // Filter sections by search query
  const filteredSections = sections.filter(
    (s) =>
      s.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (s.desc && s.desc.toLowerCase().includes(searchQuery.toLowerCase()))
  );

  const isHomePage = !activePage || activePage === "index.html" || activePage === "App.jsx" || activePage === "App.vue";
  const pageRouteParam = !isHomePage ? activePage : "";

  // Saved colors come from the draft. The color picker sends transient edits via postMessage.
  if (!isLoaded) {
    return (
      <div className="app-loading-screen">
        <div className="app-loading-spinner">
          <div className="app-spinner-track" />
          <div className="app-spinner-head" />
        </div>
      </div>
    );
  }
  // 🔒 Lock Check: Require sign-in to access Site Studio Editor
  if (!isSignedIn) {
    return (
      <div className="sb-auth-lock-overlay">
        <div className="sb-auth-lock-card">
          <div className="sb-auth-lock-icon">
            <Shield className="w-8 h-8" />
          </div>
          <div className="sb-auth-lock-badge">
            <Lock className="w-3.5 h-3.5" /> Site Studio Editor
          </div>
          <h2 className="sb-auth-lock-title">
            Sign in to Access Editor
          </h2>
          <p className="sb-auth-lock-desc">
            Sign in to personalize this template, edit live code, customize branding, and manage your private website projects.
          </p>
          <div className="sb-auth-lock-actions">
            <button
              type="button"
              onClick={() => navigate(`/sign-in?redirect=${encodeURIComponent(location.pathname + location.search)}`)}
              className="sb-auth-lock-btn-primary"
            >
              Sign In to Site Studio
              <ChevronRight className="w-4 h-4" />
            </button>
            {templateData?.slug && (
              <a
                href={`/demo/${templateData.slug}`}
                target="_blank"
                rel="noopener noreferrer"
                className="sb-auth-lock-btn-secondary"
                style={{ textDecoration: "none" }}
              >
                <Eye className="w-4 h-4 text-amber-400" />
                Try Free Live Demo Instead ↗
              </a>
            )}
            <button
              type="button"
              onClick={handleBackToMarketplace}
              className="sb-auth-lock-btn-secondary"
            >
              Back to Marketplace
            </button>
          </div>
        </div>
      </div>
    );
  }

  // 🔒 Lock Check: If signed in, block Free-plan users unless they hold Pro/Extreme/Admin or purchased this paid template
  if (isSignedIn && !hasEditorAccess && (templateData || !loadingTemplate)) {
    return (
      <div className="sb-auth-lock-overlay">
        <div className="sb-auth-lock-card">
          <div className="sb-auth-lock-icon">
            <Lock className="w-8 h-8" />
          </div>
          <div className="sb-auth-lock-badge">
            🔒 Studio Editor Locked
          </div>
          <h2 className="sb-auth-lock-title">
            {!templateData || templateData.is_free || templateData.seller_id === user?.id || Number(templateData.price || 0) <= 0
              ? "Upgrade Plan to Use Preview Editor"
              : "Purchase or Upgrade to Edit"}
          </h2>
          <p className="sb-auth-lock-desc">
            The Preview Editor is not available on the Free plan. Upgrade to Pro or Extreme (or purchase a commercial template license) to customize websites, colors, layout, and assets.
          </p>

          <div className="sb-auth-lock-info-box">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "6px" }}>
              <span style={{ fontWeight: 700, color: "#fff", fontSize: "14px" }}>{templateData?.title || "Studio Preview Editor"}</span>
              <span style={{ fontWeight: 800, color: "#f94406", fontSize: "15px" }}>
                {!templateData || templateData.is_free || Number(templateData.price || 0) <= 0 ? "PRO / EXTREME" : formatPrice(templateData.price || 49, "USD")}
              </span>
            </div>
            <div style={{ fontSize: "11px", color: "#94a3b8", lineHeight: 1.5 }}>
              ✓ Full Visual Editor • ✓ Typography, Layout &amp; Drag Tools • ✓ Live Asset Customizer
            </div>
          </div>

          <div className="sb-auth-lock-actions">
            {templateData && !templateData.is_free && Number(templateData.price || 0) > 0 && templateData.seller_id !== user?.id && (
              <button
                type="button"
                onClick={() => {
                  if (addToCart) {
                    addToCart({
                      id: templateData.id,
                      title: templateData.title,
                      price: templateData.price || 49,
                      thumbnail_url: templateData.thumbnail_url,
                      category: templateData.category,
                    });
                  }
                  navigate("/checkout");
                }}
                className="sb-auth-lock-btn-primary"
              >
                <Zap className="w-4 h-4 fill-current" />
                Buy Template to Unlock ({formatPrice(templateData.price || 49, "USD")})
              </button>
            )}
            <button
              type="button"
              onClick={() => navigate("/pricing")}
              className={templateData && !templateData.is_free && Number(templateData.price || 0) > 0 && templateData.seller_id !== user?.id ? "sb-auth-lock-btn-secondary" : "sb-auth-lock-btn-primary"}
            >
              <Sparkles className="w-4 h-4 text-amber-400" />
              Upgrade to Pro or Extreme Plan
            </button>
            {templateData?.slug && (
              <a
                href={`/demo/${templateData.slug}`}
                target="_blank"
                rel="noopener noreferrer"
                className="sb-auth-lock-btn-secondary"
                style={{ textDecoration: "none" }}
              >
                <Eye className="w-4 h-4 text-amber-400" />
                Try Free Live Demo Instead ↗
              </a>
            )}
            <button
              type="button"
              onClick={handleBackToMarketplace}
              className="sb-auth-lock-btn-secondary"
            >
              Back to Marketplace
            </button>
          </div>
        </div>
      </div>
    );
  }

  const detectedFrameworkParam = (templateData?.framework || "").toLowerCase();
  // Keep liveServerUrl completely stable during keystrokes and color changes to eliminate automatic canvas refreshing
  const previewAccessBase = previewAccessUrl
    ? `${previewAccessUrl.replace(/\/+$/, "")}/`
    : "";
  const previewBase = previewAccessUrl
    ? `${previewAccessBase}${String(pageRouteParam || "").replace(/^\/+/, "")}`
    : "";
  const liveServerUrl = effectiveTemplateId && effectiveTemplateId !== "default"
    ? (previewBase ? `${previewBase}?v=${iframeKey}${detectedFrameworkParam ? `&framework=${encodeURIComponent(detectedFrameworkParam)}` : ""}` : null)
    : null;

  return (
    <div className={cn("sb-fullpage-root", isFullscreenEditor && "sb-fullscreen-active")}>
      {/* Insufficient AI Tokens Modal */}
      {showTokensDepletedModal && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-md flex items-center justify-center p-4">
          <div className="max-w-md w-full bg-card border border-amber-500/30 rounded-2xl p-6 text-center shadow-2xl">
            <div className="w-14 h-14 rounded-2xl bg-amber-500/15 border border-amber-500/30 text-amber-400 flex items-center justify-center mx-auto mb-4">
              <Coins className="w-7 h-7" />
            </div>
            <h3 className="text-xl font-bold mb-2 text-foreground">AI Tokens Depleted</h3>
            <p className="text-sm text-muted-foreground mb-6 leading-relaxed">
              You have 0 AI editing tokens remaining. Top up your token balance or upgrade your plan to continue using AI Fill, Smart Save, code refactoring, and photo replacement.
            </p>
            <div className="flex flex-col gap-2.5">
              <button
                type="button"
                onClick={() => {
                  setShowTokensDepletedModal(false);
                  navigate("/pricing");
                }}
                className="w-full py-2.5 px-4 rounded-xl font-bold text-sm bg-gradient-to-r from-[#f94406] to-[#ff6b2b] text-white hover:brightness-110 transition-all shadow-md flex items-center justify-center gap-2 cursor-pointer"
              >
                <Sparkles className="w-4 h-4" />
                View Plans & Top-Up Tokens
              </button>
              <button
                type="button"
                onClick={() => setShowTokensDepletedModal(false)}
                className="w-full py-2.5 px-4 rounded-xl font-medium text-xs border border-border bg-card/60 hover:bg-muted/60 transition-all text-muted-foreground cursor-pointer"
              >
                Dismiss
              </button>
            </div>
          </div>
        </div>
      )}
      {/* ═══════════════════════════════════════════════════════════════════════
         TOP HEADER: No "Storybook Studio" Name!
         Shows: Back button, Active Template Logo/Title, 2 Mode Buttons:
                [ 🛠️ 1. Manual Edit ] and [ 🤖 2. AI Edit ]
      ═════════════════════════════════════════════════════════════════════════ */}
      <header className="sb-fullpage-header">
        <div className="sb-header-identity flex items-center gap-2 min-w-0">
          {/* Back Navigation Button */}
          {templateData?.template_origin === "studio" || templateData?.tags?.includes("studio-project") || searchParams.get("build") ? (
            <button
              type="button"
              onClick={() => navigate(`/studio/launch?template=${encodeURIComponent(effectiveTemplateId || "")}`)}
              className="sb-ghost-btn text-xs font-semibold py-1.5 px-2.5 border border-[#f94406]/30 text-[#f94406] hover:text-white hover:bg-[#f94406] whitespace-nowrap shrink-0"
              title="Return to Launch Hub"
            >
              <ArrowLeft className="w-3.5 h-3.5 shrink-0" />
              <span className="hidden sm:inline">Launch Hub</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={handleBackToMarketplace}
              className="sb-ghost-btn text-xs font-semibold py-1.5 px-2.5 whitespace-nowrap shrink-0"
              title="Return to marketplace"
            >
              <ArrowLeft className="w-3.5 h-3.5 shrink-0" />
              <span className="hidden sm:inline">Marketplace</span>
            </button>
          )}

          {/* Template Title & Logo */}
          <div className="sb-header-brand flex items-center gap-2 pl-2 border-l border-border/50 min-w-0">
            <div className="sb-logo-box shrink-0">
              <span className="text-white font-black text-xs tracking-tighter">
                {templateData?.title ? templateData.title.slice(0, 2).toUpperCase() : brand.logo_text.slice(0, 2)}
              </span>
            </div>
            <div className="sb-header-edit-tools flex items-center gap-1.5 min-w-0">
              <h1
                className="font-extrabold text-sm tracking-tight text-foreground truncate max-w-[140px] xl:max-w-[200px]"
                title={templateData?.title || brand.business_name}
              >
                {templateData?.title || brand.business_name}
              </h1>
              {(() => {
                const fw = String(templateData?.framework || "React").toLowerCase();
                const badgeClass = fw.includes("vue")
                  ? "bg-emerald-500/15 text-emerald-500 border-emerald-500/30"
                  : fw.includes("svelte")
                  ? "bg-amber-500/15 text-amber-500 border-amber-500/30"
                  : fw.includes("angular")
                  ? "bg-rose-500/15 text-rose-500 border-rose-500/30"
                  : fw.includes("next")
                  ? "bg-blue-500/15 text-blue-500 border-blue-500/30"
                  : fw.includes("html")
                  ? "bg-[#f94406]/15 text-[#f94406] border-[#f94406]/30"
                  : "bg-sky-500/15 text-sky-500 border-sky-500/30";
                return (
                  <span className={cn("text-[10px] font-bold px-2 py-0.5 rounded-full border whitespace-nowrap shrink-0", badgeClass)}>
                    {templateData?.framework || "React"}
                  </span>
                );
              })()}

              {/* 📸 Image Editor */}
              <button
                type="button"
                onClick={handleTogglePhotosMode}
                className={cn(
                  "flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-bold border transition-all cursor-pointer select-none whitespace-nowrap shrink-0",
                  editorMode === "assets"
                    ? "bg-emerald-500/20 border-emerald-500/50 text-emerald-700 shadow-sm"
                    : "bg-card/80 hover:bg-emerald-500/10 border-border hover:border-emerald-500/40 text-muted-foreground hover:text-emerald-500"
                )}
                title="View and replace template photos & missing image slots"
              >
                <Image className="w-3.5 h-3.5 text-emerald-500 shrink-0" />
                <span>{editorMode === "assets" ? "Editing Photos" : "Change Photos"}</span>
                {missingAssetCount > 0 ? (
                  <span className="px-1.5 py-0.2 rounded-full bg-amber-500/20 text-amber-600 border border-amber-500/40 text-[10px] font-extrabold leading-tight">
                    {missingAssetCount} missing
                  </span>
                ) : projectAssets.length > 0 ? (
                  <span className="px-1.5 py-0.2 rounded-full bg-emerald-500/15 text-emerald-600 text-[10px] font-bold leading-tight">
                    {projectAssets.length}
                  </span>
                ) : null}
              </button>

              {/* 🤖 Use AI to Change Code */}
              <button
                type="button"
                onClick={handleToggleAiMode}
                className={cn(
                  "flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-bold border transition-all cursor-pointer select-none whitespace-nowrap shrink-0",
                  editorMode === "ai"
                    ? "bg-[#f94406]/20 border-[#f94406]/50 text-[#f94406] shadow-sm"
                    : "bg-card/80 hover:bg-[#f94406]/10 border-border hover:border-[#f94406]/40 text-muted-foreground hover:text-[#f94406]"
                )}
                title="Automated Code Synthesis (Extreme Plan)"
              >
                <Sparkles className="w-3.5 h-3.5 text-[#f94406] shrink-0" />
                <span>{editorMode === "ai" ? "Synthesizing..." : "AI Code Edit"}</span>
                {!["extreme", "agency", "enterprise"].includes((user?.subscription_tier || "free").toLowerCase()) && !user?.is_admin && user?.role !== "admin" && (
                  <span className="text-[9px] uppercase px-1 py-0.5 bg-amber-500/20 text-amber-500 border border-amber-500/30 rounded font-black ml-0.5">Extreme</span>
                )}
              </button>

              {/* Quick return button to manual content editor when in photo or AI mode */}
              {editorMode !== "manual" && (
                <button
                  type="button"
                  onClick={() => {
                    setSelectedPhotoNode(null);
                    setEditorMode("manual");
                  }}
                  className="flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-bold bg-pink-500/15 hover:bg-pink-500/25 text-pink-500 border border-pink-500/30 transition-all cursor-pointer whitespace-nowrap shrink-0"
                  title="Return to section content editor"
                >
                  <Sliders className="w-3.5 h-3.5 shrink-0" />
                  <span>Edit Content</span>
                </button>
              )}
            </div>
          </div>
        </div>

        {/* Notice Toast Banner */}
        {notice && (
          <div className="hidden md:flex px-3.5 py-1 bg-emerald-500/10 border border-emerald-500/30 rounded-lg text-emerald-400 text-xs font-semibold items-center gap-2 animate-fade-in">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
            <span>{notice}</span>
          </div>
        )}

        {/* Right Header Actions */}
        <div className="sb-header-actions flex items-center gap-1.5 ml-auto">
          {/* DESKTOP ACTIONS */}
          <div className="hidden lg:flex items-center gap-1.5 flex-wrap justify-end whitespace-nowrap">
            {/* View Mode Toggle: Output View vs Live Demo */}
            <div className="sb-header-modes shrink-0">
              <button
                type="button"
                onClick={() => setViewMode("designed")}
                className={cn("sb-mode-pill-btn whitespace-nowrap", viewMode === "designed" && "active-manual")}
                title="Designed Section Output View"
              >
                <Layers className="w-3.5 h-3.5 shrink-0" />
                <span>Output</span>
              </button>
              <button
                type="button"
                onClick={() => setViewMode("live")}
                className={cn("sb-mode-pill-btn whitespace-nowrap", viewMode === "live" && "active-manual")}
                title="Real Running Compiled Live Demo IFrame"
              >
                <Play className="w-3.5 h-3.5 text-emerald-500 fill-emerald-500 shrink-0" />
                <span>Live Demo</span>
              </button>
            </div>

            <button
              type="button"
              onClick={handleCopyCode}
              className="sb-ghost-btn text-xs px-2.5 py-1.5 whitespace-nowrap shrink-0"
              title="Copy component data"
            >
              {isCopied ? <Check className="w-3.5 h-3.5 text-emerald-500 shrink-0" /> : <Copy className="w-3.5 h-3.5 shrink-0" />}
              <span>{isCopied ? "Copied" : "Copy"}</span>
            </button>

            {/* AI Tokens Counter */}
            <div
              className={cn("sb-tokens-badge whitespace-nowrap shrink-0", userTokens <= 0 && "depleted")}
              onClick={() => navigate("/pricing")}
              title="Available AI Editing Tokens. Click to manage or top up."
            >
              <Coins className="w-3.5 h-3.5 text-amber-500 shrink-0" />
              <span>{userTokens} cr</span>
            </div>

            {customDraftId || templateData?.status === "draft" ? (
              <div className="hidden xl:flex items-center gap-1 px-2.5 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/30 text-emerald-600 text-[11px] font-bold whitespace-nowrap shrink-0" title="Working on your private draft copy. Marketplace master is protected.">
                <Shield className="w-3 h-3 text-emerald-500 shrink-0" />
                <span>Private Draft</span>
              </div>
            ) : (
              <div className="hidden xl:flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#f94406]/15 border border-[#f94406]/30 text-[#f94406] text-[11px] font-semibold whitespace-nowrap shrink-0" title="Marketplace master preview. Edits auto-copy to your private draft.">
                <Sparkles className="w-3 h-3 text-[#f94406] shrink-0" />
                <span>Sandbox</span>
              </div>
            )}

            {hasUnfinalizedChanges && (
              <div className="flex items-center gap-1 px-2 py-1 rounded-full bg-amber-500/15 border border-amber-500/30 text-amber-600 text-[11px] font-bold animate-pulse whitespace-nowrap shrink-0">
                <AlertCircle className="w-3 h-3 shrink-0" />
                <span>Unsaved</span>
              </div>
            )}

            <button
              type="button"
              onClick={() => handleFinalizeChanges(false)}
              disabled={savingManual || savingWithAi}
              className="sb-primary-gradient-btn whitespace-nowrap shrink-0 px-2.5 py-1.5 text-xs"
              title="Fast direct save: Saves your edits directly into files (uses 2 credits)"
            >
              <Zap className="w-3.5 h-3.5 text-white fill-white shrink-0" />
              <span>{savingManual ? "Saving..." : "Save (2 cr)"}</span>
            </button>

            <button
              type="button"
              onClick={() => handleFinalizeChanges(true)}
              disabled={savingManual || savingWithAi}
              className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-gradient-to-r from-[#f94406] to-[#ff6b2b] hover:opacity-95 text-white text-xs font-bold shadow-sm transition-all border border-[#f94406]/30 cursor-pointer disabled:opacity-50 whitespace-nowrap shrink-0"
              title="AI Deep Save: Scans and refactors the entire codebase with AI (uses 5 credits)"
            >
              <Sparkles className={`w-3.5 h-3.5 text-amber-200 shrink-0 ${savingWithAi ? "animate-spin" : ""}`} />
              <span>{savingWithAi ? "Saving..." : "AI Save (5 cr)"}</span>
            </button>

            {hasUnfinalizedChanges && (
              <button
                type="button"
                onClick={handleRevokeChanges}
                disabled={isRevoking}
                className="sb-ghost-btn text-xs text-rose-600 hover:text-rose-700 hover:bg-rose-500/10 border border-rose-500/20 whitespace-nowrap shrink-0 px-2 py-1.5"
                title="Revoke changes and restore original template"
              >
                <RotateCcw className="w-3.5 h-3.5 shrink-0" />
                <span>Revoke</span>
              </button>
            )}

            {templateData && (
              <button
                type="button"
                onClick={() => {
                  const targetId = customDraftId || (activeTemplateId && activeTemplateId !== "default" ? activeTemplateId : "");
                  navigate(
                    targetId
                      ? `/dashboard?tab=deployments&deployTemplate=${encodeURIComponent(targetId)}&autoOpen=true`
                      : `/dashboard?tab=deployments&autoOpen=true`
                  );
                }}
                className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-gradient-to-r from-[#f94406] to-[#ff6b2b] hover:opacity-95 text-white text-xs font-bold shadow-sm transition-all border-0 cursor-pointer whitespace-nowrap shrink-0"
                title="Deploy this website live with managed hosting"
              >
                <Zap className="w-3.5 h-3.5 text-white fill-white shrink-0" />
                <span>Deploy</span>
              </button>
            )}
          </div>

          {/* MOBILE COMPACT ACTIONS (Clean single-row controls) */}
          <div className="flex lg:hidden items-center gap-1.5 flex-wrap">
            <button
              type="button"
              onClick={() => handleFinalizeChanges(false)}
              disabled={savingManual || savingWithAi}
              className="sb-primary-gradient-btn py-1.5 px-2.5 text-xs flex items-center gap-1"
              title="Fast direct save (uses 2 credits)"
            >
              <Zap className="w-3.5 h-3.5 text-white fill-white" />
              <span>{savingManual ? "Saving" : "Save (2 cr)"}</span>
            </button>
            <button
              type="button"
              onClick={() => handleFinalizeChanges(true)}
              disabled={savingManual || savingWithAi}
              className="py-1.5 px-2.5 rounded-xl bg-gradient-to-r from-[#f94406] to-[#ff6b2b] hover:opacity-95 text-white text-xs font-bold flex items-center gap-1 border border-[#f94406]/30 disabled:opacity-50"
              title="AI Deep Save across entire codebase (uses 5 credits)"
            >
              <Sparkles className={`w-3 h-3 text-amber-300 ${savingWithAi ? "animate-spin" : ""}`} />
              <span>{savingWithAi ? "Saving..." : "AI Save (5 cr)"}</span>
            </button>
          </div>
        </div>
      </header>

      <nav className="sb-mobile-panel-switcher" aria-label="Editor panels">
        {[
          { id: "sections", label: "Sections", icon: Layers, count: sections.length },
          { id: "preview", label: "Live Preview", icon: Eye },
          { id: "edit", label: "Edit Fields", icon: Sliders },
        ].map(({ id, label, icon: Icon, count }) => (
          <button
            key={id}
            type="button"
            onClick={() => setMobilePanel(id)}
            className={cn("sb-mobile-panel-tab", mobilePanel === id && "active")}
            aria-pressed={mobilePanel === id}
          >
            <Icon className="w-4 h-4" />
            <span>{label}</span>
            {count !== undefined && (
              <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-muted/80 font-mono">{count}</span>
            )}
          </button>
        ))}
      </nav>

      {/* ═══════════════════════════════════════════════════════════════════════
         MAIN 3-COLUMN STUDIO LAYOUT
      ═════════════════════════════════════════════════════════════════════════ */}
      <div className="sb-main-layout">

        {/* ─────────────────────────────────────────────────────────────────────
           LEFT COLUMN: Lively Filter Sections
           Inspects template code and only shows what is actually in this template!
        ───────────────────────────────────────────────────────────────────── */}
        <aside className={cn(
          "sb-sidebar-left transition-all duration-300",
          leftSidebarCollapsed && "sb-sidebar-collapsed",
          mobilePanel !== "sections" && "sb-mobile-hidden"
        )}>
          {/* Search Input */}
          <div className="sb-sidebar-search relative">
            <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Filter sections..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="sb-search-input"
            />
          </div>

          {/* Section Count Header */}
          <div className="px-3 py-2.5 flex items-center justify-between gap-2 border-b border-border/40 text-[11px] font-bold uppercase tracking-wider text-muted-foreground select-none">
            <div className="flex items-center gap-1.5 min-w-0">
              <span className="truncate">Sections ({sections.length})</span>
              <span className="text-[10px] text-pink-500 font-semibold shrink-0">Detected</span>
            </div>
            <button
              type="button"
              onClick={() => setLeftSidebarCollapsed(true)}
              className="hidden lg:flex p-1 rounded-md hover:bg-muted text-muted-foreground hover:text-foreground transition-colors cursor-pointer shrink-0"
              title="Collapse Sections Sidebar"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>
          </div>

          {/* Section List (Only Sections In This Template!) */}
          <div className="sb-sidebar-tree flex-1 overflow-y-auto p-2 pb-4">
            {loadingTemplate && (
              <p className="px-3 py-4 text-xs text-muted-foreground" role="status">
                Loading template sections…
              </p>
            )}
            <div className="space-y-1">
              {filteredSections.map((sec) => {
                const Icon = sec.icon || Globe;
                const isSelected = selectedSectionId === sec.id;
                const isEditingThis = editingSectionId === sec.id;

                return (
                  <div
                    key={sec.id}
                    className={cn(
                      "sb-section-row group relative flex items-center justify-between rounded-xl px-2.5 py-2 transition-all cursor-pointer",
                      isSelected
                        ? "bg-pink-500/10 text-pink-500 border border-pink-500/30 font-bold shadow-sm"
                        : "hover:bg-muted/50 text-foreground border border-transparent"
                    )}
                    onClick={() => {
                      if (!isEditingThis) {
                        setEditorMode("manual");
                        setSelectedSectionId(sec.id);
                        dispatchLiveSectionScroll(sec.id);
                        if (mobilePanel === "sections") {
                          setMobilePanel("edit");
                        }
                      }
                    }}
                  >
                    {/* Left: Icon & Name (or Inline Rename Input) */}
                    <div className="flex items-center gap-2 flex-1 min-w-0 pr-2">
                      <div className={cn(
                        "w-6 h-6 rounded-lg flex items-center justify-center flex-shrink-0",
                        isSelected ? "bg-pink-500 text-white shadow-sm" : "bg-muted text-muted-foreground"
                      )}>
                        <Icon className="w-3.5 h-3.5" />
                      </div>

                      {isEditingThis ? (
                        <div className="flex items-center gap-1 flex-1" onClick={(e) => e.stopPropagation()}>
                          <input
                            type="text"
                            value={renameInput}
                            onChange={(e) => setRenameInput(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") handleSaveRename(sec.id, e);
                              if (e.key === "Escape") handleCancelRename(e);
                            }}
                            autoFocus
                            className="w-full px-2 py-1 text-xs rounded bg-background border border-pink-500 text-foreground outline-none"
                          />
                          <button
                            type="button"
                            onClick={(e) => handleSaveRename(sec.id, e)}
                            className="p-1 hover:bg-emerald-500/20 text-emerald-500 rounded cursor-pointer"
                            title="Save name"
                          >
                            <Check className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={(e) => handleCancelRename(e)}
                            className="p-1 hover:bg-rose-500/20 text-rose-500 rounded cursor-pointer"
                            title="Cancel"
                          >
                            <X className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      ) : (
                        <div className="truncate">
                          <span className="text-xs font-semibold block truncate leading-tight">
                            {sec.name}
                          </span>
                          <span className="text-[10px] text-muted-foreground block truncate">
                            {sec.category}
                          </span>
                        </div>
                      )}
                    </div>

                    {/* Right: Actions (Rename, Erase, Delete) */}
                    {!isEditingThis && (
                      <div className="flex items-center gap-1 flex-shrink-0">
                        <button
                          type="button"
                          onClick={(e) => handleStartRename(sec, e)}
                          className="sb-row-action-btn hover:text-pink-500"
                          style={{ background: "transparent", border: "none" }}
                          title="Rename section"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={(e) => handleEraseSectionContent(sec.id, e)}
                          className="sb-row-action-btn hover:text-amber-500"
                          style={{ background: "transparent", border: "none" }}
                          title="Erase / clear content in this row"
                        >
                          <Eraser className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={(e) => handleDeleteSection(sec.id, e)}
                          className="sb-row-action-btn hover:text-rose-500"
                          style={{ background: "transparent", border: "none" }}
                          title="Delete section (restorable)"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            {removedSections.length > 0 && (
              <div className="mt-3 pt-3 border-t border-border/60 space-y-1.5">
                <div className="flex items-center justify-between px-1">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-amber-500">
                    Removed Sections ({removedSections.length})
                  </span>
                </div>
                <div className="space-y-1">
                  {removedSections.map((rem) => {
                    const isRestoringThis = restoringItemId === `sec:${rem.id}`;
                    return (
                      <div
                        key={`${rem.id}-${rem.page}`}
                        className="flex items-center justify-between gap-2 px-2.5 py-2 rounded-xl border border-amber-500/25 bg-amber-500/5"
                      >
                        <div className="min-w-0">
                          <span className="text-xs font-semibold block truncate text-foreground/85">
                            {rem.name || rem.id}
                          </span>
                          <span className="text-[10px] text-muted-foreground block truncate">
                            {rem.is_shared ? "All pages" : rem.page}
                          </span>
                        </div>
                        <button
                          type="button"
                          disabled={Boolean(restoringItemId)}
                          onClick={() => handleRestoreSection(rem.id, rem.name)}
                          className="flex items-center gap-1 px-2 py-1 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 text-amber-500 text-[10px] font-bold shrink-0 cursor-pointer disabled:opacity-50"
                          title={`Restore ${rem.name || rem.id}`}
                        >
                          <RotateCcw className={`w-3 h-3 ${isRestoringThis ? "animate-spin" : ""}`} />
                          <span>{isRestoringThis ? "..." : "Restore"}</span>
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </aside>

        {/* ─────────────────────────────────────────────────────────────────────
           CENTER COLUMN: Expansive Stage
           Displays Real Designed Output View (or Real Running Live Demo IFrame)
        ───────────────────────────────────────────────────────────────────── */}
        <main className={cn("sb-center-stage relative", mobilePanel !== "preview" && "sb-mobile-hidden")}>
          {/* Floating Expand Pills for Collapsed Sidebars */}
          {!isFullscreenEditor && leftSidebarCollapsed && (
            <button
              type="button"
              onClick={() => setLeftSidebarCollapsed(false)}
              className="hidden lg:flex absolute left-3 top-14 z-30 items-center gap-1.5 px-3 py-1.5 rounded-xl bg-card/95 backdrop-blur-md border border-border shadow-lg hover:border-primary/50 text-xs font-bold text-foreground transition-all cursor-pointer"
              title="Expand Sections"
            >
              <ChevronRight className="w-3.5 h-3.5 text-pink-500" />
              <span>Sections</span>
            </button>
          )}

          {!isFullscreenEditor && rightSidebarCollapsed && (
            <button
              type="button"
              onClick={() => setRightSidebarCollapsed(false)}
              className="hidden lg:flex absolute right-3 top-14 z-30 items-center gap-1.5 px-3 py-1.5 rounded-xl bg-card/95 backdrop-blur-md border border-border shadow-lg hover:border-primary/50 text-xs font-bold text-foreground transition-all cursor-pointer"
              title="Expand Editor"
            >
              <span>Editor</span>
              <ChevronLeft className="w-3.5 h-3.5 text-pink-500" />
            </button>
          )}
          {/* Multi-Page Visual Switcher Bar */}
          <div className="sb-page-switcher-bar">
            <div className="sb-page-tabs flex items-center gap-1.5 overflow-x-auto py-1 flex-1 min-w-0">
              <div className="flex items-center gap-1 text-[11px] font-extrabold uppercase tracking-wider text-muted-foreground mr-1 shrink-0">
                <Layers className="w-3.5 h-3.5 text-[#f94406]" />
                <span className="hidden sm:inline">Pages ({pages.length}):</span>
              </div>
              {pages.map((p) => {
                const isActive = activePage === p.id;
                return (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => handleSelectPage(p)}
                    className={cn(
                      "sb-page-tab-btn",
                      isActive && "active"
                    )}
                    title={`Switch to ${p.title} (${p.path || p.id})`}
                  >
                    <span>{p.icon || "📄"}</span>
                    <span>{p.title}</span>
                    {p.isNew && (
                      <span className="text-[9px] px-1 py-0.2 rounded bg-[#f94406]/20 text-[#f94406] font-bold">NEW</span>
                    )}
                  </button>
                );
              })}
              <button
                type="button"
                onClick={() => { setPageBuildResult(null); setAddPageError(""); setShowAddPageModal(true); }}
                className="sb-add-page-btn whitespace-nowrap"
                title="Create a new subpage in this website"
              >
                <Plus className="w-3 h-3 text-[#f94406] shrink-0" />
                <span>Add Page</span>
              </button>
            </div>
            <div className="text-[11px] text-muted-foreground font-semibold px-2 py-0.5 rounded-md bg-muted/30 border border-border/40 shrink-0 hidden md:flex items-center gap-1 whitespace-nowrap">
              <span className="text-emerald-400">●</span>
              <span>Multi-Page Live Sync</span>
            </div>
          </div>

          {/* Stage Toolbar */}
          <div className="sb-stage-toolbar">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse shrink-0" />
              {isFullscreenEditor ? (
                <select
                  aria-label="Jump to section"
                  value={selectedSectionId}
                  onChange={(e) => {
                    const secId = e.target.value;
                    setSelectedSectionId(secId);
                    dispatchLiveSectionScroll(secId);
                  }}
                  className="text-xs font-bold text-foreground bg-muted/60 border border-border/70 rounded-lg px-2 py-1 max-w-[160px] truncate cursor-pointer outline-none focus:border-primary"
                  title="Jump to a section in this page"
                >
                  {sections.map((sec) => (
                    <option key={sec.id} value={sec.id}>
                      {sec.name}
                    </option>
                  ))}
                </select>
              ) : (
                <h2 className="font-bold text-sm text-foreground flex items-center gap-2 min-w-0">
                  <span className="truncate">{currentSection.name}</span>
                  <span className="text-xs text-pink-500 font-normal whitespace-nowrap shrink-0">
                    {viewMode === "live" ? "· Real Live Demo" : "· Designed Output View"}
                  </span>
                </h2>
              )}
            </div>

            {/* Viewport Presets and Background Theme */}
            <div className="sb-stage-actions flex items-center gap-2 flex-wrap">
              {/* Viewport Width Buttons & Device Indicators */}
              <div className="sb-stage-devices flex items-center gap-2">
                <div className="sb-viewport-switcher">
                  <button
                    type="button"
                    aria-label="Desktop view"
                    onClick={() => setCanvasViewport("desktop")}
                    className={cn("sb-tool-btn", canvasViewport === "desktop" && "active")}
                    title="Desktop Monitor (1280px+)"
                  >
                    <Monitor className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Laptop view"
                    onClick={() => setCanvasViewport("laptop")}
                    className={cn("sb-tool-btn", canvasViewport === "laptop" && "active")}
                    title="MacBook Laptop (1024px)"
                  >
                    <Laptop className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Tablet view"
                    onClick={() => setCanvasViewport("tablet")}
                    className={cn("sb-tool-btn", canvasViewport === "tablet" && "active")}
                    title="iPad Tablet (768px)"
                  >
                    <Tablet className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Mobile view"
                    onClick={() => setCanvasViewport("mobile")}
                    className={cn("sb-tool-btn", canvasViewport === "mobile" && "active")}
                    title="iPhone Mobile (393px)"
                  >
                    <Smartphone className="w-3.5 h-3.5" />
                  </button>
                </div>
                <span className="text-[11px] font-semibold text-muted-foreground hidden md:inline px-2 py-0.5 rounded-full bg-muted/60 border border-border/50 select-none">
                  {canvasViewport === "mobile"
                    ? `iPhone 16 Pro (393 × 852${viewportMetrics.effectiveScale < 0.99 ? ` · ${Math.round(viewportMetrics.effectiveScale * 100)}%` : ""})`
                    : canvasViewport === "tablet"
                    ? `iPad Air (768 × 1024${viewportMetrics.effectiveScale < 0.99 ? ` · ${Math.round(viewportMetrics.effectiveScale * 100)}%` : ""})`
                    : canvasViewport === "laptop"
                    ? `MacBook Pro (1024 × 640${viewportMetrics.effectiveScale < 0.99 ? ` · ${Math.round(viewportMetrics.effectiveScale * 100)}%` : ""})`
                    : viewportMetrics.isFluid
                    ? "Desktop (Fluid)"
                    : `Desktop (1280px · ${Math.round(viewportMetrics.effectiveScale * 100)}%)`}
                </span>
              </div>

              {/* Canvas Background Buttons */}
              <div className="sb-bg-switcher">
                <button
                  type="button"
                  onClick={() => setCanvasBg("light")}
                  className={cn("sb-tool-btn", canvasBg === "light" && "active")}
                  title="White Canvas"
                >
                  <Sun className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setCanvasBg("dark")}
                  className={cn("sb-tool-btn", canvasBg === "dark" && "active")}
                  title="Studio Dark Canvas"
                >
                  <Moon className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setCanvasBg("grid")}
                  className={cn("sb-tool-btn", canvasBg === "grid" && "active")}
                  title="Dot Grid Canvas"
                >
                  <Grid className="w-3.5 h-3.5" />
                </button>
              </div>

              {/* Canvas Zoom In / Out Controls */}
              <div className="flex items-center gap-0.5 rounded-lg border border-border/60 bg-muted/40 px-1 py-0.5">
                <button
                  type="button"
                  onClick={() => setCanvasZoom((z) => Math.max(0.5, Number((z - 0.15).toFixed(2))))}
                  disabled={canvasZoom <= 0.5}
                  className="sb-tool-btn disabled:opacity-40"
                  title="Zoom Out Canvas"
                >
                  <ZoomOut className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setCanvasZoom(1)}
                  className="px-1.5 text-[11px] font-mono font-semibold text-muted-foreground hover:text-foreground cursor-pointer"
                  title="Reset Canvas Zoom to 100%"
                >
                  {Math.round(canvasZoom * 100)}%
                </button>
                <button
                  type="button"
                  onClick={() => setCanvasZoom((z) => Math.min(1.5, Number((z + 0.15).toFixed(2))))}
                  disabled={canvasZoom >= 1.5}
                  className="sb-tool-btn disabled:opacity-40"
                  title="Zoom In Canvas"
                >
                  <ZoomIn className="w-3.5 h-3.5" />
                </button>
              </div>

              <button
                type="button"
                onClick={handleResetSection}
                className="sb-ghost-btn text-xs py-1"
                title="Go back 1 step to your previous edit (Undo)"
              >
                <RotateCcw className="w-3 h-3" />
                <span>Undo{undoStepCount > 0 ? ` (${undoStepCount})` : ""}</span>
              </button>

              {isFullscreenEditor ? (
                <>
                  <button
                    type="button"
                    onClick={handleToggleInspectorDrawer}
                    className={cn(
                      "sb-ghost-btn text-xs py-1 px-2 border whitespace-nowrap",
                      fullscreenInspectorOpen && editorMode === "manual"
                        ? "bg-primary/15 border-primary/50 text-primary font-bold"
                        : "border-border/70"
                    )}
                    title="Open floating Inspector & Section Fields drawer"
                  >
                    <PanelRight className="w-3.5 h-3.5" />
                    <span>Inspector</span>
                  </button>

                  <button
                    type="button"
                    onClick={handleTogglePhotosMode}
                    className={cn(
                      "sb-ghost-btn text-xs py-1 px-2 border whitespace-nowrap",
                      fullscreenInspectorOpen && editorMode === "assets"
                        ? "bg-emerald-500/15 border-emerald-500/50 text-emerald-600 font-bold"
                        : "border-border/70"
                    )}
                    title="Replace photos in Full Screen"
                  >
                    <Image className="w-3.5 h-3.5 text-emerald-500" />
                    <span className="hidden sm:inline">Photos</span>
                  </button>

                  <button
                    type="button"
                    onClick={handleToggleAiMode}
                    className={cn(
                      "sb-ghost-btn text-xs py-1 px-2 border whitespace-nowrap",
                      fullscreenInspectorOpen && editorMode === "ai"
                        ? "bg-[#f94406]/15 border-[#f94406]/50 text-[#f94406] font-bold"
                        : "border-border/70"
                    )}
                    title="AI Code Edit in Full Screen"
                  >
                    <Sparkles className="w-3.5 h-3.5 text-[#f94406]" />
                    <span className="hidden sm:inline">AI</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handleFinalizeChanges(false)}
                    disabled={savingManual || savingWithAi}
                    className="sb-primary-gradient-btn py-1 px-2.5 text-xs whitespace-nowrap"
                    title="Save your edits directly (uses 2 credits)"
                  >
                    <Zap className="w-3.5 h-3.5 text-white fill-white shrink-0" />
                    <span>{savingManual ? "Saving..." : "Save (2 cr)"}</span>
                    {hasUnfinalizedChanges && (
                      <span className="w-1.5 h-1.5 rounded-full bg-amber-300 animate-pulse" />
                    )}
                  </button>

                  <button
                    type="button"
                    onClick={() => handleFinalizeChanges(true)}
                    disabled={savingManual || savingWithAi}
                    className="hidden sm:inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-gradient-to-r from-[#f94406] to-[#ff6b2b] hover:opacity-95 text-white text-xs font-bold shadow-sm transition-all border border-[#f94406]/30 cursor-pointer disabled:opacity-50 whitespace-nowrap"
                    title="AI Deep Save (uses 5 credits)"
                  >
                    <Sparkles className={`w-3 h-3 text-amber-200 shrink-0 ${savingWithAi ? "animate-spin" : ""}`} />
                    <span>{savingWithAi ? "Saving..." : "AI Save"}</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setFullscreenInspectorOpen(false);
                      setIsFullscreenEditor(false);
                    }}
                    className="sb-fullscreen-toggle-btn active"
                    title="Exit Full Screen Editor (Esc)"
                  >
                    <Minimize2 className="w-3.5 h-3.5" />
                    <span>Exit</span>
                  </button>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={() => setIsFullscreenEditor(true)}
                    className="sb-fullscreen-toggle-btn"
                    title="Expand canvas to Full Screen for wide desktop editing"
                  >
                    <Maximize2 className="w-3.5 h-3.5" />
                    <span>Full Screen</span>
                  </button>

                  {/* Desktop Right Sidebar Collapse Button */}
                  {!rightSidebarCollapsed && (
                    <button
                      type="button"
                      onClick={() => setRightSidebarCollapsed(true)}
                      className="hidden lg:flex sb-ghost-btn text-xs py-1 px-2 items-center gap-1 cursor-pointer"
                      title="Collapse Editor Panel"
                    >
                      <span className="hidden xl:inline">Collapse</span>
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  )}
                </>
              )}
            </div>
          </div>

          {/* Canvas Area with Smooth Resizing, Zoom & Hardware Device Frames */}
          <div ref={stageAreaRef} className={cn("sb-stage-canvas-area", `sb-bg-${canvasBg}`)}>
            {/* Viewport Outer Scroll & Alignment Container */}
            <div className={cn(
              "w-full h-full transition-all duration-300 flex flex-col",
              viewportMetrics.isFluid
                ? "items-center justify-start p-0 overflow-hidden"
                : canvasViewport === "desktop" && canvasZoom <= 1
                ? "items-center justify-start p-0 overflow-hidden"
                : viewportMetrics.outerW * viewportMetrics.effectiveScale > Math.max(0, (stageSize.width || 9999) - 24)
                ? "items-start justify-start py-4 px-3 overflow-auto"
                : canvasZoom > 1 || viewportMetrics.outerH * viewportMetrics.effectiveScale > Math.max(0, (stageSize.height || 9999) - 24)
                ? "items-center justify-start py-4 px-3 overflow-auto"
                : "items-center justify-center py-4 px-3 overflow-auto"
            )}>
              {/* Layout-reserving scaled container */}
              <div
                className="relative mx-auto shrink-0 transition-all duration-200"
                style={
                  viewportMetrics.isFluid
                    ? { width: "100%", height: "100%" }
                    : {
                        width: `${Math.round(viewportMetrics.outerW * viewportMetrics.effectiveScale)}px`,
                        height: `${Math.round(viewportMetrics.outerH * viewportMetrics.effectiveScale)}px`,
                      }
                }
              >
                {/* Responsive Hardware Device Outer Wrapper */}
                <div
                  className={cn(
                    "relative flex flex-col select-none transition-all duration-200",
                    canvasViewport === "mobile" && "bg-[#181d28] p-[10px] rounded-[52px] shadow-[0_25px_70px_-15px_rgba(0,0,0,0.85),0_0_0_1px_rgba(255,255,255,0.12),inset_0_0_0_2px_rgba(0,0,0,0.5)]",
                    canvasViewport === "tablet" && "bg-[#181d28] p-[14px] rounded-[38px] shadow-[0_25px_70px_-15px_rgba(0,0,0,0.85),0_0_0_1px_rgba(255,255,255,0.1)]",
                    canvasViewport === "laptop" && "bg-[#0f172a] p-[10px] pb-0 rounded-t-2xl border-[2px] border-b-0 border-[#334155] shadow-2xl",
                    canvasViewport === "desktop" && "rounded-none border-0 shadow-none overflow-hidden bg-white"
                  )}
                  style={
                    viewportMetrics.isFluid
                      ? { width: "100%", height: "100%" }
                      : {
                          width: `${viewportMetrics.outerW}px`,
                          height: `${viewportMetrics.outerH}px`,
                          transform: viewportMetrics.effectiveScale !== 1 ? `scale(${viewportMetrics.effectiveScale})` : undefined,
                          transformOrigin: "top left",
                        }
                  }
                >
                {/* 1. Mobile Physical Side Buttons */}
                {canvasViewport === "mobile" && (
                  <>
                    <div className="absolute -left-[12px] top-[115px] w-[3px] h-[26px] bg-slate-600 rounded-l-sm pointer-events-none" />
                    <div className="absolute -left-[12px] top-[155px] w-[3px] h-[48px] bg-slate-600 rounded-l-sm pointer-events-none" />
                    <div className="absolute -left-[12px] top-[215px] w-[3px] h-[48px] bg-slate-600 rounded-l-sm pointer-events-none" />
                    <div className="absolute -right-[12px] top-[165px] w-[3px] h-[72px] bg-slate-600 rounded-r-sm pointer-events-none" />
                  </>
                )}

                {/* 2. Laptop FaceTime Camera Notch */}
                {canvasViewport === "laptop" && (
                  <div className="absolute top-0 left-1/2 -translate-x-1/2 w-24 h-4 bg-black rounded-b-lg flex items-center justify-center gap-2 z-30 pointer-events-none">
                    <span className="w-2 h-2 rounded-full bg-[#111] border border-[#222]" />
                    <span className="w-1 h-1 rounded-full bg-emerald-500/80 shadow-[0_0_4px_#10b981]" />
                  </div>
                )}

                {/* 3. Inner Screen Display Box */}
                <div
                  className={cn(
                    "relative w-full overflow-hidden flex flex-col transition-all duration-300",
                    canvasViewport === "mobile" && "h-full bg-black rounded-[42px] border border-white/5 shadow-inner",
                    canvasViewport === "tablet" && "h-full bg-black rounded-[24px] border border-white/5 shadow-inner",
                    canvasViewport === "laptop" && "rounded-t-md bg-white shadow-inner",
                    canvasViewport === "desktop" && "h-full w-full bg-white rounded-none border-0 shadow-none"
                  )}
                  style={
                    canvasViewport === "laptop"
                      ? { height: `${viewportMetrics.screenH}px` }
                      : undefined
                  }
                >
                  {/* Dynamic Island Header Bar for Mobile (dedicated non-overlapping status strip) */}
                  {canvasViewport === "mobile" && (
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

                  {/* iPad Status Bar & Camera Dot for Tablet */}
                  {canvasViewport === "tablet" && (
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

                  {/* ── Screen Content Viewport (PERSISTENT IFRAME - NEVER RELOADS ON RESIZE) ── */}
                  <div className="w-full flex-1 min-h-0 overflow-hidden bg-white">
                    {viewMode === "live" ? (
                      liveServerUrl ? (
                        <iframe
                          key={`${iframeKey}-${activePage}`}
                          src={liveServerUrl}
                          title="Live Demo Preview"
                          sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox"
                          referrerPolicy="no-referrer"
                          className="block h-full w-full border-none bg-white"
                        />
                      ) : (
                        <div className="w-full h-full flex items-center justify-center bg-slate-50 p-6">
                          <div className="max-w-md text-center rounded-2xl border border-slate-200 bg-white p-6 shadow-lg">
                            {previewAccessError ? (
                              <>
                                <AlertCircle className="mx-auto mb-3 h-8 w-8 text-rose-500" />
                                <h3 className="text-base font-bold text-slate-900">Live preview could not be opened</h3>
                                <p className="mt-2 text-sm text-slate-600">{previewAccessError}</p>
                                <button
                                  type="button"
                                  onClick={() => setPreviewAccessRetry((attempt) => attempt + 1)}
                                  className="mt-4 inline-flex items-center gap-2 rounded-lg bg-orange-600 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-700"
                                >
                                  <RefreshCw className="h-4 w-4" /> Retry preview
                                </button>
                              </>
                            ) : (
                              <>
                                <RefreshCw className="mx-auto mb-3 h-7 w-7 animate-spin text-orange-600" />
                                <p className="text-sm font-medium text-slate-700">Preparing your live preview…</p>
                              </>
                            )}
                          </div>
                        </div>
                      )
                    ) : (
                      <div className="w-full h-full overflow-y-auto">
                        {renderDesignedOutputView(currentSection.id, currentProps)}
                      </div>
                    )}
                  </div>

                  {/* Mobile Home Indicator */}
                  {canvasViewport === "mobile" && (
                    <div className="h-4 shrink-0 bg-black flex items-center justify-center pointer-events-none">
                      <div className="w-32 h-1 bg-white/50 rounded-full" />
                    </div>
                  )}

                  {/* Tablet Home Indicator */}
                  {canvasViewport === "tablet" && (
                    <div className="h-3 shrink-0 bg-black flex items-center justify-center pointer-events-none">
                      <div className="w-40 h-1 bg-white/40 rounded-full" />
                    </div>
                  )}
                </div>

                {/* Laptop Chassis Base Deck */}
                {canvasViewport === "laptop" && (
                  <div className="relative w-[104%] -ml-[2%] h-4 bg-gradient-to-b from-[#334155] via-[#1e293b] to-[#0f172a] rounded-b-xl border-t border-[#475569] shadow-2xl flex items-center justify-center pointer-events-none">
                    <div className="w-24 h-1.5 bg-[#475569] rounded-full shadow-inner -mt-1" />
                  </div>
                )}
                </div>
              </div>
            </div>
          </div>

          {isFullscreenEditor && notice && (
            <div className="fixed bottom-4 left-1/2 -translate-x-1/2 z-50 px-3.5 py-1.5 bg-card/95 backdrop-blur-md border border-emerald-500/40 rounded-xl shadow-xl text-emerald-500 text-xs font-semibold flex items-center gap-2 pointer-events-none">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0" />
              <span>{notice}</span>
            </div>
          )}
        </main>

        {/* ─────────────────────────────────────────────────────────────────────
           RIGHT COLUMN:
             IF editorMode === "manual": Shows Template's Actual Components & Fields
             IF editorMode === "ai": Shows AI Prompt Assistant
        ───────────────────────────────────────────────────────────────────── */}
        <aside
          className={cn(
            "sb-sidebar-right transition-all duration-300",
            rightSidebarCollapsed && !isFullscreenEditor && "sb-sidebar-collapsed",
            isFullscreenEditor && fullscreenInspectorOpen && "sb-drawer-open",
            !isFullscreenEditor && mobilePanel !== "edit" && "sb-mobile-hidden"
          )}
          style={
            isFullscreenEditor && fullscreenInspectorOpen
              ? { top: `${stageSize.top}px`, maxHeight: `calc(100dvh - ${stageSize.top + 12}px)` }
              : undefined
          }
        >
          {isFullscreenEditor && (
            <div className="px-3.5 py-2 border-b border-border/60 bg-muted/40 flex items-center justify-between gap-2 shrink-0 select-none">
              <span className="text-[11px] font-extrabold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                <PanelRight className="w-3.5 h-3.5 text-primary" />
                <span>
                  {editorMode === "assets"
                    ? "Photos & Media"
                    : editorMode === "ai"
                    ? "AI Code Edit"
                    : "Full Screen Inspector"}
                </span>
              </span>
              <button
                type="button"
                onClick={() => setFullscreenInspectorOpen(false)}
                className="p-1 rounded-lg hover:bg-muted text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
                title="Close Inspector Drawer (Esc)"
                aria-label="Close Inspector Drawer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          )}
          <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
          {editorMode === "manual" ? (
            /* MANUAL EDIT PANEL: Template-Accurate Component Fields */
            <div className="flex flex-col h-full overflow-hidden">
              {/* Panel Header */}
              <div className="p-3.5 border-b border-border/50 bg-card/60 flex-shrink-0 select-none space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-extrabold text-sm text-foreground flex items-center gap-1.5 min-w-0">
                    <Sliders className="w-4 h-4 text-pink-500 shrink-0" />
                    <span className="font-extrabold truncate" title={currentSection.name}>{currentSection.name}</span>
                  </h3>
                  {!isFullscreenEditor && (
                    <button
                      type="button"
                      onClick={() => setRightSidebarCollapsed(true)}
                      className="hidden lg:flex p-1 rounded-md hover:bg-muted text-muted-foreground hover:text-foreground transition-colors cursor-pointer shrink-0"
                      title="Collapse Editor Sidebar"
                    >
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <button
                    type="button"
                    onClick={() => handleSaveSingleSection(currentSection.id)}
                    disabled={savingManual}
                    className="py-1 px-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs flex items-center gap-1.5 shadow-sm cursor-pointer transition-all disabled:opacity-50 whitespace-nowrap"
                    title={`Save only ${currentSection.name} section`}
                  >
                    <Check className="w-3.5 h-3.5 shrink-0" />
                    <span>Save Section</span>
                  </button>
                  <span className={cn(
                    "text-[10px] font-bold px-2 py-0.5 rounded-full transition-all flex items-center gap-1 whitespace-nowrap",
                    previewAccessError
                      ? "bg-rose-500/15 text-rose-600"
                      : !liveServerUrl
                        ? "bg-muted text-muted-foreground"
                        : hasUnfinalizedChanges
                          ? "bg-amber-500/15 text-amber-600"
                          : lastEditedFieldKey
                            ? "bg-emerald-500/25 text-emerald-700 ring-1 ring-emerald-500/40"
                            : "bg-emerald-500/15 text-emerald-600"
                  )}>
                    <span className={cn(
                      "w-1.5 h-1.5 rounded-full shrink-0",
                      previewAccessError
                        ? "bg-rose-500"
                        : !liveServerUrl
                          ? "bg-muted-foreground"
                          : hasUnfinalizedChanges
                            ? "bg-amber-500 animate-pulse"
                            : "bg-emerald-500 animate-pulse"
                    )} />
                    <span>
                      {previewAccessError
                        ? "Preview Unavailable"
                        : !liveServerUrl
                          ? "Loading Preview..."
                          : hasUnfinalizedChanges
                            ? "Unsaved Live Edits"
                            : lastEditedFieldKey
                              ? "Synced to Draft"
                              : "Preview Ready"}
                    </span>
                  </span>
                </div>
                <p className="text-[11px] text-muted-foreground leading-normal">
                  Click any field to edit. Use backspace &amp; typing to update live.
                </p>
              </div>

              {/* Status & Quick Action Banner */}
              {hasUnfinalizedChanges && (
                <div className="p-3 bg-amber-500/10 border-b border-amber-500/20 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <AlertCircle className="w-4 h-4 text-amber-400 shrink-0" />
                    <div>
                      <p className="text-[11px] font-bold text-amber-400 leading-tight">Testing Live Edits</p>
                      <p className="text-[10px] text-muted-foreground truncate">Verify in preview before finalizing</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => handleFinalizeChanges(false)}
                      disabled={savingManual || savingWithAi}
                      className="py-1 px-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[10px] flex items-center gap-1 shadow cursor-pointer transition-all disabled:opacity-50"
                      title="Fast direct save: Saves your edits directly into HTML/CSS files without invoking AI"
                    >
                      <Check className="w-3 h-3" />
                      <span>{savingManual ? "Saving..." : "Save"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleFinalizeChanges(true)}
                      disabled={savingManual || savingWithAi}
                      className="py-1 px-2 rounded-lg bg-gradient-to-r from-[#f94406] to-[#ff6b2b] hover:opacity-95 text-white font-bold text-[10px] flex items-center gap-1 shadow cursor-pointer border border-[#f94406]/30 transition-all disabled:opacity-50"
                      title="Deep Synthesis Save: Scans and verifies the entire codebase"
                    >
                      <Sparkles className={`w-3 h-3 text-amber-300 ${savingWithAi ? "animate-spin" : ""}`} />
                      <span>{savingWithAi ? "Synthesizing..." : "Deep Save"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={handleRevokeChanges}
                      disabled={isRevoking || savingManual || savingWithAi}
                      className="py-1 px-2 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 text-rose-400 border border-rose-500/30 font-bold text-[10px] flex items-center gap-1 cursor-pointer transition-all disabled:opacity-50"
                      title="Revoke all changes and revert back to original state"
                    >
                      <RotateCcw className="w-3 h-3" />
                      <span>Revoke</span>
                    </button>
                  </div>
                </div>
              )}

              {/* Editable Component Fields with Template-Accurate Names */}
              <div className="sb-right-content-body space-y-4 flex-1 overflow-y-auto p-4 pb-28">
                <CanvasInspector
                  templateId={customDraftId || activeTemplateId}
                  token={authToken}
                  activePage={activePage}
                  viewportMode={canvasViewport}
                  onViewportChange={(nextVp) => setCanvasViewport(nextVp)}
                  initialTokens={designTokens}
                  diagnostics={previewDiagnostics}
                  buildVerified={buildVerified}
                  undoStepCount={undoStepCount}
                  onUndo={handleResetSection}
                  onSaved={async (result, opts = {}) => {
                    const nextId = result?.template_id || customDraftId || activeTemplateId;
                    if (result?.template_id) {
                      setCustomDraftId(result.template_id);
                      savedDraftIdRef.current = result.template_id;
                    }
                    if (result?.saved_changes && !opts?.fromUndo) {
                      editHistoryRef.current = [
                        ...editHistoryRef.current.slice(-49),
                        {
                          kind: "backend_revision",
                          templateId: nextId,
                          page: activePage,
                          sectionId: currentSection?.id,
                          sectionName: opts?.label || currentSection?.name || "Canvas edit",
                        },
                      ];
                      setUndoStepCount(editHistoryRef.current.length);
                    }
                    if (result?.tokens) setDesignTokens(result.tokens);
                    if (Array.isArray(result?.diagnostics)) setPreviewDiagnostics(result.diagnostics);
                    setBuildVerified(Boolean(result?.build_verified));
                    if (!opts?.keepIframe) setIframeKey((key) => key + 1);
                    if (nextId && nextId !== "default" && activePage && !String(activePage).startsWith("#")) {
                      try {
                        const effTok = authToken || useAuthStore.getState()?.token;
                        const savedExt = await api.get(`/preview/live/${nextId}/extracted-data?page=${encodeURIComponent(activePage)}`, effTok);
                        if (savedExt?.status === "success" && savedExt.sections) {
                          setSectionProps((prev) => ({ ...prev, ...savedExt.sections }));
                          initialSectionPropsRef.current = JSON.parse(JSON.stringify(savedExt.sections));
                          if (savedExt.brand) setBrand((prev) => ({ ...prev, ...savedExt.brand }));
                          if (savedExt.tokens) setDesignTokens(savedExt.tokens);
                          if (Array.isArray(savedExt.diagnostics)) setPreviewDiagnostics(savedExt.diagnostics);
                        }
                      } catch (_) {}
                    }
                  }}
                  onSelectSection={(id) => {
                    const clean = String(id || "").toLowerCase();
                    const matched =
                      sections.find((section) => String(section.id).toLowerCase() === clean) ||
                      sections.find((section) => clean === "header" && String(section.id).toLowerCase() === "navbar") ||
                      sections.find((section) => String(section.id).toLowerCase().includes(clean) || clean.includes(String(section.id).toLowerCase()));
                    if (matched) setSelectedSectionId(matched.id);
                  }}
                  onOpenPhotos={(clickedNode) => {
                    setSelectedPhotoNode(
                      clickedNode && typeof clickedNode === "object"
                        ? { src: clickedNode.src || "", alt: clickedNode.alt || "", node_id: clickedNode.node_id || "", file: clickedNode.file || "" }
                        : null
                    );
                    setAssetFilter("all");
                    setEditorMode("assets");
                    if (isFullscreenEditor) setFullscreenInspectorOpen(true);
                    if (!loadingAssets) fetchProjectAssets();
                  }}
                  onDebug={(diagMsg) => handleRunAIDebugger(diagMsg)}
                  onPlanAiFix={(diagMsg) => {
                    setAiInput(`Fix this compile/preview issue cleanly across the project: ${diagMsg}`);
                    setEditorMode("ai");
                    if (isFullscreenEditor) setFullscreenInspectorOpen(true);
                  }}
                />
                {renderFriendlyFields(
                  currentSection.id,
                  currentProps,
                  handleFieldChange,
                  effectiveTemplateId,
                  handleApplyThemeColorToProject,
                  handleRemoveCard,
                  removedCards.filter((c) => !c.section_id || String(c.section_id).toLowerCase() === String(currentSection.id).toLowerCase()),
                  handleRestoreCard,
                  restoringItemId
                )}

                <SectionTagClassInspector
                  sectionId={currentSection.id}
                  tagElements={currentProps.tagElements}
                  onUpdateTagElements={(updated, liveEvent) => {
                    handleFieldChange("tagElements", updated);
                    if (liveEvent) {
                      dispatchLiveContentUpdate(currentSection.id, liveEvent.key, liveEvent.value);
                    }
                  }}
                />

                {/* Row Actions */}
                <div className="pt-4 border-t border-border/50 space-y-2">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleSaveSingleSection(currentSection.id)}
                      disabled={savingManual}
                      className="flex-1 py-2 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold flex items-center justify-center gap-1.5 transition-all shadow-sm cursor-pointer disabled:opacity-50"
                      title={`Save ${currentSection.name} section to project`}
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>Save This Section</span>
                    </button>
                    <button
                      type="button"
                      onClick={(e) => handleEraseSectionContent(currentSection.id, e)}
                      className="py-2 px-3 rounded-xl bg-muted/50 hover:bg-amber-500/15 text-amber-400 border border-border text-xs font-bold flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
                    >
                      <Eraser className="w-3.5 h-3.5" />
                      <span>Clear Text</span>
                    </button>
                    <button
                      type="button"
                      onClick={(e) => handleDeleteSection(currentSection.id, e)}
                      className="py-2 px-3 rounded-xl bg-muted/50 hover:bg-rose-500/15 text-rose-400 border border-border text-xs font-bold flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>Delete</span>
                    </button>
                  </div>

                  {/* Post-Save actions: Add to Cart + Go to Dashboard */}
                  {showSaveSuccess && templateData && (
                    <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 space-y-2">
                      <p className="text-[11px] text-emerald-400 font-semibold text-center">
                        ✅ Customization saved! Ready to purchase?
                      </p>
                      <button
                        type="button"
                        onClick={handleAddToCart}
                        disabled={addedToCart || isInCart?.(activeTemplateId)}
                        className="w-full py-2 px-3 rounded-xl bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/40 text-emerald-700 text-xs font-bold flex items-center justify-center gap-2 transition-all disabled:opacity-60 cursor-pointer"
                      >
                        <ShoppingCart className="w-3.5 h-3.5" />
                        {addedToCart || isInCart?.(activeTemplateId) ? "In Cart ✓" : "Add to Cart"}
                      </button>
                      <button
                        type="button"
                        onClick={handleBuyNow}
                        className="w-full py-2 px-3 rounded-xl bg-gradient-to-r from-amber-500 to-orange-500 hover:from-amber-600 hover:to-orange-600 text-white text-xs font-bold flex items-center justify-center gap-2 transition-all shadow-lg shadow-amber-500/20 cursor-pointer"
                      >
                        <ShoppingBag className="w-3.5 h-3.5" />
                        Buy Now — Go to Checkout
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          try {
                            queryClient.invalidateQueries({ queryKey: ["seller-templates"] });
                            queryClient.invalidateQueries({ queryKey: ["my-templates"] });
                            queryClient.invalidateQueries({ queryKey: ["templates"] });
                          } catch (_) {}
                          navigate("/dashboard?tab=customized-files");
                        }}
                        className="w-full py-2 px-3 rounded-xl border border-border bg-muted/40 hover:bg-muted/70 text-muted-foreground text-xs font-semibold flex items-center justify-center gap-2 transition-all cursor-pointer"
                      >
                        <ArrowUpRight className="w-3.5 h-3.5" />
                        View My Dashboard
                      </button>
                    </div>
                  )}
                </div>
              </div>

              {/* DOCKED STICKY BOTTOM ACTION BAR (Always visible at all times!) */}
              <div className="p-3 bg-card/95 backdrop-blur-md border-t border-border/60 shrink-0 z-20 space-y-1.5">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleSaveAllSections}
                    disabled={savingManual}
                    className="flex-1 py-2.5 px-3 rounded-xl bg-gradient-to-r from-[#f94406] to-[#ff6b2b] hover:opacity-95 text-white font-bold text-xs shadow-lg shadow-emerald-500/25 flex items-center justify-center gap-1.5 transition-all cursor-pointer disabled:opacity-50"
                    title="Save and permanently finalize all sections across the entire website at once"
                  >
                    <Zap className="w-4 h-4 text-white fill-white" />
                    <span>{savingManual ? "Saving All Sections..." : "Save All Sections at Once"}</span>
                  </button>

                  <button
                    type="button"
                    onClick={handleRevokeChanges}
                    disabled={isRevoking || !hasUnfinalizedChanges}
                    className="py-2.5 px-3 rounded-xl border border-rose-500/35 bg-rose-500/10 hover:bg-rose-500/20 text-rose-600 disabled:text-zinc-500 disabled:border-zinc-300 disabled:bg-zinc-100 font-bold text-xs flex items-center justify-center gap-1.5 transition-all cursor-pointer disabled:cursor-not-allowed"
                    title="Revoke all changes and revert back to original state"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    <span>Revoke</span>
                  </button>
                </div>
              </div>
            </div>
          ) : editorMode === "assets" ? (
            /* REPLACE PHOTOS & MEDIA PANEL */
            <div className="flex flex-col h-full overflow-hidden">
              <div className="p-3.5 border-b border-border/50 bg-card/60 flex-shrink-0 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedPhotoNode(null);
                      setEditorMode("manual");
                    }}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-pink-500/15 hover:bg-pink-500/25 text-pink-400 border border-pink-500/30 text-xs font-bold transition-all shadow-sm cursor-pointer group"
                    title="Return to Section Content Editor"
                  >
                    <ArrowLeft className="w-3.5 h-3.5 group-hover:-translate-x-0.5 transition-transform" />
                    <span>Back to Content Editor</span>
                  </button>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {missingAssetCount > 0 && (
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-600 border border-amber-500/35">
                        {missingAssetCount} Needs Upload
                      </span>
                    )}
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-600">
                      {projectAssets.length} {projectAssets.length === 1 ? "Image" : "Images"}
                    </span>
                  </div>
                </div>
                <div className="flex items-center gap-1.5 pt-0.5">
                  <Image className="w-4 h-4 text-emerald-400 shrink-0" />
                  <span className="font-extrabold text-xs text-foreground">Replace Photos &amp; Media</span>
                </div>
                <p className="text-[11px] text-muted-foreground leading-tight">
                  Existing photos load right away below. Missing or empty <code className="font-mono text-[10px]">&lt;img&gt;</code> slots show an upload box so you can fill them directly.
                </p>
                {missingAssetCount > 0 && (
                  <div className="flex items-center gap-1.5 pt-1">
                    <button
                      type="button"
                      onClick={() => setAssetFilter("all")}
                      className={cn(
                        "px-2.5 py-1 rounded-lg text-[10px] font-bold border transition-all cursor-pointer",
                        assetFilter === "all"
                          ? "bg-emerald-500/15 text-emerald-600 border-emerald-500/40"
                          : "bg-card/60 text-muted-foreground border-border hover:text-foreground"
                      )}
                    >
                      All ({projectAssets.length})
                    </button>
                    <button
                      type="button"
                      onClick={() => setAssetFilter("missing")}
                      className={cn(
                        "px-2.5 py-1 rounded-lg text-[10px] font-bold border transition-all cursor-pointer",
                        assetFilter === "missing"
                          ? "bg-amber-500/20 text-amber-600 border-amber-500/40"
                          : "bg-card/60 text-muted-foreground border-border hover:text-amber-600"
                      )}
                    >
                      Needs Upload ({missingAssetCount})
                    </button>
                  </div>
                )}
              </div>

              {hasUnfinalizedChanges && (
                <div className="p-3 bg-amber-500/10 border-b border-amber-500/20 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <AlertCircle className="w-4 h-4 text-amber-400 shrink-0" />
                    <span className="text-[11px] font-bold text-amber-400 truncate">Testing Photo Replacements</span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => handleFinalizeChanges(false)}
                      disabled={savingManual || savingWithAi}
                      className="py-1 px-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[10px] flex items-center gap-1 shadow cursor-pointer transition-all disabled:opacity-50"
                      title="Save photo changes"
                    >
                      <Check className="w-3 h-3" />
                      <span>{savingManual ? "Saving..." : "Save"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={handleRevokeChanges}
                      disabled={isRevoking || savingManual || savingWithAi}
                      className="py-1 px-2 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 text-rose-400 border border-rose-500/30 font-bold text-[10px] flex items-center gap-1 cursor-pointer transition-all disabled:opacity-50"
                    >
                      <RotateCcw className="w-3 h-3" />
                      <span>Revoke</span>
                    </button>
                  </div>
                </div>
              )}

              <div className="sb-right-content-body space-y-3 flex-1 overflow-y-auto p-4">
                {selectedPhotoNode && (
                  <div className="p-2.5 rounded-xl border border-emerald-500/40 bg-emerald-500/10 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-[11px] font-bold text-emerald-500 truncate">
                        Selected from Canvas{selectedPhotoNode.alt ? `: ${selectedPhotoNode.alt}` : ""}
                      </p>
                      {selectedPhotoNode.src && (
                        <p className="text-[10px] font-mono text-muted-foreground truncate">{selectedPhotoNode.src}</p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => setSelectedPhotoNode(null)}
                      className="px-2 py-0.5 rounded-md border border-border bg-background text-[10px] font-semibold hover:bg-muted cursor-pointer shrink-0"
                    >
                      Clear
                    </button>
                  </div>
                )}
                {loadingAssets && projectAssets.length === 0 ? (
                  <div className="flex items-center justify-center p-8 text-xs text-muted-foreground gap-2">
                    <RefreshCw className="w-4 h-4 animate-spin text-emerald-400" />
                    <span>Scanning project images...</span>
                  </div>
                ) : projectAssets.length === 0 ? (
                  <div className="text-center p-6 text-xs text-muted-foreground border border-dashed border-border rounded-xl">
                    <Image className="w-8 h-8 text-muted-foreground/50 mx-auto mb-2" />
                    <p className="font-semibold text-foreground">No media assets found</p>
                    <p className="text-[11px] mt-1">No local images or &lt;img&gt; slots were detected in this template.</p>
                  </div>
                ) : displayedProjectAssets.length === 0 ? (
                  <div className="text-center p-6 text-xs text-muted-foreground border border-dashed border-border rounded-xl">
                    <CheckCircle2 className="w-7 h-7 text-emerald-500 mx-auto mb-2" />
                    <p className="font-semibold text-foreground">All image slots are filled</p>
                    <button
                      type="button"
                      onClick={() => setAssetFilter("all")}
                      className="mt-2 px-3 py-1 rounded-lg bg-muted hover:bg-muted/80 text-foreground font-semibold text-[11px] cursor-pointer"
                    >
                      Show All Images ({projectAssets.length})
                    </button>
                  </div>
                ) : (
                  displayedProjectAssets.map((asset, idx) => {
                    const isBroken = brokenPreviewPaths.has(asset.rel_path);
                    const isPlaceholderSlot = Boolean(asset.is_placeholder);
                    const rawPreviewUrl = typeof asset.preview_url === "string" ? asset.preview_url.trim() : "";
                    const resolvedPreviewSrc = rawPreviewUrl
                      ? (/^https?:\/\//i.test(rawPreviewUrl)
                          ? rawPreviewUrl
                          : resolvePreviewAccessUrl(rawPreviewUrl))
                      : previewAccessBase && !asset.is_missing && !asset.is_placeholder
                        ? `${previewAccessBase}${String(asset.rel_path || "").replace(/^\/+/, "")}?t=${asset.timestamp || assetTimestamp}`
                        : "";
                    const needsUpload = Boolean(asset.is_missing || asset.is_placeholder || isBroken || !resolvedPreviewSrc);
                    const imgLoadKey = `${asset.rel_path}|${resolvedPreviewSrc}`;
                    const isImgLoaded = loadedPreviewKeys.has(imgLoadKey);
                    const isLogoAsset = /logo/i.test(String(asset.role || asset.filename || ""));
                    const isTargetMatch = Boolean(selectedPhotoNode && doesAssetMatchPhotoTarget(asset, selectedPhotoNode));

                    return (
                      <div
                        key={`${asset.rel_path}-${asset.found_in || ""}-${asset.element_id || idx}`}
                        className={cn(
                          "p-3 rounded-xl border transition-all space-y-2",
                          isTargetMatch
                            ? "border-emerald-500 bg-emerald-500/10 ring-2 ring-emerald-500/35"
                            : needsUpload
                            ? "border-dashed border-amber-500/60 bg-amber-500/5 hover:border-amber-500"
                            : "border-border/70 bg-card/50 hover:border-emerald-500/40"
                        )}
                      >
                        {isTargetMatch && (
                          <div className="flex items-center justify-between text-[10px] font-bold text-emerald-500">
                            <span>Selected Image on Canvas</span>
                            <button
                              type="button"
                              onClick={() => handleTriggerReplaceAsset(asset)}
                              disabled={replacingAssetPath === asset.rel_path}
                              className="underline cursor-pointer"
                            >
                              Choose file now
                            </button>
                          </div>
                        )}
                        <div className="flex items-center gap-3">
                          {needsUpload ? (
                            <button
                              type="button"
                              onClick={() => handleTriggerReplaceAsset(asset)}
                              disabled={replacingAssetPath === asset.rel_path || restoringAssetPath === asset.rel_path}
                              className="w-14 h-14 rounded-lg border-2 border-dashed border-amber-500/60 bg-amber-500/10 hover:bg-amber-500/20 flex flex-col items-center justify-center gap-0.5 text-amber-600 shrink-0 cursor-pointer transition-all disabled:opacity-50"
                              title="Click to upload an image for this slot"
                            >
                              <UploadCloud className="w-4 h-4" />
                              <span className="text-[9px] font-bold leading-none">Upload</span>
                            </button>
                          ) : (
                            <div className="w-14 h-14 rounded-lg overflow-hidden bg-[#f7f7f5] border border-zinc-200 flex items-center justify-center shrink-0 relative">
                              {!isImgLoaded && (
                                <RefreshCw className="w-4 h-4 animate-spin text-muted-foreground/60 absolute pointer-events-none" />
                              )}
                              <img
                                key={imgLoadKey}
                                src={resolvedPreviewSrc}
                                alt={asset.alt || asset.filename}
                                className={cn(
                                  "w-full h-full transition-opacity duration-200",
                                  isLogoAsset ? "object-contain p-1" : "object-cover",
                                  isImgLoaded ? "opacity-100" : "opacity-0"
                                )}
                                onLoad={(e) => {
                                  if (!e.currentTarget.naturalWidth) {
                                    setBrokenPreviewPaths((prev) => {
                                      if (prev.has(asset.rel_path)) return prev;
                                      const next = new Set(prev);
                                      next.add(asset.rel_path);
                                      return next;
                                    });
                                    return;
                                  }
                                  setLoadedPreviewKeys((prev) => {
                                    if (prev.has(imgLoadKey)) return prev;
                                    const next = new Set(prev);
                                    next.add(imgLoadKey);
                                    return next;
                                  });
                                }}
                                onError={() => {
                                  setBrokenPreviewPaths((prev) => {
                                    if (prev.has(asset.rel_path)) return prev;
                                    const next = new Set(prev);
                                    next.add(asset.rel_path);
                                    return next;
                                  });
                                }}
                              />
                            </div>
                          )}
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-1.5">
                              <p className="text-xs font-bold text-foreground truncate">{asset.filename}</p>
                              <span
                                className={cn(
                                  "text-[9px] font-extrabold px-1.5 py-0.5 rounded-full shrink-0 border",
                                  isPlaceholderSlot
                                    ? "bg-violet-500/15 text-violet-600 border-violet-500/35"
                                    : needsUpload
                                      ? "bg-amber-500/15 text-amber-600 border-amber-500/35"
                                      : asset.is_external
                                        ? "bg-sky-500/15 text-sky-600 border-sky-500/35"
                                        : "bg-emerald-500/15 text-emerald-600 border-emerald-500/30"
                                )}
                              >
                                {isPlaceholderSlot ? "Empty Slot" : needsUpload ? "Missing File" : asset.is_external ? "External URL" : "Ready"}
                              </span>
                            </div>
                            <p className="text-[10px] text-muted-foreground truncate font-mono">
                              {asset.found_in ? `${asset.rel_path} · ${asset.found_in}` : asset.rel_path}
                            </p>
                            {needsUpload && (
                              <p className="text-[10px] text-amber-600/95 leading-snug mt-0.5">
                                {isPlaceholderSlot
                                  ? `Empty <img> slot${asset.element_id ? ` (#${asset.element_id})` : ""} — upload an image to display here.`
                                  : `Referenced as "${asset.code_ref || asset.rel_path}" — file not found. Upload an image to fix.`}
                              </p>
                            )}
                            <div className="flex items-center gap-2 mt-1 text-[10px] text-muted-foreground">
                              {asset.width && asset.height && <span>{asset.width} × {asset.height}</span>}
                              {asset.alt && <span className="truncate max-w-[140px]" title={asset.alt}>alt: {asset.alt}</span>}
                              <span className="capitalize px-1.5 py-0.2 rounded bg-muted text-muted-foreground font-semibold shrink-0">{asset.role || "Image"}</span>
                            </div>
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleTriggerReplaceAsset(asset)}
                            disabled={replacingAssetPath === asset.rel_path || restoringAssetPath === asset.rel_path}
                            className={cn(
                              "flex-1 py-1.5 px-3 rounded-lg border text-xs font-bold flex items-center justify-center gap-1.5 transition-all cursor-pointer disabled:opacity-50",
                              needsUpload
                                ? "border-amber-500/50 bg-amber-500/15 hover:bg-amber-500/25 text-amber-700"
                                : "border-emerald-500/40 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-500"
                            )}
                          >
                            {replacingAssetPath === asset.rel_path ? (
                              <>
                                <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                                <span>Uploading...</span>
                              </>
                            ) : (
                              <>
                                <Upload className="w-3.5 h-3.5" />
                                <span>{needsUpload ? "Upload Image" : "Replace This Photo"}</span>
                              </>
                            )}
                          </button>

                          {(asset.has_backup || replacedAssetPaths.has(asset.rel_path)) && (
                            <button
                              type="button"
                              onClick={() => handleRestoreAsset(asset)}
                              disabled={restoringAssetPath === asset.rel_path || replacingAssetPath === asset.rel_path}
                              className="py-1.5 px-3 rounded-lg border border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 text-amber-500 text-xs font-bold flex items-center justify-center gap-1.5 transition-all cursor-pointer shrink-0 disabled:opacity-50"
                              title="Return photo back to original template state"
                            >
                              {restoringAssetPath === asset.rel_path ? (
                                <>
                                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                                  <span>Returning...</span>
                                </>
                              ) : (
                                <>
                                  <RotateCcw className="w-3.5 h-3.5" />
                                  <span>Return</span>
                                </>
                              )}
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })
                )}

                <div className="pt-4 border-t border-border/50 space-y-2">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={handleFinalizeChanges}
                      disabled={savingManual || !hasUnfinalizedChanges}
                      className="flex-1 py-2.5 px-4 rounded-xl bg-gradient-to-r from-[#f94406] to-[#ff6b2b] hover:opacity-95 text-white font-bold text-xs shadow-lg shadow-emerald-500/20 flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-40"
                    >
                      <Check className="w-4 h-4" />
                      <span>Save &amp; Finalize Photos</span>
                    </button>
                    <button
                      type="button"
                      onClick={handleRevokeChanges}
                      disabled={isRevoking || !hasUnfinalizedChanges}
                      className="py-2.5 px-3 rounded-xl border border-rose-500/30 bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 font-bold text-xs flex items-center justify-center gap-1.5 transition-all cursor-pointer disabled:opacity-40"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                      <span>Revoke</span>
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedPhotoNode(null);
                      setEditorMode("manual");
                    }}
                    className="w-full py-2.5 px-3 rounded-xl border border-border bg-muted/40 hover:bg-muted/70 text-muted-foreground hover:text-foreground text-xs font-semibold flex items-center justify-center gap-1.5 transition-all cursor-pointer"
                  >
                    <ArrowLeft className="w-3.5 h-3.5" />
                    <span>Back to Content Editor</span>
                  </button>
                </div>
              </div>
            </div>
          ) : (
            /* AI EDIT PANEL: Full-Height Prompt Assistant with Bottom Message Sender */
            <div className="flex flex-col h-full overflow-hidden bg-card/40">
              {/* Header */}
              <div className="p-3.5 border-b border-border/50 bg-card/70 flex-shrink-0 space-y-2 select-none">
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => setEditorMode("manual")}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-pink-500/10 hover:bg-pink-500/20 text-pink-400 border border-pink-500/25 text-xs font-bold transition-all shadow-sm cursor-pointer group"
                    title="Return to Section Content Editor"
                  >
                    <ArrowLeft className="w-3.5 h-3.5 group-hover:-translate-x-0.5 transition-transform" />
                    <span>Content Editor</span>
                  </button>
                  <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#f94406]/15 border border-[#f94406]/25 text-[#f94406] text-[11px] font-bold">
                    <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                    <span>Engine Ready</span>
                  </div>
                </div>

                <div className="flex items-center justify-between pt-0.5">
                  <div className="flex items-center gap-1.5">
                    <div className="w-6 h-6 rounded-lg bg-[#f94406]/20 border border-[#f94406]/30 flex items-center justify-center text-[#f94406]">
                      <Sparkles className="w-3.5 h-3.5" />
                    </div>
                    <h3 className="font-extrabold text-xs text-foreground tracking-tight">Smart Prompt Assistant</h3>
                  </div>
                  {aiHistory.length > 1 && (
                    <button
                      type="button"
                      onClick={() => {
                        setAiHistory([
                          {
                            id: "init",
                            role: "assistant",
                            text: "Hello! Tell me any changes you'd like to make, and I will plan across your pages first before editing your template code.",
                            timestamp: "Just now"
                          }
                        ]);
                        setAiPhase("idle");
                      }}
                      className="text-[10px] text-muted-foreground hover:text-foreground font-semibold px-2 py-0.5 rounded hover:bg-muted/50 transition-colors cursor-pointer"
                      title="Clear chat history"
                    >
                      Clear Chat
                    </button>
                  )}
                </div>
                <div className="flex items-center justify-between gap-2 mt-2 pt-2 border-t border-border/50">
                  <div className="flex items-center gap-1 bg-muted/40 p-0.5 rounded-lg border border-border/60">
                    <button
                      type="button"
                      onClick={() => setAiScope("auto")}
                      className={cn(
                        "px-2 py-0.5 rounded-md text-[10px] font-bold transition-all cursor-pointer",
                        aiScope === "auto"
                          ? "bg-[#f94406] text-white shadow-sm"
                          : "text-muted-foreground hover:text-foreground"
                      )}
                      title="Smart scope: targets the specific page named in your prompt, or all pages for site-wide requests"
                    >
                      Smart
                    </button>
                    <button
                      type="button"
                      onClick={() => setAiScope("current_page")}
                      className={cn(
                        "px-2 py-0.5 rounded-md text-[10px] font-bold transition-all cursor-pointer",
                        aiScope === "current_page"
                          ? "bg-[#f94406] text-white shadow-sm"
                          : "text-muted-foreground hover:text-foreground"
                      )}
                      title="Limit AI edits to the active page and its linked CSS"
                    >
                      Current
                    </button>
                    <button
                      type="button"
                      onClick={() => setAiScope("all_pages")}
                      className={cn(
                        "px-2 py-0.5 rounded-md text-[10px] font-bold transition-all cursor-pointer",
                        aiScope === "all_pages"
                          ? "bg-[#f94406] text-white shadow-sm"
                          : "text-muted-foreground hover:text-foreground"
                      )}
                      title="Plan and apply AI edits across all pages in this template"
                    >
                      All{pages?.length > 1 ? ` (${pages.length})` : ""}
                    </button>
                  </div>
                  <span className="text-[9px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-muted/60 text-muted-foreground">
                    {aiPhase === "planning"
                      ? "1. Planning..."
                      : aiPhase === "planned"
                        ? "Plan Ready"
                        : aiPhase === "editing"
                          ? "2. Editing..."
                          : "Plan → Edit"}
                  </span>
                </div>
              </div>

              {/* Status / Unfinalized Changes Bar */}
              {hasUnfinalizedChanges && (
                <div className="p-2.5 px-3.5 bg-amber-500/10 border-b border-amber-500/20 flex items-center justify-between gap-2 flex-shrink-0 animate-in fade-in">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <AlertCircle className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                    <span className="text-[11px] font-bold text-amber-400 truncate">Testing Synthesis Changes</span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => handleFinalizeChanges(false)}
                      disabled={savingManual || savingWithAi}
                      className="py-1 px-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[10px] flex items-center gap-1 shadow cursor-pointer transition-all disabled:opacity-50"
                      title="Fast direct save: Saves your edits directly into files instantly"
                    >
                      <Check className="w-3 h-3" />
                      <span>{savingManual ? "Saving..." : "Save"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleFinalizeChanges(true)}
                      disabled={savingManual || savingWithAi}
                      className="py-1 px-2.5 rounded-lg bg-gradient-to-r from-[#f94406] to-[#ff6b2b] hover:opacity-95 text-white font-bold text-[10px] flex items-center gap-1 shadow cursor-pointer border border-[#f94406]/30 transition-all disabled:opacity-50"
                      title="Deep Synthesis Save: Scans and verifies the entire codebase"
                    >
                      <Sparkles className={`w-3 h-3 text-amber-300 ${savingWithAi ? "animate-spin" : ""}`} />
                      <span>{savingWithAi ? "Synthesizing..." : "Deep Save"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={handleRevokeChanges}
                      disabled={isRevoking || savingManual || savingWithAi}
                      className="py-1 px-2 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 text-rose-400 border border-rose-500/30 font-bold text-[10px] flex items-center gap-1 cursor-pointer transition-all disabled:opacity-50"
                      title="Revert back to original code"
                    >
                      <RotateCcw className="w-3 h-3" />
                      <span>Revoke</span>
                    </button>
                  </div>
                </div>
              )}

              {/* Middle Chat Area: Full-Height Scrollable Conversation Stream */}
              <div className="flex-1 overflow-y-auto p-3.5 space-y-3.5 min-h-0">
                {aiHistory.map((item) => (
                  item.id === "init" ? (
                    <div key={item.id} className="p-3.5 rounded-2xl bg-card/80 border border-border/80 text-foreground space-y-3 shadow-sm">
                      <div className="flex items-center gap-2">
                        <div className="w-6 h-6 rounded-lg bg-[#f94406] flex items-center justify-center text-white shadow-sm shrink-0">
                          <Bot className="w-3.5 h-3.5" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="text-xs font-bold text-foreground">Smart Code Assistant</div>
                          <div className="text-[10px] text-muted-foreground">Ready to edit template live in canvas</div>
                        </div>
                      </div>
                      <p className="text-xs text-muted-foreground leading-relaxed">
                        Describe any changes in natural language. I will modify the template source code and update the center preview in real time.
                      </p>
                      <div className="space-y-1.5 pt-1 border-t border-border/40">
                        <span className="text-[10px] font-bold uppercase text-muted-foreground/80 block">Quick Suggestions:</span>
                        <div className="flex flex-col gap-1">
                          {[
                            "Change color theme to royal dark red",
                            "Change headline to Jordan Cole",
                            "Make background dark and buttons rounded",
                            "Add 3 new feature cards"
                          ].map((suggestion, sIdx) => (
                            <button
                              key={sIdx}
                              type="button"
                              onClick={() => {
                                setAiInput(suggestion);
                              }}
                              className="text-left text-[11px] px-2.5 py-1.5 rounded-lg bg-muted/40 hover:bg-[#f94406]/15 hover:text-[#f94406] border border-border/60 hover:border-[#f94406]/30 text-foreground transition-all flex items-center gap-1.5 cursor-pointer"
                            >
                              <Sparkles className="w-2.5 h-2.5 text-[#f94406] shrink-0" />
                              <span className="truncate">{suggestion}</span>
                            </button>
                          ))}
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div
                      key={item.id}
                      className={cn(
                        "flex flex-col text-xs leading-relaxed max-w-[90%]",
                        item.role === "assistant"
                          ? "mr-auto items-start"
                          : "ml-auto items-end"
                      )}
                    >
                      <div className="flex items-center gap-1.5 text-[10px] font-bold text-muted-foreground mb-1 px-1">
                        {item.role === "assistant" ? (
                          <>
                            <Sparkles className="w-3 h-3 text-[#f94406]" />
                            <span>Smart Assistant</span>
                          </>
                        ) : (
                          <span>You</span>
                        )}
                        <span className="text-muted-foreground/50 font-normal">• {item.timestamp}</span>
                      </div>

                      <div
                        className={cn(
                          "p-3 rounded-2xl shadow-sm text-xs font-normal whitespace-pre-wrap break-words",
                          item.role === "assistant"
                            ? "bg-muted/70 border border-border/80 text-foreground rounded-tl-xs"
                            : "bg-gradient-to-r from-[#f94406] to-[#ff6b2b] text-white border border-[#f94406]/40 rounded-tr-xs shadow-black/40"
                        )}
                      >
                        {item.type === "plan" ? (
                          <div className="space-y-2.5">
                            <div className="flex items-center justify-between gap-2 flex-wrap">
                              <span className="text-[10px] font-extrabold uppercase tracking-wider px-2 py-0.5 rounded-full bg-[#f94406]/15 text-[#f94406] border border-[#f94406]/30">
                                Phase 1 • {(item.scope === "current_page" || (item.plan?.target_pages?.length === 1)) ? "Single-Page Plan" : "All-Pages Plan"}
                              </span>
                              {typeof item.estimatedCost === "number" && (
                                <span className="text-[10px] font-mono text-muted-foreground">
                                  ~{item.estimatedCost} cr on apply
                                </span>
                              )}
                            </div>
                            <p className="text-xs font-medium text-foreground leading-relaxed">
                              {item.plan?.summary || item.text}
                            </p>
                            {Array.isArray(item.plan?.design_audit) && item.plan.design_audit.length > 0 && (
                              <div className="rounded-lg bg-amber-500/10 border border-amber-500/25 px-2.5 py-1.5 space-y-0.5">
                                <div className="text-[9px] font-bold uppercase tracking-wider text-amber-600 dark:text-amber-400">
                                  Inspected Issues
                                </div>
                                {item.plan.design_audit.slice(0, 4).map((finding, fIdx) => (
                                  <div key={fIdx} className="text-[10px] text-foreground/85 leading-snug">
                                    • {finding}
                                  </div>
                                ))}
                              </div>
                            )}
                            {Array.isArray(item.plan?.target_pages) && item.plan.target_pages.length > 0 && (
                              <div className="flex flex-wrap gap-1">
                                {item.plan.target_pages.map((p, idx) => (
                                  <span
                                    key={idx}
                                    className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-background/80 border border-border text-muted-foreground"
                                  >
                                    {p}
                                  </span>
                                ))}
                              </div>
                            )}
                            {Array.isArray(item.plan?.steps) && item.plan.steps.length > 0 && (
                              <div className="space-y-1.5 pt-1 border-t border-border/50 max-h-48 overflow-y-auto pr-1">
                                {item.plan.steps.map((step, sIdx) => (
                                  <div key={sIdx} className="text-[11px] bg-background/60 border border-border/60 rounded-lg p-2 space-y-1">
                                    <div className="flex items-center justify-between gap-1.5">
                                      <span className="font-mono font-bold text-foreground truncate">{step.file}</span>
                                      <span className="text-[9px] uppercase font-bold px-1.5 py-0.5 rounded bg-muted text-muted-foreground shrink-0">
                                        {step.action || "edit"}
                                      </span>
                                    </div>
                                    {Array.isArray(step.selectors) && step.selectors.length > 0 && (
                                      <div className="flex flex-wrap gap-1">
                                        {step.selectors.slice(0, 5).map((sel, selIdx) => (
                                          <span key={selIdx} className="text-[9px] font-mono px-1 py-0.2 rounded bg-muted/70 text-foreground/80">
                                            {sel}
                                          </span>
                                        ))}
                                      </div>
                                    )}
                                    <div className="text-muted-foreground text-[10px] leading-snug">{step.description}</div>
                                  </div>
                                ))}
                              </div>
                            )}
                            {item.planStatus === "pending" && item.plan?.mentions_shared_layout && (pages?.length || 1) > 1 && (
                              <label className="flex items-center gap-2 text-[11px] text-foreground/90 bg-background/70 border border-border/70 rounded-lg px-2.5 py-1.5 cursor-pointer select-none">
                                <input
                                  type="checkbox"
                                  checked={Boolean(item.plan?.sync_layout_globally)}
                                  onChange={() => togglePlanGlobalLayoutSync(item.id)}
                                  className="accent-[#f94406] rounded cursor-pointer"
                                />
                                <span>Also sync updated navbar &amp; footer across all {pages.length} pages</span>
                              </label>
                            )}
                            <div className="flex items-center gap-2 pt-1">
                              {item.planStatus === "pending" && (
                                <>
                                  <button
                                    type="button"
                                    disabled={isAiProcessing}
                                    onClick={() => executeApprovedPlan(item.id, item)}
                                    className="flex-1 py-1.5 px-2.5 rounded-xl bg-gradient-to-r from-[#f94406] to-[#ff6b2b] hover:opacity-95 text-white font-bold text-[11px] flex items-center justify-center gap-1.5 shadow cursor-pointer transition-all disabled:opacity-50"
                                  >
                                    <Check className="w-3.5 h-3.5" />
                                    <span>
                                      {(item.scope === "current_page" || (item.plan?.target_pages?.length === 1 && !item.plan?.sync_layout_globally))
                                        ? "Approve & Edit Page"
                                        : "Approve & Edit All Pages"}
                                    </span>
                                  </button>
                                  <button
                                    type="button"
                                    disabled={isAiProcessing}
                                    onClick={() => discardPlan(item.id)}
                                    className="py-1.5 px-2.5 rounded-xl bg-background/80 hover:bg-muted text-muted-foreground border border-border text-[11px] font-semibold cursor-pointer transition-all disabled:opacity-50"
                                  >
                                    Discard
                                  </button>
                                </>
                              )}
                              {item.planStatus === "executing" && (
                                <span className="text-[11px] font-bold text-[#f94406] flex items-center gap-1.5">
                                  <RefreshCw className="w-3 h-3 animate-spin" />
                                  Phase 2: Applying multi-page edits...
                                </span>
                              )}
                              {item.planStatus === "executed" && (
                                <span className="text-[11px] font-bold text-emerald-500 flex items-center gap-1">
                                  <Check className="w-3.5 h-3.5" />
                                  Plan executed & synced to live preview
                                </span>
                              )}
                              {item.planStatus === "discarded" && (
                                <span className="text-[11px] font-semibold text-muted-foreground">
                                  Plan discarded (0 credits used)
                                </span>
                              )}
                            </div>
                          </div>
                        ) : (
                          item.text
                        )}
                      </div>
                    </div>
                  )
                ))}

                {/* Automation Refactoring / Thinking Spinner */}
                {isAiProcessing && (
                  <div className="mr-auto items-start max-w-[90%] space-y-1">
                    <div className="flex items-center gap-1.5 text-[10px] font-bold text-[#f94406] px-1">
                      <Sparkles className="w-3 h-3 animate-spin" />
                      <span>{aiPhase === "planning" ? "Phase 1 • Multi-Page Planner" : "Phase 2 • Automation Code Engine"}</span>
                    </div>
                    <div className="p-3 rounded-2xl rounded-tl-xs bg-[#f94406]/10 border border-[#f94406]/30 text-[#f4ecdf] text-xs flex items-center gap-2.5 shadow-sm animate-pulse">
                      <RefreshCw className="w-3.5 h-3.5 animate-spin text-[#f94406] flex-shrink-0" />
                      <div>
                        <div className="font-semibold">
                          {aiPhase === "planning"
                            ? "Analyzing all template pages & drafting plan..."
                            : "Refactoring template code across pages..."}
                        </div>
                        <div className="text-[10px] text-[#f94406]/80">
                          {aiLogs[0] || (aiPhase === "planning" ? "0 credits deducted during planning" : "Updating live preview in center canvas")}
                        </div>
                      </div>
                    </div>
                  </div>
                )}

                <div ref={chatEndRef} />
              </div>

              {/* Bottom Message Sender: Docked at bottom */}
              <div className="p-3 pb-4 border-t border-border/60 bg-card/95 backdrop-blur-md flex-shrink-0 space-y-2">
                <div className="flex items-end gap-2 bg-background/90 border border-border/80 focus-within:border-[#f94406]/80 focus-within:ring-1 focus-within:ring-[#f94406]/30 rounded-2xl p-2 pl-3 shadow-inner transition-all">
                  <textarea
                    rows={1}
                    placeholder="Describe changes to synthesize..."
                    value={aiInput}
                    onChange={(e) => {
                      setAiInput(e.target.value);
                      e.target.style.height = "auto";
                      e.target.style.height = Math.min(e.target.scrollHeight, 80) + "px";
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        executeAiPrompt();
                      }
                    }}
                    disabled={isAiProcessing}
                    className="flex-1 bg-transparent border-0 outline-none resize-none text-xs text-foreground placeholder:text-muted-foreground/60 py-1 min-h-[32px] max-h-[80px] leading-relaxed"
                  />
                  <button
                    type="button"
                    onClick={() => executeAiPrompt()}
                    disabled={!aiInput.trim() || isAiProcessing}
                    className="h-8 w-8 rounded-xl bg-[#f94406] hover:bg-[#f94406] text-white flex items-center justify-center shrink-0 shadow transition-all disabled:opacity-30 disabled:hover:bg-[#f94406] cursor-pointer"
                    title="Send (Enter ↵)"
                  >
                    {isAiProcessing ? (
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Send className="w-3.5 h-3.5" />
                    )}
                  </button>
                </div>
                <div className="flex items-center justify-between text-[10px] text-muted-foreground/75 px-1 font-mono">
                  <span>↵ Send</span>
                  <span>Shift + ↵ New line</span>
                </div>
              </div>
            </div>
          )}
          </div>
        </aside>
      </div>

      {/* Hidden File Input for Image Replacements */}
      <input
        type="file"
        ref={assetFileInputRef}
        onChange={handleAssetFileSelected}
        accept="image/*"
        className="hidden"
      />

      {/* Exit Confirmation Modal: Revoke vs Finalize */}
      {showExitConfirmModal && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4 animate-in fade-in">
          <div className="bg-card border border-border/80 rounded-2xl shadow-2xl max-w-md w-full p-6 space-y-4 animate-in zoom-in-95">
            <div className="w-12 h-12 rounded-2xl bg-amber-500/15 border border-amber-500/30 flex items-center justify-center text-amber-400 mx-auto">
              <AlertCircle className="w-6 h-6" />
            </div>
            <div className="text-center space-y-1">
              <h3 className="font-extrabold text-base text-foreground">Unfinalized Changes Detected</h3>
              <p className="text-xs text-muted-foreground leading-relaxed">
                You have modified elements in the live preview that have not been finalized. Would you like to finalize and save them, or revoke all changes to return to the original state?
              </p>
            </div>

            <div className="space-y-2 pt-2">
              <button
                type="button"
                onClick={handleFinalizeAndExit}
                disabled={savingManual}
                className="w-full py-2.5 px-4 rounded-xl bg-gradient-to-r from-[#f94406] to-[#ff6b2b] hover:opacity-95 text-white font-bold text-xs flex items-center justify-center gap-2 shadow-lg transition-all cursor-pointer"
              >
                <Check className="w-4 h-4" />
                <span>{savingManual ? "Saving..." : "Finalize & Save Changes, Then Exit"}</span>
              </button>

              <button
                type="button"
                onClick={handleRevokeAndExit}
                disabled={isRevoking}
                className="w-full py-2.5 px-4 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 text-rose-400 border border-rose-500/30 font-bold text-xs flex items-center justify-center gap-2 transition-all cursor-pointer"
              >
                <RotateCcw className="w-4 h-4" />
                <span>Revoke All Changes &amp; Exit to Marketplace</span>
              </button>

              <button
                type="button"
                onClick={() => setShowExitConfirmModal(false)}
                className="w-full py-2 px-4 rounded-xl border border-border bg-muted/40 hover:bg-muted text-muted-foreground text-xs font-semibold flex items-center justify-center gap-1 transition-all cursor-pointer"
              >
                <span>Keep Editing</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Multi-Page: Add Subpage Modal */}
      {showAddPageModal && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-card border border-border/80 rounded-2xl shadow-2xl max-w-md w-full p-5 space-y-4 animate-in fade-in zoom-in-95">
            <div className="flex items-center justify-between border-b border-border/40 pb-3">
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-xl bg-[#f94406]/15 border border-[#f94406]/30 flex items-center justify-center text-[#f94406]">
                  <Plus className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="font-bold text-sm text-foreground">Add New Subpage</h3>
                  <p className="text-[11px] text-muted-foreground">Synthesize a new page route into your studio workspace</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowAddPageModal(false)}
                className="p-1 rounded-lg hover:bg-muted text-muted-foreground hover:text-foreground"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {(creatingPage || pageBuildResult) ? (
              <div className="space-y-3 py-1">
                <div className="rounded-xl border border-border/70 bg-muted/30 p-3.5 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-foreground">
                      {pageBuildResult ? "✓ Page Created & Connected" : "Creating Template Page Files..."}
                    </span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#f94406]/10 text-[#f94406] font-semibold">
                      {pageBuildResult ? pageBuildResult.pageId : `${newPageName.trim() || "page"}`}
                    </span>
                  </div>

                  <div className="space-y-2 pt-1">
                    {[
                      { label: "Analyzing existing CSS, fonts, header & footer", idx: 0 },
                      { label: "Synthesizing new page files (AI + fallback models)", idx: 1 },
                      { label: "Connecting navbar, footer & route links", idx: 2 },
                      { label: "Saving ZIP archive & syncing live canvas", idx: 3 },
                    ].map((st) => {
                      const isDone = pageBuildResult ? true : pageBuildStage > st.idx;
                      const isActive = !pageBuildResult && pageBuildStage === st.idx;
                      return (
                        <div key={st.idx} className="flex items-center gap-2.5 text-xs">
                          {isDone ? (
                            <Check className="w-3.5 h-3.5 text-emerald-500 flex-shrink-0" />
                          ) : isActive ? (
                            <RefreshCw className="w-3.5 h-3.5 text-[#f94406] animate-spin flex-shrink-0" />
                          ) : (
                            <div className="w-3.5 h-3.5 rounded-full border border-border/80 flex-shrink-0" />
                          )}
                          <span className={cn(isDone ? "text-foreground font-medium" : isActive ? "text-foreground font-semibold" : "text-muted-foreground")}>
                            {st.label}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {pageBuildResult && (
                  <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 space-y-2 text-xs">
                    <div className="font-semibold text-emerald-600 dark:text-emerald-400">
                      {pageBuildResult.message}
                    </div>
                    <div className="space-y-1 text-[11px] font-mono text-foreground/90">
                      <div>+ Created: <span className="font-bold">{pageBuildResult.createdFile}</span></div>
                      {pageBuildResult.connectedFiles?.length > 0 && (
                        <div>~ Connected: {pageBuildResult.connectedFiles.join(", ")}</div>
                      )}
                    </div>
                  </div>
                )}

                <div className="flex items-center justify-end gap-2 pt-2 border-t border-border/40">
                  {pageBuildResult ? (
                    <button
                      type="button"
                      onClick={() => {
                        setShowAddPageModal(false);
                        setPageBuildResult(null);
                        setNewPageName("");
                        setNewPagePrompt("");
                      }}
                      className="sb-primary-gradient-btn text-xs"
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>Open Page in Preview</span>
                    </button>
                  ) : (
                    <span className="text-[11px] text-muted-foreground">
                      Generating and linking files in your template...
                    </span>
                  )}
                </div>
              </div>
            ) : (
              <>
                <div className="space-y-3">
                  <div>
                    <label className="block text-xs font-semibold text-muted-foreground mb-1.5">Page Name / Title</label>
                    <input
                      type="text"
                      value={newPageName}
                      onChange={(e) => { setNewPageName(e.target.value); setAddPageError(""); }}
                      maxLength={50}
                      placeholder="e.g. Contact, Pricing, Careers, FAQ..."
                      className="sb-control-input text-xs w-full"
                      autoFocus
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-muted-foreground mb-1.5">Page Preset / Blueprint</label>
                    <div className="grid grid-cols-2 gap-2">
                      {[
                        { id: "content", label: "📄 Content / Story", desc: "Hero, story cards, text" },
                        { id: "features", label: "⚙️ Features & Grid", desc: "Bento cards, feature specs" },
                        { id: "pricing", label: "💳 Pricing & Plans", desc: "Tiers, FAQ, comparison" },
                        { id: "contact", label: "✉️ Contact & Lead Form", desc: "Form, map, direct info" },
                      ].map((preset) => (
                        <button
                          key={preset.id}
                          type="button"
                          onClick={() => setNewPagePreset(preset.id)}
                          className={cn(
                            "p-2.5 rounded-xl border text-left transition-all text-xs",
                            newPagePreset === preset.id
                              ? "border-[#f94406] bg-[#f94406]/10 text-[#f94406] font-bold"
                              : "border-border/60 hover:bg-muted/40 text-muted-foreground"
                          )}
                        >
                          <div className="font-semibold text-foreground">{preset.label}</div>
                          <div className="text-[10px] text-muted-foreground mt-0.5">{preset.desc}</div>
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1.5">
                      <label className="block text-xs font-semibold text-muted-foreground">
                        How should it look &amp; what details do you want?
                      </label>
                      <span className="text-[10px] font-semibold text-[#f94406]">AI Prompt</span>
                    </div>
                    <textarea
                      rows={3}
                      value={newPagePrompt}
                      onChange={(e) => setNewPagePrompt(e.target.value)}
                      maxLength={1200}
                      placeholder="Describe the layout, sections, details, style (e.g., 'Match my navy/gold hero, add an interactive inquiry form, office address, FAQ accordion, and link the Inquire button here')..."
                      className="sb-control-input text-xs w-full resize-none leading-relaxed"
                    />
                    <div className="flex flex-wrap gap-1.5 mt-1.5">
                      {[
                        "Match existing template style & header/footer",
                        "Include interactive form + FAQ section",
                        "Link CTA button to this new page",
                      ].map((chip) => (
                        <button
                          key={chip}
                          type="button"
                          onClick={() => setNewPagePrompt((prev) => (prev.trim() ? `${prev.trim()}. ${chip}` : chip))}
                          className="text-[10px] px-2 py-0.5 rounded-full border border-border/60 bg-muted/40 hover:bg-muted text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
                        >
                          + {chip}
                        </button>
                      ))}
                    </div>
                  </div>

                  {addPageError && (
                    <p className="text-[11px] font-medium text-red-500 bg-red-500/10 border border-red-500/20 rounded-lg px-2.5 py-1.5">
                      {addPageError}
                    </p>
                  )}
                </div>

                <div className="flex items-center justify-end gap-2 pt-2 border-t border-border/40">
                  <button
                    type="button"
                    onClick={() => { setShowAddPageModal(false); setAddPageError(""); setPageBuildResult(null); }}
                    disabled={creatingPage}
                    className="sb-ghost-btn text-xs disabled:opacity-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleConfirmAddPage}
                    disabled={!newPageName.trim() || creatingPage}
                    className="sb-primary-gradient-btn text-xs disabled:opacity-50"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>Create &amp; Connect Page</span>
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function renderDesignedOutputView(sectionId, props) {
  const themeColor = props.themeColor || "#ff6b2b";
  const sid = (sectionId || "").toLowerCase();

  // 🧭 1. NAVIGATION HEADER
  const isNav = sid === "navbar" || sid.includes("nav");
  if (isNav) {
    // Back-compat: support both navLinks array and legacy link1/link2/... keys
    const navLinks = Array.isArray(props.navLinks) && props.navLinks.length > 0
      ? props.navLinks
      : [props.link1, props.link2, props.link3, props.link4, props.link5, props.link6].filter(Boolean);
    return (
      <div className="w-full max-w-5xl mx-auto p-4 sm:p-6">
        <nav
          className={cn(
            "w-full px-5 sm:px-7 py-3.5 sm:py-4 rounded-2xl border flex items-center justify-between gap-4 shadow-2xl transition-all",
            props.stickyGlass ? "bg-card/85 backdrop-blur-xl border-border/80 shadow-black/10" : "bg-card border-border shadow-md"
          )}
        >
          {/* Left: Brand Monogram & Title */}
          <div className="flex items-center gap-3 min-w-0 flex-shrink-0">
            {props.logoText ? (
              <div
                className="w-9 h-9 sm:w-10 sm:h-10 rounded-xl flex items-center justify-center font-black text-xs sm:text-sm text-white shadow-lg tracking-wider uppercase flex-shrink-0"
                style={{
                  background: `linear-gradient(135deg, ${themeColor}, #0ea5e9)`,
                  boxShadow: `0 4px 14px ${themeColor}40`
                }}
              >
                {props.logoText.slice(0, 5)}
              </div>
            ) : null}
            <span className="font-extrabold text-sm sm:text-base tracking-tight text-foreground truncate block">
              {props.brandName || "Website Studio"}
            </span>
          </div>

          {/* Center: Dynamic Nav Links */}
          {navLinks.length > 0 && (
            <div className="hidden md:flex items-center gap-1 px-3 py-1.5 rounded-xl bg-muted/40 border border-border/40 text-xs font-semibold text-muted-foreground">
              {navLinks.map((lnk, i) => (
                <span
                  key={i}
                  className="px-3 py-1 rounded-lg hover:text-foreground hover:bg-background/80 transition-all cursor-pointer whitespace-nowrap"
                >
                  {lnk}
                </span>
              ))}
            </div>
          )}

          {/* Right: CTA Button */}
          <div className="flex items-center gap-3 flex-shrink-0">
            {props.ctaText ? (
              <button
                type="button"
                className="px-4 sm:px-5 py-2 sm:py-2.5 rounded-xl text-white font-bold text-xs shadow-lg transition-all hover:scale-105 active:scale-95 flex items-center gap-1.5"
                style={{
                  backgroundColor: themeColor,
                  boxShadow: `0 4px 16px ${themeColor}50`,
                  whiteSpace: "nowrap"
                }}
              >
                <span>{props.ctaText}</span>
                <ArrowUpRight className="w-3.5 h-3.5" />
              </button>
            ) : null}
          </div>
        </nav>
      </div>
    );
  }

  // 📜 2. WEBSITE FOOTER
  const isFooter = sid === "footer" || sid.includes("foot");
  if (isFooter) {
    return (
      <div className="w-full max-w-5xl mx-auto p-4 sm:p-6">
        <footer className="p-8 rounded-2xl border border-border bg-card shadow-md text-left space-y-6">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
            <div>
              <h4 className="font-black text-lg text-foreground">{props.brandName || "Website Studio"}</h4>
              {props.tagline && (
                <p className="text-xs text-muted-foreground mt-1 max-w-md">{props.tagline}</p>
              )}
            </div>
            <div className="flex items-center gap-4 text-xs font-semibold text-muted-foreground">
              {props.link1 && <span className="hover:text-foreground cursor-pointer">{props.link1}</span>}
              {props.link2 && <span className="hover:text-foreground cursor-pointer">{props.link2}</span>}
              {props.link3 && <span className="hover:text-foreground cursor-pointer">{props.link3}</span>}
            </div>
          </div>
          <div className="pt-4 border-t border-border/50 text-[11px] text-muted-foreground flex items-center justify-between">
            <span>{props.copyright || `© ${new Date().getFullYear()} All rights reserved.`}</span>
            <span className="text-primary font-semibold">Site Studio</span>
          </div>
        </footer>
      </div>
    );
  }

  // 📬 3. FORM / CONTACT SECTION
  const isFormSection = props.hasForm || sid === "contact" || sid.includes("contact") || sid.includes("lead") || sid.includes("inquir");
  if (isFormSection) {
    return (
      <div className="w-full max-w-4xl mx-auto p-6 sm:p-10 space-y-6 bg-card text-foreground rounded-2xl border border-border shadow-xl text-left">
        <div className="space-y-1 border-b border-border/50 pb-4">
          {props.badgeText && (
            <span className="text-[10px] font-bold uppercase tracking-widest px-2.5 py-1 rounded bg-muted text-muted-foreground">
              {props.badgeText}
            </span>
          )}
          <h2 className="text-2xl sm:text-3xl font-black tracking-tight text-foreground">
            {props.title || props.headline || "Get in Touch"}
          </h2>
          {(props.subtitle || props.subheadline) && (
            <p className="text-xs text-muted-foreground">{props.subtitle || props.subheadline}</p>
          )}
        </div>

        <div className="space-y-4 max-w-xl">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-[10px] font-semibold uppercase text-muted-foreground block mb-1">Name</label>
              <input
                type="text"
                readOnly
                placeholder={props.namePlaceholder || "Your Name"}
                className="w-full px-3 py-2 rounded-lg bg-muted/40 border border-border text-xs text-foreground placeholder:text-muted-foreground"
              />
            </div>
            <div>
              <label className="text-[10px] font-semibold uppercase text-muted-foreground block mb-1">Email</label>
              <input
                type="email"
                readOnly
                placeholder={props.emailPlaceholder || "Your Email"}
                className="w-full px-3 py-2 rounded-lg bg-muted/40 border border-border text-xs text-foreground placeholder:text-muted-foreground"
              />
            </div>
          </div>
          <div>
            <label className="text-[10px] font-semibold uppercase text-muted-foreground block mb-1">Message</label>
            <textarea
              rows={3}
              readOnly
              placeholder={props.messagePlaceholder || "How can we help?"}
              className="w-full px-3 py-2 rounded-lg bg-muted/40 border border-border text-xs text-foreground resize-none placeholder:text-muted-foreground"
            />
          </div>
          <div className="flex items-center justify-between pt-2">
            {props.email && (
              <span className="text-[11px] text-muted-foreground font-medium">{props.email}</span>
            )}
            <button
              type="button"
              className="px-6 py-2.5 rounded-lg text-white font-bold text-xs uppercase tracking-wider shadow-md transition-all hover:opacity-90 ml-auto"
              style={{ backgroundColor: themeColor }}
            >
              {props.buttonText || "Send Message"}
            </button>
          </div>
        </div>

        {/* STRICT: Only show phone and address if they ACTUALLY exist in template code */}
        {(props.phone || props.address) && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-4 border-t border-border/40">
            {props.phone && (
              <div className="p-3 rounded-xl border border-border bg-muted/20 flex items-center gap-2.5">
                <Phone className="w-4 h-4 text-pink-500 flex-shrink-0" />
                <div>
                  <span className="text-[10px] uppercase font-bold text-muted-foreground block">Phone</span>
                  <span className="text-xs font-semibold text-foreground">{props.phone}</span>
                </div>
              </div>
            )}
            {props.address && (
              <div className="p-3 rounded-xl border border-border bg-muted/20 flex items-center gap-2.5">
                <MapPin className="w-4 h-4 text-pink-500 flex-shrink-0" />
                <div>
                  <span className="text-[10px] uppercase font-bold text-muted-foreground block">Location</span>
                  <span className="text-xs font-semibold text-foreground">{props.address}</span>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  // 🗂️ 4. CARDS / SHOWCASE GRID (Exhibits, Offerings, Services, Capabilities, Projects)
  let cardsList = [];
  if (Array.isArray(props.cards) && props.cards.length > 0) {
    cardsList = props.cards;
  } else {
    for (let i = 1; i <= 10; i++) {
      const t = props[`card${i}_title`] || props[`exhibit${i}_title`] || props[`s${i}Title`] || props[`entry${i}_title`];
      const d = props[`card${i}_desc`] || props[`exhibit${i}_desc`] || props[`s${i}Desc`] || props[`entry${i}_desc`] || props[`print${i}`];
      const tag = props[`card${i}_tag`] || props[`exhibit${i}_tag`] || props[`entry${i}_yr`];
      const st = props[`card${i}_stack`] || props[`exhibit${i}_stack`];
      if (t || d) {
        cardsList.push({ title: t || `Item #${i}`, desc: d || "", tag: tag || "", stack: st || "" });
      }
    }
  }

  if (cardsList.length > 0) {
    return (
      <div className="w-full max-w-5xl mx-auto p-6 sm:p-10 space-y-8 bg-card text-foreground rounded-2xl border border-border shadow-xl">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border/50 pb-4 text-left">
          <div>
            {props.badgeText && (
              <span className="text-[10px] font-bold uppercase tracking-widest px-2.5 py-0.5 rounded bg-pink-500/10 text-pink-500 border border-pink-500/20 mb-1 inline-block">
                {props.badgeText}
              </span>
            )}
            <h2 className="text-2xl sm:text-3xl font-black uppercase tracking-wider text-foreground">
              {props.title || props.headline || props.sectionTitle || "Showcase"}
            </h2>
          </div>
          {(props.subtitle || props.subheadline || props.sectionSubtitle) && (
            <span className="text-xs text-muted-foreground max-w-md">
              {props.subtitle || props.subheadline || props.sectionSubtitle}
            </span>
          )}
        </div>

        <div className={cn(
          "grid gap-5 text-left",
          cardsList.length === 2 ? "grid-cols-1 md:grid-cols-2" :
            cardsList.length >= 3 && cardsList.length <= 4 ? "grid-cols-1 md:grid-cols-2" :
              "grid-cols-1 md:grid-cols-3"
        )}>
          {cardsList.map((card, idx) => (
            <div
              key={idx}
              className="p-5 sm:p-6 rounded-xl bg-card border border-border hover:border-pink-500/50 shadow-sm hover:shadow-md transition-all space-y-3 relative group"
            >
              {card.tag && (
                <div className="flex items-center justify-between text-[11px]">
                  <span className="px-2 py-0.5 rounded bg-muted text-muted-foreground border border-border font-bold">
                    {card.tag}
                  </span>
                  <span className="text-muted-foreground/60 text-[10px] font-mono">#{idx + 1}</span>
                </div>
              )}
              <h3 className="text-lg font-black text-foreground tracking-wide">{card.title}</h3>
              {(card.desc || card.description) && (
                <p className="text-xs text-muted-foreground leading-relaxed">{card.desc || card.description}</p>
              )}
              {card.stack && (
                <div className="pt-2 flex flex-wrap items-center gap-1.5 border-t border-border/40">
                  {card.stack.split(/[·,\s]+/).filter(Boolean).map((t, ti) => (
                    <span key={ti} className="text-[10px] px-2 py-0.5 rounded bg-muted text-muted-foreground border border-border">
                      {t}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    );
  }

  // ⚡ 5. HERO / IDENTITY / HOME SECTION
  const isHero = sid === "hero" || sid === "home" || Boolean(props.role || props.yearsActive || props.status || props.stat1Value);
  if (isHero) {
    return (
      <div className="w-full max-w-5xl mx-auto p-6 sm:p-10 space-y-6 text-center">
        {props.badgeText && (
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full border border-pink-500/30 bg-pink-500/10 text-pink-400 text-xs font-bold tracking-wide">
            <span>{props.badgeText}</span>
          </div>
        )}
        <h1 className="text-3xl sm:text-5xl font-black text-foreground tracking-tight leading-tight max-w-3xl mx-auto uppercase">
          {props.headline || props.title || "Welcome"}
        </h1>
        {(props.subheadline || props.description || props.story) && (
          <p className="text-sm sm:text-base text-muted-foreground max-w-2xl mx-auto leading-relaxed">
            {props.subheadline || props.description || props.story}
          </p>
        )}

        {/* Dynamic Meta Bar (Role, Years Active, Status) */}
        {(props.role || props.yearsActive || props.status) && (
          <div className="pt-6 border-t border-border/50 grid grid-cols-3 max-w-md mx-auto gap-4 text-center">
            {props.role && (
              <div>
                <span className="text-muted-foreground uppercase block text-[10px] font-bold">Role</span>
                <span className="text-foreground font-bold text-xs">{props.role}</span>
              </div>
            )}
            {props.yearsActive && (
              <div>
                <span className="text-muted-foreground uppercase block text-[10px] font-bold">Years Active</span>
                <span className="text-foreground font-bold text-xs">{props.yearsActive}</span>
              </div>
            )}
            {props.status && (
              <div>
                <span className="text-muted-foreground uppercase block text-[10px] font-bold">Status</span>
                <span className="text-emerald-500 font-bold text-xs">{props.status}</span>
              </div>
            )}
          </div>
        )}

        {/* Action Buttons */}
        {(props.primaryCta || props.secondaryCta || props.ctaText) && (
          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            {(props.primaryCta || props.ctaText) && (
              <button
                type="button"
                className="px-6 py-3 rounded-xl text-white font-bold text-xs shadow-lg transition-all hover:scale-105"
                style={{ backgroundColor: themeColor }}
              >
                {props.primaryCta || props.ctaText}
              </button>
            )}
            {props.secondaryCta && (
              <button
                type="button"
                className="px-6 py-3 rounded-xl border border-border bg-card hover:bg-muted/60 text-foreground font-semibold text-xs shadow-sm transition-all"
              >
                {props.secondaryCta}
              </button>
            )}
          </div>
        )}

        {/* Stats */}
        {(props.stat1Value || props.stat2Value) && (
          <div className="pt-8 border-t border-border/50 grid grid-cols-2 max-w-md mx-auto gap-4">
            {props.stat1Value && (
              <div>
                <span className="text-xl font-black text-foreground block">{props.stat1Value}</span>
                <span className="text-xs text-muted-foreground">{props.stat1Label || "Metric"}</span>
              </div>
            )}
            {props.stat2Value && (
              <div>
                <span className="text-xl font-black text-foreground block">{props.stat2Value}</span>
                <span className="text-xs text-muted-foreground">{props.stat2Label || "Metric"}</span>
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  // 📄 6. GENERAL CONTENT / ABOUT / STORY / FEATURE SECTION
  return (
    <div className="w-full max-w-5xl mx-auto p-6 sm:p-10 space-y-6 text-left bg-card rounded-2xl border border-border shadow-xl">
      <div className="space-y-3">
        {props.badgeText && (
          <span className="text-xs font-bold text-pink-500 uppercase tracking-widest inline-block px-2.5 py-0.5 rounded bg-pink-500/10 border border-pink-500/20">{props.badgeText}</span>
        )}
        <h2 className="text-2xl sm:text-3xl font-black text-foreground tracking-tight">{props.title || props.headline || "Section"}</h2>
        {(props.subtitle || props.subheadline) && (
          <p className="text-xs sm:text-sm font-semibold text-pink-400 font-mono tracking-wide">
            {props.subtitle || props.subheadline}
          </p>
        )}
        {(props.story || props.description) && (
          <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed whitespace-pre-line">
            {props.story || props.description}
          </p>
        )}
      </div>

      {/* Render Extracted Text Items / Records / Capabilities */}
      {Array.isArray(props.textItems) && props.textItems.length > 0 && (
        <div className="pt-6 border-t border-border/50 space-y-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-foreground uppercase tracking-wider flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-pink-500" />
              Extracted Template Items ({props.textItems.length})
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
            {props.textItems.map((ti, tIdx) => (
              <div
                key={ti.id || tIdx}
                className="p-4 rounded-xl border border-border bg-card/70 hover:border-pink-500/50 shadow-sm transition-all space-y-1.5"
              >
                <div className="flex items-center justify-between text-[11px]">
                  <span className="px-2 py-0.5 rounded bg-muted text-muted-foreground border border-border font-mono font-bold text-[10px]">
                    {ti.label || "ITEM"}
                  </span>
                  <span className="text-muted-foreground/60 text-[10px] font-mono">#{tIdx + 1}</span>
                </div>
                <p className="text-xs font-bold text-foreground break-words leading-snug">{ti.text || "—"}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {(props.mission || props.teamCount) && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-4 border-t border-border/50">
          {props.mission && (
            <div className="p-4 rounded-xl border border-border bg-muted/20">
              <span className="text-xs font-bold text-foreground block">Mission</span>
              <p className="text-xs text-muted-foreground mt-1">{props.mission}</p>
            </div>
          )}
          {props.teamCount && (
            <div className="p-4 rounded-xl border border-border bg-muted/20">
              <span className="text-xs font-bold text-foreground block">Team</span>
              <p className="text-xs text-muted-foreground mt-1">{props.teamCount}</p>
            </div>
          )}
        </div>
      )}

      {props.ctaText && (
        <div className="pt-2">
          <button
            type="button"
            className="px-5 py-2.5 rounded-xl text-white font-bold text-xs shadow-md"
            style={{ backgroundColor: themeColor }}
          >
            {props.ctaText}
          </button>
        </div>
      )}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Color System & Conversion Utilities
// ─────────────────────────────────────────────────────────────────────────────
function hexToRgb(hex) {
  if (!hex) return { r: 79, g: 70, b: 229 };
  let h = hex.trim().replace(/^#/, "");
  if (h.length === 3) {
    h = h.split("").map((c) => c + c).join("");
  }
  if (h.length < 6) return { r: 79, g: 70, b: 229 };
  const num = parseInt(h.substring(0, 6), 16);
  if (isNaN(num)) return { r: 79, g: 70, b: 229 };
  return {
    r: (num >> 16) & 255,
    g: (num >> 8) & 255,
    b: num & 255,
  };
}

function rgbToHex(r, g, b) {
  const toHex = (n) => {
    const clamped = Math.max(0, Math.min(255, Math.round(Number(n) || 0)));
    return clamped.toString(16).padStart(2, "0");
  };
  return `#${toHex(r)}${toHex(g)}${toHex(b)}`;
}

function rgbToHsl(r, g, b) {
  const rNorm = Math.max(0, Math.min(255, r)) / 255;
  const gNorm = Math.max(0, Math.min(255, g)) / 255;
  const bNorm = Math.max(0, Math.min(255, b)) / 255;
  const max = Math.max(rNorm, gNorm, bNorm);
  const min = Math.min(rNorm, gNorm, bNorm);
  const delta = max - min;

  let h = 0;
  let s = 0;
  const l = (max + min) / 2;

  if (delta !== 0) {
    s = l > 0.5 ? delta / (2 - max - min) : delta / (max + min);
    if (max === rNorm) {
      h = ((gNorm - bNorm) / delta + (gNorm < bNorm ? 6 : 0)) / 6;
    } else if (max === gNorm) {
      h = ((bNorm - rNorm) / delta + 2) / 6;
    } else {
      h = ((rNorm - gNorm) / delta + 4) / 6;
    }
  }

  return {
    h: Math.round(h * 360),
    s: Math.round(s * 100),
    l: Math.round(l * 100),
  };
}

function hslToRgb(h, s, l) {
  const hNorm = (((Number(h) % 360) + 360) % 360) / 360;
  const sNorm = Math.max(0, Math.min(100, Number(s) || 0)) / 100;
  const lNorm = Math.max(0, Math.min(100, Number(l) || 0)) / 100;

  if (sNorm === 0) {
    const val = Math.round(lNorm * 255);
    return { r: val, g: val, b: val };
  }

  const hue2rgb = (p, q, t) => {
    let tt = t;
    if (tt < 0) tt += 1;
    if (tt > 1) tt -= 1;
    if (tt < 1 / 6) return p + (q - p) * 6 * tt;
    if (tt < 1 / 2) return q;
    if (tt < 2 / 3) return p + (q - p) * (2 / 3 - tt) * 6;
    return p;
  };

  const q = lNorm < 0.5 ? lNorm * (1 + sNorm) : lNorm + sNorm - lNorm * sNorm;
  const p = 2 * lNorm - q;

  return {
    r: Math.round(hue2rgb(p, q, hNorm + 1 / 3) * 255),
    g: Math.round(hue2rgb(p, q, hNorm) * 255),
    b: Math.round(hue2rgb(p, q, hNorm - 1 / 3) * 255),
  };
}

function normalizeToHex(input) {
  if (!input) return "#ff6b2b";
  const str = input.trim();
  if (str.startsWith("#")) {
    const raw = str.replace(/[^0-9a-fA-F]/g, "");
    if (raw.length === 3) {
      return "#" + raw.split("").map((c) => c + c).join("").toLowerCase();
    }
    if (raw.length >= 6) {
      return "#" + raw.substring(0, 6).toLowerCase();
    }
    return str;
  }
  const rgbMatch = str.match(/rgba?\s*\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})/i);
  if (rgbMatch) {
    return rgbToHex(rgbMatch[1], rgbMatch[2], rgbMatch[3]);
  }
  const hslMatch = str.match(/hsla?\s*\(\s*(\d{1,3})\s*,\s*(\d{1,3})%?\s*,\s*(\d{1,3})%?/i);
  if (hslMatch) {
    const { r, g, b } = hslToRgb(hslMatch[1], hslMatch[2], hslMatch[3]);
    return rgbToHex(r, g, b);
  }
  if (/^[0-9a-fA-F]{6}$/.test(str)) {
    return "#" + str.toLowerCase();
  }
  if (/^[0-9a-fA-F]{3}$/.test(str)) {
    return "#" + str.split("").map((c) => c + c).join("").toLowerCase();
  }
  return str;
}

function getFormattedColor(hex, format) {
  const cleanHex = normalizeToHex(hex);
  const rgb = hexToRgb(cleanHex);
  if (format === "RGB") {
    return `rgb(${rgb.r}, ${rgb.g}, ${rgb.b})`;
  }
  if (format === "HSL") {
    const hsl = rgbToHsl(rgb.r, rgb.g, rgb.b);
    return `hsl(${hsl.h}, ${hsl.s}%, ${hsl.l}%)`;
  }
  return cleanHex.toUpperCase();
}

// 12 Curated Vibrant Modern Web Palette Colors
const ADDITIONAL_COLOR_SWATCHES = [
  { name: "Emerald", hex: "#10b981", tag: "Success Emerald" },
  { name: "Royal Violet", hex: "#d4a373", tag: "Vibrant Violet" },
  { name: "Rose Pink", hex: "#ec4899", tag: "Modern Rose" },
  { name: "Sunset Amber", hex: "#f59e0b", tag: "Warm Gold" },
  { name: "Coral Orange", hex: "#f97316", tag: "Sunset Coral" },
  { name: "Crimson Red", hex: "#e11d48", tag: "Vivid Crimson" },
  { name: "Electric Blue", hex: "#2563eb", tag: "Tech Blue" },
  { name: "Cyan Aqua", hex: "#06b6d4", tag: "Neon Cyan" },
  { name: "Slate Navy", hex: "#1e293b", tag: "Dark Slate" },
  { name: "Obsidian", hex: "#09090b", tag: "Obsidian Black" },
  { name: "Plum Purple", hex: "#f94406", tag: "Deep Purple" },
  { name: "Classic Ruby", hex: "#c4222c", tag: "Classic Ruby" },
];

/**
 * Enhanced ThemeColorPicker — Supports Application Primary & Secondary presets,
 * 12 Curated Colors, and Format Switching (HEX, RGB, HSL).
 */
function ThemeColorPicker({
  value,
  onChange,
  label = "Theme Accent Color",
  templateId = null,
  onApplyColor = null
}) {
  const currentColor = value || "#ff6b2b";
  const [format, setFormat] = useState("HEX"); // "HEX" | "RGB" | "HSL"
  const [copied, setCopied] = useState(false);
  const [isApplying, setIsApplying] = useState(false);
  const [isApplied, setIsApplied] = useState(false);
  const [applyError, setApplyError] = useState("");
  const [localInput, setLocalInput] = useState(() => getFormattedColor(currentColor, "HEX"));

  useEffect(() => {
    setLocalInput(getFormattedColor(currentColor, format));
  }, [currentColor, format]);

  const handleFormatChange = (fmt) => {
    setFormat(fmt);
    setLocalInput(getFormattedColor(currentColor, fmt));
  };

  const handleInputChange = (e) => {
    const raw = e.target.value;
    setLocalInput(raw);
    setApplyError("");
    const parsedHex = normalizeToHex(raw);
    if (/^#[0-9a-fA-F]{6}$/.test(parsedHex)) {
      onChange("themeColor", parsedHex);
      dispatchLiveIframeColor(parsedHex);
    }
  };

  const handleInputBlur = () => {
    setLocalInput(getFormattedColor(currentColor, format));
  };

  const handleSelectColor = (hex) => {
    const cleanHex = normalizeToHex(hex);
    setApplyError("");
    onChange("themeColor", cleanHex);
    setLocalInput(getFormattedColor(cleanHex, format));
    dispatchLiveIframeColor(cleanHex);
  };

  const handleApplyColorToCode = async (hexToApply) => {
    if (isApplying) return;
    const cleanHex = normalizeToHex(hexToApply || currentColor);
    setApplyError("");
    setIsApplying(true);
    try {
      if (onApplyColor) {
        await onApplyColor(cleanHex);
      } else if (templateId && templateId !== "default") {
        await api.post(`/preview/live/${templateId}/apply-theme-color`, {
          primary_color: cleanHex
        });
        dispatchLiveIframeColor(cleanHex);
      }
      setIsApplied(true);
      setTimeout(() => setIsApplied(false), 3000);
    } catch (err) {
      console.warn("Could not apply color to code:", err);
      setApplyError(err?.message || "Could not update website color. Please try again.");
    } finally {
      setIsApplying(false);
    }
  };

  const handleCopy = () => {
    const textToCopy = getFormattedColor(currentColor, format);
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(textToCopy);
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const currentHex = normalizeToHex(currentColor).toLowerCase();
  const isPrimaryActive = currentHex === "#ff6b2b" || currentHex === "#f94406";
  const isSecondaryActive = currentHex === "#0ea5e9" || currentHex === "#0284c7";

  return (
    <div className="space-y-3 pt-1">
      {/* Header & Format Switcher */}
      <div className="flex items-center justify-between">
        <label className="sb-control-label mb-0 flex items-center gap-1.5">
          <span>{label}</span>
        </label>
        {/* Format Selector Pills (HEX | RGB | HSL) */}
        <div className="flex items-center p-0.5 rounded-lg bg-muted/60 border border-border/60 text-[10px] font-semibold">
          {["HEX", "RGB", "HSL"].map((fmt) => (
            <button
              key={fmt}
              type="button"
              onClick={() => handleFormatChange(fmt)}
              className={cn(
                "px-2 py-0.5 rounded-md transition-all cursor-pointer",
                format === fmt
                  ? "bg-card text-foreground shadow-sm font-bold border border-border/40"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              {fmt}
            </button>
          ))}
        </div>
      </div>

      {/* 1. Application Brand Color Presets (Primary & Secondary) */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between text-[10px] font-bold text-muted-foreground uppercase tracking-wider">
          <span>Application Brand Colors</span>
          <span className="font-mono text-[9px] text-[#f94406] font-bold bg-[#f94406]/10 px-1.5 py-0.5 rounded border border-[#f94406]/20">
            Design Tokens
          </span>
        </div>
        <div className="sb-color-brand-grid">
          {/* Primary Preset */}
          <button
            type="button"
            onClick={() => handleSelectColor("#ff6b2b")}
            className={cn(
              "sb-color-brand-item",
              isPrimaryActive
                ? "border-[#f94406] bg-[#f94406]/10 ring-2 ring-[#f94406]/30 shadow-sm"
                : "border-border/70 hover:bg-muted/40 hover:border-[#f94406]/40"
            )}
          >
            <div className="flex items-center justify-between w-full">
              <div className="flex items-center gap-1.5">
                <span
                  className="w-3.5 h-3.5 rounded-full shadow-sm flex-shrink-0 border border-white/20"
                  style={{ backgroundColor: "#ff6b2b" }}
                />
                <span className="text-xs font-bold text-foreground">Primary</span>
              </div>
              <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-[#f94406]/15 text-[#f94406] border border-[#f94406]/30 uppercase">
                Brand
              </span>
            </div>
            <div className="flex items-center justify-between text-[10px] font-mono text-muted-foreground">
              <span>{format === "HEX" ? "#FF6B2B" : format === "RGB" ? "rgb(255, 107, 43)" : "hsl(18, 100%, 58%)"}</span>
              {isPrimaryActive && <Check className="w-3.5 h-3.5 text-[#f94406] flex-shrink-0" />}
            </div>
          </button>

          {/* Secondary Preset */}
          <button
            type="button"
            onClick={() => handleSelectColor("#0ea5e9")}
            className={cn(
              "sb-color-brand-item",
              isSecondaryActive
                ? "border-sky-500 bg-sky-500/10 ring-2 ring-sky-500/30 shadow-sm"
                : "border-border/70 hover:bg-muted/40 hover:border-sky-500/40"
            )}
          >
            <div className="flex items-center justify-between w-full">
              <div className="flex items-center gap-1.5">
                <span
                  className="w-3.5 h-3.5 rounded-full shadow-sm flex-shrink-0 border border-white/20"
                  style={{ backgroundColor: "#0ea5e9" }}
                />
                <span className="text-xs font-bold text-foreground">Secondary</span>
              </div>
              <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-sky-500/15 text-sky-400 border border-sky-500/30 uppercase">
                Accent
              </span>
            </div>
            <div className="flex items-center justify-between text-[10px] font-mono text-muted-foreground">
              <span>{format === "HEX" ? "#0EA5E9" : format === "RGB" ? "rgb(14, 165, 233)" : "hsl(197, 71%, 52%)"}</span>
              {isSecondaryActive && <Check className="w-3.5 h-3.5 text-sky-500 flex-shrink-0" />}
            </div>
          </button>
        </div>
      </div>

      {/* 2. Additional Curated Colors */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between text-[10px] font-bold text-muted-foreground uppercase tracking-wider">
          <span>Additional Curated Colors</span>
          <span className="text-[10px] text-muted-foreground font-mono">12 Colors</span>
        </div>
        <div className="sb-color-swatches-grid">
          {ADDITIONAL_COLOR_SWATCHES.map((sw) => {
            const isSelected = currentHex === sw.hex.toLowerCase();
            return (
              <button
                key={sw.hex}
                type="button"
                onClick={() => handleSelectColor(sw.hex)}
                title={`${sw.name} (${sw.hex})`}
                className={cn(
                  "sb-color-swatch-item",
                  isSelected
                    ? "ring-2 ring-foreground/80 ring-offset-2 ring-offset-background scale-105 shadow-md"
                    : "hover:scale-110 hover:shadow-sm"
                )}
                style={{ backgroundColor: sw.hex }}
              >
                {isSelected && (
                  <Check
                    className={cn(
                      "w-3.5 h-3.5 stroke-[3]",
                      sw.hex === "#09090b" || sw.hex === "#1e293b" || sw.hex === "#f94406" || sw.hex === "#c4222c" || sw.hex === "#e11d48" || sw.hex === "#2563eb"
                        ? "text-white"
                        : "text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.8)]"
                    )}
                  />
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* 3. Formatted Live Input & Native Eyedropper / Color Picker */}
      <div className="space-y-1.5 pt-1">
        <div className="flex items-center justify-between text-[10px] font-bold text-muted-foreground uppercase tracking-wider">
          <span>Custom Value ({format})</span>
          {copied ? (
            <span className="text-emerald-500 font-bold flex items-center gap-1 text-[10px]">
              <Check className="w-3 h-3" /> Copied!
            </span>
          ) : (
            <span className="text-[10px] text-muted-foreground">Click swatch to fine-tune</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {/* Visual Swatch & Native Color Wheel Trigger */}
          <div className="relative flex-shrink-0 group">
            <div
              className="w-9 h-9 rounded-xl border border-border shadow-sm flex items-center justify-center cursor-pointer transition-transform group-hover:scale-105"
              style={{ backgroundColor: currentHex }}
            />
            <input
              type="color"
              value={currentHex.length === 7 ? currentHex : "#ff6b2b"}
              onChange={(e) => handleSelectColor(e.target.value)}
              className="absolute inset-0 opacity-0 w-full h-full cursor-pointer"
              title="Click to open system color picker"
            />
          </div>

          {/* Formatted Text Input (Supports HEX, RGB, HSL) */}
          <div className="relative flex-1">
            <input
              type="text"
              value={localInput}
              onChange={handleInputChange}
              onBlur={handleInputBlur}
              placeholder={format === "HEX" ? "#FF6B2B" : format === "RGB" ? "rgb(255, 107, 43)" : "hsl(18, 100%, 58%)"}
              className="sb-control-input text-xs font-mono w-full pr-8"
            />
            <button
              type="button"
              onClick={handleCopy}
              className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-muted-foreground hover:text-foreground transition-colors rounded hover:bg-muted cursor-pointer"
              title={`Copy ${format} value`}
            >
              {copied ? (
                <Check className="w-3.5 h-3.5 text-emerald-500" />
              ) : (
                <Copy className="w-3.5 h-3.5" />
              )}
            </button>
          </div>
        </div>
      </div>

      {/* 4. Action: Apply Color to Website Code & Preview */}
      <div className="pt-2">
        <button
          type="button"
          onClick={() => handleApplyColorToCode(currentColor)}
          disabled={isApplying}
          className={cn(
            "w-full py-2.5 px-3 rounded-xl font-bold text-xs flex items-center justify-center gap-2 shadow-md transition-all cursor-pointer border",
            isApplied
              ? "bg-emerald-600 text-white border-emerald-500 shadow-emerald-500/20"
              : "bg-gradient-to-r from-[#f94406] to-[#ff6b2b] text-white border-[#f94406]/30"
          )}
        >
          {isApplying ? (
            <>
              <div className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              <span>Updating Website Code &amp; CSS...</span>
            </>
          ) : isApplied ? (
            <>
              <Check className="w-3.5 h-3.5 stroke-[3]" />
              <span>✓ Color Applied to Code (index.css) &amp; Live!</span>
            </>
          ) : (
            <>
              <Paintbrush className="w-3.5 h-3.5" />
              <span>Apply Color to Website Code</span>
            </>
          )}
        </button>
        {applyError && (
          <p className="mt-1.5 text-[11px] font-medium text-red-500">
            {applyError}
          </p>
        )}
      </div>
    </div>
  );
}

/**
 * InlineColorPicker — Compact, sleek color control for individual text, tag, badge, and box elements.
 * Features:
 * - Color swatch trigger with preview and active indicator
 * - Dropdown popover with quick curated modern swatches
 * - Native HTML5 color picker input (<input type="color">) for full 16.7M color spectrum
 * - Direct HEX input with instant live validation
 * - Clear / Reset to default button
 */
function InlineColorPicker({
  value,
  onChange,
  label = "Text Color",
  defaultColor = "",
  placeholder = "#HEX"
}) {
  const [isOpen, setIsOpen] = useState(false);
  const popoverRef = useRef(null);

  // Close when clicked outside
  useEffect(() => {
    if (!isOpen) return;
    const handleDown = (e) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleDown);
    return () => document.removeEventListener("mousedown", handleDown);
  }, [isOpen]);

  const activeColor = value || defaultColor;
  const isCustom = Boolean(value && value !== defaultColor && value !== "inherit");

  const quickColors = [
    { name: "Default", hex: "", isDefault: true },
    { name: "White", hex: "#ffffff" },
    { name: "Slate", hex: "#94a3b8" },
    { name: "Dark", hex: "#0f172a" },
    { name: "Brand Amber", hex: "#ff6b2b" },
    { name: "Rose Red", hex: "#f43f5e" },
    { name: "Sunset Orange", hex: "#f97316" },
    { name: "Gold", hex: "#eab308" },
    { name: "Emerald", hex: "#10b981" },
    { name: "Cyan", hex: "#06b6d4" },
    { name: "Tech Blue", hex: "#3b82f6" },
    { name: "Purple", hex: "#8b5cf6" },
    { name: "Pink", hex: "#ec4899" },
    { name: "Ruby", hex: "#e11d48" },
  ];

  return (
    <div className="relative inline-flex items-center" ref={popoverRef}>
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className={cn(
          "flex items-center gap-1.5 px-2 py-0.5 rounded-md border text-[11px] font-mono transition-all cursor-pointer shadow-xs",
          isCustom
            ? "border-primary/50 bg-primary/10 text-primary font-semibold"
            : "border-border/60 bg-muted/40 text-muted-foreground hover:text-foreground hover:bg-muted/70 hover:border-border"
        )}
        title={`Change ${label} (currently ${value || "default"})`}
      >
        <span
          className="w-3 h-3 rounded-full border border-black/20 shadow-xs flex-shrink-0"
          style={{
            backgroundColor: activeColor || "transparent",
            backgroundImage: !activeColor ? "repeating-conic-gradient(#808080 0% 25%, transparent 0% 50%) 50% / 6px 6px" : undefined
          }}
        />
        <span className="text-[10px] uppercase font-bold">{value ? value.substring(0, 7) : (placeholder && placeholder !== "#HEX" ? placeholder : "Color")}</span>
      </button>

      {isOpen && (
        <div className="absolute right-0 top-full mt-1.5 z-50 w-60 max-w-[calc(100vw-2rem)] p-2.5 rounded-xl border border-border bg-card shadow-2xl backdrop-blur-md space-y-2 text-left">
          <div className="flex items-center justify-between pb-1 border-b border-border/40">
            <span className="text-[10px] font-bold text-foreground uppercase tracking-wider">{label}</span>
            {isCustom && (
              <button
                type="button"
                onClick={() => {
                  onChange("");
                  setIsOpen(false);
                }}
                className="text-[9px] text-muted-foreground hover:text-rose-400 font-semibold cursor-pointer"
              >
                Reset
              </button>
            )}
          </div>

          {/* Quick Swatches Grid */}
          <div className="grid grid-cols-7 gap-1">
            {quickColors.map((qc) => {
              const isSelected = (!qc.hex && !value) || (qc.hex && value?.toLowerCase() === qc.hex.toLowerCase());
              return (
                <button
                  key={qc.name}
                  type="button"
                  onClick={() => {
                    onChange(qc.hex);
                    setIsOpen(false);
                  }}
                  className={cn(
                    "w-6 h-6 rounded-md border transition-transform hover:scale-110 flex items-center justify-center cursor-pointer",
                    isSelected ? "ring-2 ring-primary ring-offset-1 border-primary" : "border-border/80"
                  )}
                  style={{
                    backgroundColor: qc.hex || "transparent",
                    backgroundImage: !qc.hex ? "repeating-conic-gradient(#94a3b8 0% 25%, transparent 0% 50%) 50% / 6px 6px" : undefined
                  }}
                  title={qc.name}
                >
                  {isSelected && <Check className={cn("w-3 h-3 stroke-[3]", qc.hex === "#ffffff" ? "text-black" : "text-white")} />}
                </button>
              );
            })}
          </div>

          {/* Custom Color Wheel & HEX Input */}
          <div className="flex items-center gap-1.5 pt-1.5 border-t border-border/40">
            <label className="relative flex-shrink-0 cursor-pointer" title="Open Color Wheel">
              <input
                type="color"
                value={normalizeToHex(value || "#ff6b2b")}
                onChange={(e) => onChange(e.target.value)}
                className="w-7 h-7 p-0 rounded-md border border-border cursor-pointer bg-transparent block"
              />
            </label>
            <input
              type="text"
              value={value || ""}
              onChange={(e) => onChange(e.target.value)}
              placeholder={placeholder}
              className="sb-control-input text-[11px] font-mono py-1 px-2 h-7 uppercase flex-1"
            />
          </div>
        </div>
      )}
    </div>
  );
}

function FieldLabelWithColor({
  label,
  color,
  onColorChange,
  colorLabel,
  bgColor,
  onBgColorChange,
  bgLabel,
  icon: Icon,
  extraAction = null
}) {
  return (
    <div className="flex flex-wrap items-center justify-between mb-1 gap-1.5">
      <label className="sb-control-label mb-0 flex items-center gap-1.5 min-w-0 truncate">
        {Icon && <Icon className="w-3 h-3 text-pink-400 shrink-0" />}
        <span className="truncate">{label}</span>
      </label>
      <div className="flex items-center gap-1 shrink-0">
        {extraAction}
        {onColorChange && (
          <InlineColorPicker
            value={color}
            onChange={onColorChange}
            label={colorLabel || `${label} Text Color`}
            placeholder="Text"
          />
        )}
        {onBgColorChange && (
          <InlineColorPicker
            value={bgColor}
            onChange={onBgColorChange}
            label={bgLabel || `${label} Background Color`}
            placeholder="BG"
          />
        )}
      </div>
    </div>
  );
}

function SectionTagClassInspector({ sectionId, tagElements, onUpdateTagElements }) {
  const [isOpen, setIsOpen] = useState(false);
  const [filterText, setFilterText] = useState("");
  const [showAll, setShowAll] = useState(false);

  const items = Array.isArray(tagElements) ? tagElements : [];
  if (items.length === 0) return null;

  const q = filterText.trim().toLowerCase();
  const filtered = q
    ? items.filter((item) =>
        (item.tag || "").toLowerCase().includes(q) ||
        (item.className || "").toLowerCase().includes(q) ||
        (item.elId || "").toLowerCase().includes(q) ||
        (item.text || "").toLowerCase().includes(q)
      )
    : items;

  const visibleItems = showAll ? filtered : filtered.slice(0, 15);
  const updateAtIndex = (targetItem, patch, liveEvent) => {
    const idx = items.findIndex((it) => it.id === targetItem.id && it.selector === targetItem.selector);
    if (idx === -1) return;
    const updated = [...items];
    updated[idx] = { ...updated[idx], ...patch };
    onUpdateTagElements(updated, liveEvent);
  };

  return (
    <div className="rounded-xl border border-border/80 bg-card/60 overflow-hidden mt-3">
      <button
        type="button"
        onClick={() => setIsOpen((v) => !v)}
        className="w-full px-3.5 py-2.5 flex items-center justify-between text-left hover:bg-muted/40 transition-colors cursor-pointer"
      >
        <div className="flex items-center gap-2">
          <Code className="w-3.5 h-3.5 text-amber-400 shrink-0" />
          <span className="text-[11px] font-bold tracking-wide uppercase text-foreground">
            All Text &amp; Button Colors ({items.length})
          </span>
        </div>
        <ChevronDown className={cn("w-3.5 h-3.5 text-muted-foreground transition-transform", isOpen && "rotate-180")} />
      </button>

      {isOpen && (
        <div className="px-3 pb-3 pt-1 space-y-2.5 border-t border-border/50">
          <input
            type="text"
            value={filterText}
            onChange={(e) => {
              setFilterText(e.target.value);
              setShowAll(false);
            }}
            placeholder="Filter tag (h2, p) or .className..."
            className="sb-control-input text-[11px] py-1 px-2.5"
          />

          <div className="space-y-2 max-h-[360px] overflow-y-auto pr-0.5">
            {visibleItems.map((elItem, idx) => (
              <div
                key={`${sectionId}-${elItem.id || idx}`}
                className="p-2.5 rounded-lg border border-border/60 bg-background/60 space-y-1.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1 min-w-0">
                    {Array.isArray(elItem.classes) && elItem.classes.map((clsName, cIdx) => (
                      <button
                        key={`${clsName}-${cIdx}`}
                        type="button"
                        onClick={() => setFilterText(clsName)}
                        className="px-1.5 py-0.5 rounded bg-indigo-500/15 hover:bg-indigo-500/25 text-indigo-300 font-mono text-[10px] font-semibold break-all cursor-pointer"
                        title={`Filter by .${clsName}`}
                      >
                        .{clsName}
                      </button>
                    ))}
                    {elItem.elId && (
                      <span className="px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-400 font-mono text-[10px] break-all">
                        #{elItem.elId}
                      </span>
                    )}
                    <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-400 font-mono text-[10px] shrink-0">
                      &lt;{elItem.tag}&gt;
                    </span>
                  </div>

                  {/* Always expose BOTH Text & Background color pickers for every text/button/tag element */}
                  <div className="flex items-center gap-1 shrink-0">
                    <InlineColorPicker
                      value={elItem.color}
                      defaultColor={elItem.origColor || ""}
                      onChange={(c) => {
                        const nextCol = c || "";
                        const changed = Boolean(nextCol && nextCol.toLowerCase() !== (elItem.origColor || "").toLowerCase());
                        updateAtIndex(
                          elItem,
                          { color: nextCol, colorDirty: true, colorSaved: changed },
                          { key: "tagElementColor", value: { selector: elItem.selector, color: nextCol } }
                        );
                      }}
                      label={`${elItem.classes?.[0] ? `.${elItem.classes[0]}` : `<${elItem.tag}>`} Text Color`}
                      placeholder="Text"
                    />
                    <InlineColorPicker
                      value={elItem.bgColor}
                      defaultColor={elItem.origBgColor || ""}
                      onChange={(c) => {
                        const nextBg = c || "";
                        const changed = Boolean(nextBg && nextBg.toLowerCase() !== (elItem.origBgColor || "").toLowerCase());
                        updateAtIndex(
                          elItem,
                          { bgColor: nextBg, bgDirty: true, bgSaved: changed },
                          { key: "tagElementBgColor", value: { selector: elItem.selector, color: nextBg } }
                        );
                      }}
                      label={`${elItem.classes?.[0] ? `.${elItem.classes[0]}` : `<${elItem.tag}>`} Background Color`}
                      placeholder="BG"
                    />
                  </div>
                </div>

                {elItem.originalText ? (
                  <input
                    type="text"
                    value={elItem.text ?? ""}
                    onChange={(e) => {
                      const nextTxt = e.target.value;
                      updateAtIndex(
                        elItem,
                        { text: nextTxt },
                        {
                          key: "tagElementText",
                          value: {
                            selector: elItem.selector,
                            prevText: elItem.text || elItem.originalText,
                            text: nextTxt
                          }
                        }
                      );
                    }}
                    placeholder={`Edit <${elItem.tag}> content...`}
                    className="sb-control-input text-[11px] py-1 px-2"
                  />
                ) : null}
              </div>
            ))}

            {filtered.length === 0 && (
              <p className="text-[11px] text-muted-foreground text-center py-2">
                No tags or classes match &ldquo;{filterText}&rdquo;.
              </p>
            )}
          </div>

          {filtered.length > 15 && !showAll && (
            <button
              type="button"
              onClick={() => setShowAll(true)}
              className="w-full py-1.5 rounded-lg bg-muted/50 hover:bg-muted text-[11px] font-semibold text-foreground cursor-pointer transition-colors"
            >
              Show all {filtered.length} tags &amp; classes
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function renderFriendlyFields(sectionId, props, onChange, templateId = null, onApplyThemeColor = null, onRemoveCard = null, sectionRemovedCards = [], onRestoreCard = null, restoringItemId = "") {
  const sid = (sectionId || "").toLowerCase();

  // 🧭 1. NAVIGATION HEADER CONTROLS
  if (sid === "navbar" || sid.includes("nav")) {
    // Back-compat: convert old link1/link2/... keys → navLinks array
    let navLinks = Array.isArray(props.navLinks) ? [...props.navLinks] : [];
    if (navLinks.length === 0) {
      ["link1", "link2", "link3", "link4", "link5", "link6"].forEach((k) => {
        if (props[k]) navLinks.push(props[k]);
      });
    }
    if (navLinks.length === 0) navLinks = ["Home", "About", "Contact"];

    const updateLink = (idx, val) => {
      const updated = [...navLinks];
      updated[idx] = val;
      onChange("navLinks", updated);
    };
    const removeLink = (idx) => {
      const updated = navLinks.filter((_, i) => i !== idx);
      onChange("navLinks", updated);
    };
    const addLink = () => {
      onChange("navLinks", [...navLinks, "New Link"]);
    };

    return (
      <div className="space-y-3.5">
        <div className="flex items-center justify-between p-2.5 rounded-lg border border-border/60 bg-muted/30">
          <span className="text-[11px] font-bold text-foreground">Header Background</span>
          <InlineColorPicker
            value={props.headerBgColor}
            onChange={(c) => onChange("headerBgColor", c)}
            label="Header Background Color"
            placeholder="BG"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Brand / Header Title"
            color={props.brandNameColor}
            onColorChange={(c) => onChange("brandNameColor", c)}
          />
          <input
            type="text"
            value={props.brandName || ""}
            onChange={(e) => onChange("brandName", e.target.value)}
            placeholder="e.g. Website Studio"
            className="sb-control-input font-bold"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Logo Monogram / Code"
            color={props.logoTextColor}
            onColorChange={(c) => onChange("logoTextColor", c)}
            bgColor={props.logoBgColor}
            onBgColorChange={(c) => onChange("logoBgColor", c)}
            bgLabel="Logo Mark Background"
          />
          <input
            type="text"
            value={props.logoText || ""}
            onChange={(e) => onChange("logoText", e.target.value)}
            placeholder="e.g. STUDIO"
            className="sb-control-input uppercase font-mono"
          />
        </div>

        {/* Dynamic Nav Links List */}
        <div>
          <div className="flex items-center justify-between mb-2">
            <label className="sb-control-label mb-0">Nav Links ({navLinks.length})</label>
            <div className="flex items-center gap-1.5">
              <InlineColorPicker
                value={props.navLinksColor}
                onChange={(c) => onChange("navLinksColor", c)}
                label="Nav Links Text Color"
                placeholder="Text"
              />
              <InlineColorPicker
                value={props.navLinksBgColor}
                onChange={(c) => onChange("navLinksBgColor", c)}
                label="Nav Links Background Color"
                placeholder="BG"
              />
              <button
                type="button"
                onClick={addLink}
                className="flex items-center gap-1 text-[10px] font-bold text-pink-400 hover:text-pink-300 px-2 py-1 rounded-lg bg-pink-500/10 hover:bg-pink-500/20 transition-colors cursor-pointer"
              >
                <Plus className="w-3 h-3" /> Add Link
              </button>
            </div>
          </div>
          <div className="space-y-1.5">
            {navLinks.map((lnk, idx) => (
              <div key={idx} className="flex items-center gap-1.5">
                <span className="text-[10px] font-mono text-muted-foreground w-4 text-right flex-shrink-0">{idx + 1}</span>
                <input
                  type="text"
                  value={lnk}
                  onChange={(e) => updateLink(idx, e.target.value)}
                  placeholder={`Link ${idx + 1}`}
                  className="sb-control-input text-xs flex-1"
                />
                <button
                  type="button"
                  onClick={() => removeLink(idx)}
                  disabled={navLinks.length <= 1}
                  className="p-1 rounded-lg text-rose-400 hover:bg-rose-500/15 disabled:opacity-30 transition-colors flex-shrink-0"
                  title="Remove link"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div>
          <FieldLabelWithColor
            label="Header Action / CTA Text"
            color={props.ctaColor}
            onColorChange={(c) => onChange("ctaColor", c)}
            bgColor={props.ctaBgColor}
            onBgColorChange={(c) => onChange("ctaBgColor", c)}
            bgLabel="Header CTA Background"
          />
          <input
            type="text"
            value={props.ctaText || ""}
            onChange={(e) => onChange("ctaText", e.target.value)}
            placeholder="e.g. Get Started"
            className="sb-control-input text-xs font-bold"
          />
        </div>
        <div>
          <label className="sb-control-label">CTA Link / Target</label>
          <input
            type="text"
            value={props.ctaLink || ""}
            onChange={(e) => onChange("ctaLink", e.target.value)}
            placeholder="e.g. #contact or /pricing"
            className="sb-control-input text-xs font-mono"
          />
        </div>
        <ThemeColorPicker
          value={props.themeColor}
          onChange={onChange}
          label="Theme Accent Color"
          templateId={templateId}
          onApplyColor={onApplyThemeColor}
        />
        <div className="flex items-center justify-between pt-2">
          <span className="text-xs font-semibold text-foreground">Glassmorphism / Fixed Header</span>
          <label className="sb-toggle-wrapper">
            <input
              type="checkbox"
              checked={!!props.stickyGlass}
              onChange={(e) => onChange("stickyGlass", e.target.checked)}
              className="sb-toggle-checkbox"
            />
            <span className="sb-toggle-slider" />
          </label>
        </div>
      </div>
    );
  }

  // 📜 2. FOOTER CONTROLS
  if (sid === "footer" || sid.includes("foot")) {
    return (
      <div className="space-y-3.5">
        <div className="flex items-center justify-between p-2.5 rounded-lg border border-border/60 bg-muted/30">
          <span className="text-[11px] font-bold text-foreground">Footer Background</span>
          <InlineColorPicker
            value={props.footerBgColor}
            onChange={(c) => onChange("footerBgColor", c)}
            label="Footer Background Color"
            placeholder="BG"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Footer Brand Name"
            color={props.brandNameColor}
            onColorChange={(c) => onChange("brandNameColor", c)}
          />
          <input
            type="text"
            value={props.brandName || ""}
            onChange={(e) => onChange("brandName", e.target.value)}
            placeholder="e.g. Website Studio"
            className="sb-control-input font-bold"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Tagline / Mission Statement"
            color={props.taglineColor}
            onColorChange={(c) => onChange("taglineColor", c)}
          />
          <textarea
            rows={2}
            value={props.tagline || ""}
            onChange={(e) => onChange("tagline", e.target.value)}
            placeholder="e.g. Crafting exceptional digital experiences."
            className="sb-control-input resize-none text-xs"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Copyright Record"
            color={props.copyrightColor}
            onColorChange={(c) => onChange("copyrightColor", c)}
          />
          <input
            type="text"
            value={props.copyright || ""}
            onChange={(e) => onChange("copyright", e.target.value)}
            placeholder={`© ${new Date().getFullYear()} All rights reserved.`}
            className="sb-control-input text-xs"
          />
        </div>
        <ThemeColorPicker
          value={props.themeColor}
          onChange={onChange}
          label="Footer Accent Color"
          templateId={templateId}
          onApplyColor={onApplyThemeColor}
        />
      </div>
    );
  }

  // 📞 2b. CONTACT DETAILS / DIRECT REACH (Phone, Email, Address for info section)
  if (sid === "info" || sid.includes("reach") || (!props.hasForm && (props.phone || props.email || props.address))) {
    return (
      <div className="space-y-3.5">
        <div>
          <FieldLabelWithColor
            label="Section Title"
            color={props.titleColor}
            onColorChange={(c) => {
              onChange("titleColor", c);
              onChange("headlineColor", c);
            }}
          />
          <input
            type="text"
            value={props.title || props.headline || "Contact Information"}
            onChange={(e) => {
              onChange("title", e.target.value);
              onChange("headline", e.target.value);
            }}
            placeholder="Contact Information"
            className="sb-control-input font-bold"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Direct Phone Number"
            color={props.phoneColor}
            onColorChange={(c) => onChange("phoneColor", c)}
          />
          <input
            type="text"
            value={props.phone || ""}
            onChange={(e) => onChange("phone", e.target.value)}
            placeholder="e.g. +1 (555) 019-3388"
            className="sb-control-input text-xs font-mono"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Contact Email"
            color={props.emailColor}
            onColorChange={(c) => onChange("emailColor", c)}
          />
          <input
            type="email"
            value={props.email || ""}
            onChange={(e) => onChange("email", e.target.value)}
            placeholder="e.g. contact@company.com"
            className="sb-control-input text-xs"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Office Location / Address"
            color={props.addressColor}
            onColorChange={(c) => onChange("addressColor", c)}
          />
          <input
            type="text"
            value={props.address || ""}
            onChange={(e) => onChange("address", e.target.value)}
            placeholder="e.g. NY Brooklyn 28"
            className="sb-control-input text-xs"
          />
        </div>
        {Array.isArray(props.textItems) && props.textItems.length > 0 && (
          <div className="pt-2 border-t border-border/50">
            <div className="flex items-center justify-between mb-1.5">
              <label className="sb-control-label mb-0">Additional Info Texts ({props.textItems.length})</label>
              <button
                type="button"
                onClick={() => {
                  const lastItem = props.textItems[props.textItems.length - 1] || {};
                  const newItem = {
                    id: `text-${Date.now()}-${props.textItems.length}`,
                    label: lastItem.label || "<SPAN> TEXT",
                    text: `New content text #${props.textItems.length + 1}`,
                    originalText: "",
                    isNew: true
                  };
                  onChange("textItems", [...props.textItems, newItem]);
                }}
                className="flex items-center gap-1 text-[10px] font-bold text-pink-400 hover:text-pink-300 px-2 py-0.5 rounded-lg bg-pink-500/10 hover:bg-pink-500/20 transition-colors cursor-pointer"
                title="Add another text field with the same structure as the previous one"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Add Text</span>
              </button>
            </div>
            <div className="space-y-2">
              {props.textItems.map((ti, tIdx) => (
                <div key={ti.id || tIdx} className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="text-[10px] text-muted-foreground uppercase font-mono">{ti.label || `Text #${tIdx + 1}`}</label>
                    <div className="flex items-center gap-1.5">
                      <InlineColorPicker
                        value={ti.color}
                        onChange={(c) => {
                          const updated = [...props.textItems];
                          updated[tIdx] = { ...updated[tIdx], color: c };
                          onChange("textItems", updated);
                        }}
                        label={`${ti.label || "Text"} Color`}
                      />
                      <button
                        type="button"
                        onClick={() => {
                          const updated = props.textItems.filter((_, i) => i !== tIdx);
                          onChange("textItems", updated);
                        }}
                        className="p-1 text-muted-foreground hover:text-rose-400 hover:bg-rose-500/15 rounded transition-colors cursor-pointer"
                        title="Remove text"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </div>
                  </div>
                  <input
                    type="text"
                    value={ti.text || ""}
                    onChange={(e) => {
                      const updated = [...props.textItems];
                      updated[tIdx] = { ...updated[tIdx], text: e.target.value };
                      onChange("textItems", updated);
                    }}
                    placeholder={`Enter ${ti.label || "text"}...`}
                    className="sb-control-input text-xs"
                  />
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }

  // 📬 3. FORM / CONTACT CONTROLS
  const isFormSection = props.hasForm || sid === "contact" || sid.includes("contact") || sid.includes("lead") || sid.includes("inquir");
  if (isFormSection) {
    return (
      <div className="space-y-3.5">
        <div className="flex items-center justify-between p-2.5 rounded-lg border border-border/60 bg-muted/30">
          <span className="text-[11px] font-bold text-foreground">Section Background</span>
          <InlineColorPicker
            value={props.sectionBgColor}
            onChange={(c) => onChange("sectionBgColor", c)}
            label="Contact Section Background Color"
            placeholder="BG"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Form Headline"
            color={props.titleColor}
            onColorChange={(c) => {
              onChange("titleColor", c);
              onChange("headlineColor", c);
            }}
          />
          <input
            type="text"
            value={props.title || props.headline || ""}
            onChange={(e) => {
              onChange("title", e.target.value);
              onChange("headline", e.target.value);
            }}
            placeholder="e.g. Get in Touch"
            className="sb-control-input font-bold"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Form Subtitle / Instructions"
            color={props.subtitleColor}
            onColorChange={(c) => {
              onChange("subtitleColor", c);
              onChange("subheadlineColor", c);
            }}
          />
          <input
            type="text"
            value={props.subtitle || props.subheadline || ""}
            onChange={(e) => {
              onChange("subtitle", e.target.value);
              onChange("subheadline", e.target.value);
            }}
            placeholder="e.g. Leave a transmission or message below"
            className="sb-control-input text-xs"
          />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="sb-control-label">Name Placeholder</label>
            <input
              type="text"
              value={props.namePlaceholder || ""}
              onChange={(e) => onChange("namePlaceholder", e.target.value)}
              placeholder="Name"
              className="sb-control-input text-xs"
            />
          </div>
          <div>
            <label className="sb-control-label">Email Placeholder</label>
            <input
              type="text"
              value={props.emailPlaceholder || ""}
              onChange={(e) => onChange("emailPlaceholder", e.target.value)}
              placeholder="Email"
              className="sb-control-input text-xs"
            />
          </div>
        </div>
        <div>
          <label className="sb-control-label">Message Placeholder</label>
          <input
            type="text"
            value={props.messagePlaceholder || ""}
            onChange={(e) => onChange("messagePlaceholder", e.target.value)}
            placeholder="What are we building?"
            className="sb-control-input text-xs"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Submit Button Text"
            color={props.buttonColor}
            onColorChange={(c) => onChange("buttonColor", c)}
            bgColor={props.buttonBgColor}
            onBgColorChange={(c) => onChange("buttonBgColor", c)}
            bgLabel="Submit Button Background"
          />
          <input
            type="text"
            value={props.buttonText || ""}
            onChange={(e) => onChange("buttonText", e.target.value)}
            placeholder="e.g. Send Message"
            className="sb-control-input text-xs font-bold"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Contact Email"
            color={props.emailColor}
            onColorChange={(c) => onChange("emailColor", c)}
          />
          <input
            type="email"
            value={props.email || ""}
            onChange={(e) => onChange("email", e.target.value)}
            placeholder="contact@company.com"
            className="sb-control-input text-xs"
          />
        </div>

        {/* STRICT: Phone and Location inputs only if present in props */}
        {props.phone !== undefined && (
          <div>
            <FieldLabelWithColor
              label="Direct Phone"
              color={props.phoneColor}
              onColorChange={(c) => onChange("phoneColor", c)}
            />
            <input
              type="text"
              value={props.phone || ""}
              onChange={(e) => onChange("phone", e.target.value)}
              placeholder="Phone number"
              className="sb-control-input text-xs"
            />
          </div>
        )}
        {props.address !== undefined && (
          <div>
            <FieldLabelWithColor
              label="Office Location / Address"
              color={props.addressColor}
              onColorChange={(c) => onChange("addressColor", c)}
            />
            <input
              type="text"
              value={props.address || ""}
              onChange={(e) => onChange("address", e.target.value)}
              placeholder="Address"
              className="sb-control-input text-xs"
            />
          </div>
        )}
      </div>
    );
  }

  // 🗂️ 4. CARDS / SHOWCASE CONTROLS (Offerings, Services, Exhibits, Capabilities)
  let cardsList = [];
  if (Array.isArray(props.cards) && props.cards.length > 0) {
    cardsList = props.cards;
  } else {
    for (let i = 1; i <= 10; i++) {
      const t = props[`card${i}_title`] || props[`exhibit${i}_title`] || props[`s${i}Title`] || props[`entry${i}_title`];
      const d = props[`card${i}_desc`] || props[`exhibit${i}_desc`] || props[`s${i}Desc`] || props[`entry${i}_desc`] || props[`print${i}`];
      const tag = props[`card${i}_tag`] || props[`exhibit${i}_tag`] || props[`entry${i}_yr`];
      const st = props[`card${i}_stack`] || props[`exhibit${i}_stack`];
      const lk = props[`card${i}_link`] || props[`card${i}_href`] || props[`card${i}_url`];
      if (t || d || lk) {
        cardsList.push({ title: t || `Item #${i}`, desc: d || "", tag: tag || "", stack: st || "", link: lk || "", href: lk || "" });
      }
    }
  }

  if (cardsList.length > 0) {
    const updateCardItem = (cardIdx, field, val) => {
      const updated = cardsList.map((c, idx) => (idx === cardIdx ? { ...c, [field]: val } : c));
      onChange("cards", updated);
      onChange(`card${cardIdx + 1}_${field}`, val);
      if (field === "link" || field === "href" || field === "url") {
        onChange(`card${cardIdx + 1}_link`, val);
        onChange(`card${cardIdx + 1}_href`, val);
        onChange(`card${cardIdx + 1}_url`, val);
      }
      if (field === "title") {
        onChange(`exhibit${cardIdx + 1}_title`, val);
        onChange(`s${cardIdx + 1}Title`, val);
        onChange(`entry${cardIdx + 1}_title`, val);
      }
      if (field === "desc" || field === "description") {
        onChange(`exhibit${cardIdx + 1}_desc`, val);
        onChange(`s${cardIdx + 1}Desc`, val);
        onChange(`entry${cardIdx + 1}_desc`, val);
        onChange(`print${cardIdx + 1}`, val);
      }
      if (field === "tag") {
        onChange(`exhibit${cardIdx + 1}_tag`, val);
        onChange(`entry${cardIdx + 1}_yr`, val);
      }
      if (field === "stack") {
        onChange(`exhibit${cardIdx + 1}_stack`, val);
      }
      if (field === "titleColor") {
        onChange(`card${cardIdx + 1}_titleColor`, val);
      }
      if (field === "descColor") {
        onChange(`card${cardIdx + 1}_descColor`, val);
      }
      if (field === "tagColor") {
        onChange(`card${cardIdx + 1}_tagColor`, val);
      }
      if (field === "stackColor") {
        onChange(`card${cardIdx + 1}_stackColor`, val);
      }
      if (field === "boxColor") {
        onChange(`card${cardIdx + 1}_boxColor`, val);
      }
      if (field === "color") {
        onChange(`card${cardIdx + 1}_color`, val);
      }
    };

    const addCardItem = (cloneFromIdx = null) => {
      const sourceCard = (typeof cloneFromIdx === "number" && cardsList[cloneFromIdx])
        ? cardsList[cloneFromIdx]
        : (cardsList[cardsList.length - 1] || {});
      const newIdx = cardsList.length;

      // Duplicate the item structure with "the same with same" content so user can customize it
      const newCard = { ...sourceCard };
      newCard.tag = `Item #${newIdx + 1}`;
      if (sourceCard.title) {
        newCard.title = `${sourceCard.title}`;
      } else {
        newCard.title = `Item #${newIdx + 1}`;
      }
      if (sourceCard.desc || sourceCard.description) {
        newCard.desc = sourceCard.desc || sourceCard.description;
      }
      if (sourceCard.stack) {
        newCard.stack = sourceCard.stack;
      }
      if (sourceCard.link || sourceCard.href || sourceCard.url) {
        newCard.link = sourceCard.link || sourceCard.href || sourceCard.url;
        newCard.href = newCard.link;
      }
      if (sourceCard.tagColor) newCard.tagColor = sourceCard.tagColor;
      if (sourceCard.titleColor) newCard.titleColor = sourceCard.titleColor;
      if (sourceCard.descColor) newCard.descColor = sourceCard.descColor;
      if (sourceCard.stackColor) newCard.stackColor = sourceCard.stackColor;
      if (sourceCard.boxColor) newCard.boxColor = sourceCard.boxColor;
      if (sourceCard.color) newCard.color = sourceCard.color;

      const updated = [...cardsList, newCard];
      onChange("cards", updated);
      onChange(`card${newIdx + 1}_title`, newCard.title);
      onChange(`card${newIdx + 1}_desc`, newCard.desc || "");
      if (newCard.tag) onChange(`card${newIdx + 1}_tag`, newCard.tag);
      if (newCard.stack) onChange(`card${newIdx + 1}_stack`, newCard.stack);
      if (newCard.link) {
        onChange(`card${newIdx + 1}_link`, newCard.link);
        onChange(`card${newIdx + 1}_href`, newCard.link);
      }
      if (newCard.tagColor) onChange(`card${newIdx + 1}_tagColor`, newCard.tagColor);
      if (newCard.titleColor) onChange(`card${newIdx + 1}_titleColor`, newCard.titleColor);
      if (newCard.descColor) onChange(`card${newIdx + 1}_descColor`, newCard.descColor);
      if (newCard.stackColor) onChange(`card${newIdx + 1}_stackColor`, newCard.stackColor);
      if (newCard.boxColor) onChange(`card${newIdx + 1}_boxColor`, newCard.boxColor);
      if (newCard.color) onChange(`card${newIdx + 1}_color`, newCard.color);
    };

    const removeCardItem = (cardIdx) => {
      if (cardsList.length <= 1) return;
      const targetCard = cardsList[cardIdx];
      if (onRemoveCard && targetCard) {
        onRemoveCard(sectionId, cardIdx, targetCard);
        return;
      }
      const updated = cardsList.filter((_, idx) => idx !== cardIdx);
      onChange("cards", updated);
    };

    return (
      <div className="space-y-4">
        <div>
          <FieldLabelWithColor
            label="Section Title"
            color={props.titleColor}
            onColorChange={(c) => {
              onChange("titleColor", c);
              onChange("headlineColor", c);
              onChange("sectionTitleColor", c);
            }}
          />
          <input
            type="text"
            value={props.title || props.headline || props.sectionTitle || ""}
            onChange={(e) => {
              onChange("title", e.target.value);
              onChange("headline", e.target.value);
              onChange("sectionTitle", e.target.value);
            }}
            placeholder="Section Title"
            className="sb-control-input font-bold"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Section Subtitle"
            color={props.subtitleColor}
            onColorChange={(c) => {
              onChange("subtitleColor", c);
              onChange("subheadlineColor", c);
              onChange("sectionSubtitleColor", c);
            }}
          />
          <input
            type="text"
            value={props.subtitle || props.subheadline || props.sectionSubtitle || ""}
            onChange={(e) => {
              onChange("subtitle", e.target.value);
              onChange("subheadline", e.target.value);
              onChange("sectionSubtitle", e.target.value);
            }}
            placeholder="Subtitle"
            className="sb-control-input text-xs"
          />
        </div>

        {/* Dynamic Cards Editor */}
        <div className="space-y-3 pt-2">
          <div className="flex items-center justify-between">
            <label className="sb-control-label mb-0">
              Content Cards &amp; Items ({cardsList.length})
            </label>
            <button
              type="button"
              onClick={addCardItem}
              className="flex items-center gap-1 text-[10px] font-bold text-primary hover:opacity-90 px-2 py-0.5 rounded-lg bg-primary/10 hover:bg-primary/20 transition-colors cursor-pointer"
              title="Add another card with the same structure as the previous one"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Item</span>
            </button>
          </div>

          {cardsList.map((card, idx) => (
            <div key={idx} className="p-3.5 rounded-xl border border-border bg-card shadow-sm space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono font-bold uppercase text-primary block tracking-wider">
                  {card.tag || `Item #${idx + 1}`}
                </span>
                <div className="flex items-center gap-1.5">
                  <InlineColorPicker
                    value={card.boxColor}
                    onChange={(c) => updateCardItem(idx, "boxColor", c)}
                    label="Box Background"
                    placeholder="Box BG"
                  />
                  <InlineColorPicker
                    value={card.color}
                    onChange={(c) => updateCardItem(idx, "color", c)}
                    label="Card Text Color"
                    placeholder="Text"
                  />
                  <button
                    type="button"
                    onClick={() => addCardItem(idx)}
                    className="p-1 rounded text-muted-foreground hover:text-primary hover:bg-primary/10 transition-colors cursor-pointer"
                    title={`Duplicate / Clone item #${idx + 1} with same structure`}
                  >
                    <Copy className="w-3.5 h-3.5" />
                  </button>
                  {cardsList.length > 1 && (
                    <button
                      type="button"
                      onClick={() => removeCardItem(idx)}
                      className="p-1 rounded text-muted-foreground hover:text-rose-500 hover:bg-rose-500/10 transition-colors cursor-pointer"
                      title={`Delete item #${idx + 1}`}
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
              {card.tag !== undefined && (
                <div>
                  <FieldLabelWithColor
                    label="Badge / Tag"
                    color={card.tagColor}
                    onColorChange={(c) => updateCardItem(idx, "tagColor", c)}
                  />
                  <input
                    type="text"
                    value={card.tag || ""}
                    onChange={(e) => updateCardItem(idx, "tag", e.target.value)}
                    placeholder="e.g. EXHIBIT A · 2024"
                    className="sb-control-input text-xs font-mono"
                  />
                </div>
              )}
              <div>
                <FieldLabelWithColor
                  label="Title"
                  color={card.titleColor}
                  onColorChange={(c) => updateCardItem(idx, "titleColor", c)}
                />
                <input
                  type="text"
                  value={card.title || ""}
                  onChange={(e) => updateCardItem(idx, "title", e.target.value)}
                  placeholder="Card Title"
                  className="sb-control-input text-xs font-bold"
                />
              </div>
              {card.stack !== undefined && (
                <div>
                  <FieldLabelWithColor
                    label="Tech Stack / Category"
                    color={card.stackColor}
                    onColorChange={(c) => updateCardItem(idx, "stackColor", c)}
                  />
                  <input
                    type="text"
                    value={card.stack || ""}
                    onChange={(e) => updateCardItem(idx, "stack", e.target.value)}
                    placeholder="e.g. React · TypeScript · Node"
                    className="sb-control-input text-xs font-mono"
                  />
                </div>
              )}
              <div>
                <FieldLabelWithColor
                  label="Description"
                  color={card.descColor}
                  onColorChange={(c) => updateCardItem(idx, "descColor", c)}
                />
                <textarea
                  rows={2}
                  value={card.desc || card.description || ""}
                  onChange={(e) => updateCardItem(idx, "desc", e.target.value)}
                  placeholder="Card description..."
                  className="sb-control-input text-xs resize-none leading-relaxed"
                />
              </div>
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="sb-control-label mb-0 flex items-center gap-1.5">
                    <Link2 className="w-3.5 h-3.5 text-pink-400" />
                    <span>Card Link / Target URL</span>
                  </label>
                  {(card.link || card.href || card.url) ? (
                    <span className="text-[10px] font-mono text-emerald-400 flex items-center gap-0.5">
                      <ExternalLink className="w-2.5 h-2.5" /> active link
                    </span>
                  ) : (
                    <span className="text-[10px] text-muted-foreground">optional link</span>
                  )}
                </div>
                <input
                  type="text"
                  value={card.link || card.href || card.url || ""}
                  onChange={(e) => {
                    const val = e.target.value;
                    updateCardItem(idx, "link", val);
                    updateCardItem(idx, "href", val);
                  }}
                  placeholder="e.g. #contact, /details, /pricing, https://..."
                  className="sb-control-input text-xs font-mono"
                />
              </div>
              {/* Extra dynamic fields if previous item had other custom properties */}
              {Object.keys(card).filter((k) => !["tag", "title", "stack", "desc", "description", "link", "href", "url"].includes(k)).map((extraKey) => (
                <div key={extraKey}>
                  <label className="sb-control-label capitalize">{extraKey.replace(/([A-Z])/g, " $1")}</label>
                  <input
                    type="text"
                    value={card[extraKey] || ""}
                    onChange={(e) => updateCardItem(idx, extraKey, e.target.value)}
                    placeholder={`Enter ${extraKey}...`}
                    className="sb-control-input text-xs"
                  />
                </div>
              ))}
            </div>
          ))}

          <button
            type="button"
            onClick={() => addCardItem()}
            className="w-full py-2 px-3 rounded-xl border-2 border-dashed border-border hover:border-pink-500/50 hover:bg-pink-500/5 text-xs font-bold text-muted-foreground hover:text-pink-400 flex items-center justify-center gap-1.5 transition-all cursor-pointer"
            title="Add another item with the same structure and styling"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>+ Add Another Item (Same Structure)</span>
          </button>

          {Array.isArray(sectionRemovedCards) && sectionRemovedCards.length > 0 && onRestoreCard && (
            <div className="pt-2 space-y-1.5">
              <span className="text-[10px] font-bold uppercase tracking-wider text-amber-500 block">
                Removed Items ({sectionRemovedCards.length})
              </span>
              {sectionRemovedCards.map((rc) => {
                const isRestoringCard = restoringItemId === `card:${rc.id}`;
                return (
                  <div
                    key={rc.id}
                    className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg border border-amber-500/25 bg-amber-500/5"
                  >
                    <span className="text-[11px] font-medium truncate text-foreground/85">
                      {rc.title || "Untitled Item"}
                    </span>
                    <button
                      type="button"
                      disabled={Boolean(restoringItemId)}
                      onClick={() => onRestoreCard(rc.id, rc.title)}
                      className="flex items-center gap-1 px-2 py-0.5 rounded bg-amber-500/15 hover:bg-amber-500/25 text-amber-500 text-[10px] font-bold shrink-0 cursor-pointer disabled:opacity-50"
                    >
                      <RotateCcw className={`w-2.5 h-2.5 ${isRestoringCard ? "animate-spin" : ""}`} />
                      <span>{isRestoringCard ? "..." : "Restore"}</span>
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Dynamic Section Tabs / Pills (e.g. Experience / Education) */}
        {Array.isArray(props.tabs) && props.tabs.length > 0 && (
          <div className="p-3.5 rounded-xl border border-border/80 bg-card/60 space-y-2 mt-2">
            <div className="flex items-center justify-between">
              <label className="sb-control-label mb-0">Navigation Tabs ({props.tabs.length})</label>
              <button
                type="button"
                onClick={() => onChange("tabs", [...props.tabs, "New Tab"])}
                className="flex items-center gap-1 text-[10px] font-bold text-pink-400 hover:text-pink-300 px-2 py-0.5 rounded-lg bg-pink-500/10 hover:bg-pink-500/20"
              >
                <Plus className="w-3 h-3" /> Add Tab
              </button>
            </div>
            <div className="space-y-1.5">
              {props.tabs.map((tabText, tIdx) => (
                <div key={tIdx} className="flex items-center gap-1.5">
                  <span className="text-[10px] font-mono text-muted-foreground w-4 text-right flex-shrink-0">{tIdx + 1}</span>
                  <input
                    type="text"
                    value={tabText}
                    onChange={(e) => {
                      const updated = [...props.tabs];
                      updated[tIdx] = e.target.value;
                      onChange("tabs", updated);
                    }}
                    className="sb-control-input text-xs flex-1"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      const updated = props.tabs.filter((_, i) => i !== tIdx);
                      onChange("tabs", updated);
                    }}
                    className="p-1 text-rose-400 hover:bg-rose-500/15 rounded"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Category Filters (e.g. All, Web Design, UI/UX, Graphic Design) */}
        {Array.isArray(props.filters) && props.filters.length > 0 && (
          <div className="p-3.5 rounded-xl border border-border/80 bg-card/60 space-y-2 mt-2">
            <div className="flex items-center justify-between">
              <label className="sb-control-label mb-0">Category Filters ({props.filters.length})</label>
              <button
                type="button"
                onClick={() => onChange("filters", [...props.filters, "NEW FILTER"])}
                className="flex items-center gap-1 text-[10px] font-bold text-pink-400 hover:text-pink-300 px-2 py-0.5 rounded-lg bg-pink-500/10 hover:bg-pink-500/20"
              >
                <Plus className="w-3 h-3" /> Add Filter
              </button>
            </div>
            <div className="space-y-1.5">
              {props.filters.map((fltText, fIdx) => (
                <div key={fIdx} className="flex items-center gap-1.5">
                  <span className="text-[10px] font-mono text-muted-foreground w-4 text-right flex-shrink-0">{fIdx + 1}</span>
                  <input
                    type="text"
                    value={fltText}
                    onChange={(e) => {
                      const updated = [...props.filters];
                      updated[fIdx] = e.target.value;
                      onChange("filters", updated);
                    }}
                    className="sb-control-input text-xs flex-1 uppercase"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      const updated = props.filters.filter((_, i) => i !== fIdx);
                      onChange("filters", updated);
                    }}
                    className="p-1 text-rose-400 hover:bg-rose-500/15 rounded"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Social Links List */}
        {Array.isArray(props.socialLinks) && props.socialLinks.length > 0 && (
          <div className="p-3.5 rounded-xl border border-border/80 bg-card/60 space-y-2 mt-2">
            <label className="sb-control-label mb-0">Social Network Channels ({props.socialLinks.length})</label>
            <div className="space-y-2">
              {props.socialLinks.map((soc, sIdx) => (
                <div key={sIdx} className="grid grid-cols-2 gap-2">
                  <input
                    type="text"
                    value={soc.platform || ""}
                    onChange={(e) => {
                      const updated = [...props.socialLinks];
                      updated[sIdx] = { ...updated[sIdx], platform: e.target.value };
                      onChange("socialLinks", updated);
                    }}
                    placeholder="Platform"
                    className="sb-control-input text-xs font-bold"
                  />
                  <input
                    type="text"
                    value={soc.url || ""}
                    onChange={(e) => {
                      const updated = [...props.socialLinks];
                      updated[sIdx] = { ...updated[sIdx], url: e.target.value };
                      onChange("socialLinks", updated);
                    }}
                    placeholder="URL (e.g. # or https://...)"
                    className="sb-control-input text-xs font-mono"
                  />
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Universal Extra Template Text Items (100% Text Capture) */}
        {Array.isArray(props.textItems) && props.textItems.length > 0 && (
          <div className="p-3.5 rounded-xl border border-border/80 bg-card/60 space-y-2 mt-2">
            <div className="flex items-center justify-between">
              <label className="sb-control-label mb-0">Additional Template Texts ({props.textItems.length})</label>
              <button
                type="button"
                onClick={() => {
                  const lastItem = props.textItems[props.textItems.length - 1] || {};
                  const newItem = {
                    id: `text-${Date.now()}-${props.textItems.length}`,
                    label: lastItem.label || "<SPAN> TEXT",
                    text: `New content text #${props.textItems.length + 1}`,
                    originalText: "",
                    isNew: true
                  };
                  onChange("textItems", [...props.textItems, newItem]);
                }}
                className="flex items-center gap-1 text-[10px] font-bold text-pink-400 hover:text-pink-300 px-2 py-0.5 rounded-lg bg-pink-500/10 hover:bg-pink-500/20 transition-colors cursor-pointer"
                title="Add another text field with the same structure as the previous one"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Add Text</span>
              </button>
            </div>
            <div className="space-y-2">
              {props.textItems.map((ti, tIdx) => (
                <div key={ti.id || tIdx} className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="text-[10px] text-muted-foreground uppercase font-mono">{ti.label || `Text #${tIdx + 1}`}</label>
                    <div className="flex items-center gap-1.5">
                      <InlineColorPicker
                        value={ti.color}
                        onChange={(c) => {
                          const updated = [...props.textItems];
                          updated[tIdx] = { ...updated[tIdx], color: c };
                          onChange("textItems", updated);
                        }}
                        label={`${ti.label || "Text"} Color`}
                      />
                      <button
                        type="button"
                        onClick={() => {
                          const updated = props.textItems.filter((_, i) => i !== tIdx);
                          onChange("textItems", updated);
                        }}
                        className="p-1 text-muted-foreground hover:text-rose-400 hover:bg-rose-500/15 rounded transition-colors cursor-pointer"
                        title="Remove text"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </div>
                  </div>
                  <input
                    type="text"
                    value={ti.text || ""}
                    onChange={(e) => {
                      const updated = [...props.textItems];
                      updated[tIdx] = { ...updated[tIdx], text: e.target.value };
                      onChange("textItems", updated);
                    }}
                    placeholder={`Enter ${ti.label || "text"}...`}
                    className="sb-control-input text-xs"
                  />
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }

  // ⚡ 5. HERO / IDENTITY / HOME CONTROLS
  const isHero = sid === "hero" || sid === "home" || Boolean(props.role || props.yearsActive || props.status || props.stat1Value);
  if (isHero) {
    return (
      <div className="space-y-3.5">
        <div className="flex items-center justify-between p-2.5 rounded-lg border border-border/60 bg-muted/30">
          <span className="text-[11px] font-bold text-foreground">Section Background</span>
          <InlineColorPicker
            value={props.sectionBgColor}
            onChange={(c) => onChange("sectionBgColor", c)}
            label="Hero Section Background Color"
            placeholder="BG"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Top Pill Badge Text"
            color={props.badgeColor}
            onColorChange={(c) => onChange("badgeColor", c)}
            bgColor={props.badgeBgColor}
            onBgColorChange={(c) => onChange("badgeBgColor", c)}
            bgLabel="Badge Background"
          />
          <input
            type="text"
            value={props.badgeText || ""}
            onChange={(e) => onChange("badgeText", e.target.value)}
            placeholder="e.g. STATUS: ACTIVE"
            className="sb-control-input text-xs text-pink-400 font-mono"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Main Headline"
            color={props.headlineColor}
            onColorChange={(c) => {
              onChange("headlineColor", c);
              onChange("titleColor", c);
            }}
          />
          <input
            type="text"
            value={props.headline || props.title || ""}
            onChange={(e) => {
              onChange("headline", e.target.value);
              onChange("title", e.target.value);
            }}
            placeholder="Main Headline"
            className="sb-control-input font-bold text-base"
          />
        </div>
        <div>
          <FieldLabelWithColor
            label="Narrative Story / Bio"
            color={props.storyColor || props.subheadlineColor}
            onColorChange={(c) => {
              onChange("storyColor", c);
              onChange("subheadlineColor", c);
              onChange("descriptionColor", c);
              onChange("subtitleColor", c);
            }}
          />
          <textarea
            rows={4}
            value={props.subheadline || props.description || props.story || ""}
            onChange={(e) => {
              onChange("subheadline", e.target.value);
              onChange("description", e.target.value);
              onChange("story", e.target.value);
            }}
            placeholder="Detailed narrative or bio description..."
            className="sb-control-input resize-none text-xs leading-relaxed"
          />
        </div>

        {/* Role, Years, Status (if present) */}
        {(props.role !== undefined || props.yearsActive !== undefined || props.status !== undefined) && (
          <div className="grid grid-cols-3 gap-2">
            <div>
              <FieldLabelWithColor
                label="Role"
                color={props.roleColor}
                onColorChange={(c) => onChange("roleColor", c)}
              />
              <input
                type="text"
                value={props.role || ""}
                onChange={(e) => onChange("role", e.target.value)}
                placeholder="Role"
                className="sb-control-input text-xs"
              />
            </div>
            <div>
              <label className="sb-control-label">Years Active</label>
              <input
                type="text"
                value={props.yearsActive || ""}
                onChange={(e) => onChange("yearsActive", e.target.value)}
                placeholder="07"
                className="sb-control-input text-xs font-mono"
              />
            </div>
            <div>
              <FieldLabelWithColor
                label="Status"
                color={props.statusColor}
                onColorChange={(c) => onChange("statusColor", c)}
              />
              <input
                type="text"
                value={props.status || ""}
                onChange={(e) => onChange("status", e.target.value)}
                placeholder="Active"
                className="sb-control-input text-xs text-emerald-400 font-bold"
              />
            </div>
          </div>
        )}

        {/* Buttons */}
        <div className="grid grid-cols-2 gap-2">
          <div>
            <FieldLabelWithColor
              label="Primary Button"
              color={props.ctaColor}
              onColorChange={(c) => {
                onChange("ctaColor", c);
                onChange("primaryCtaColor", c);
              }}
              bgColor={props.ctaBgColor || props.primaryCtaBgColor}
              onBgColorChange={(c) => {
                onChange("ctaBgColor", c);
                onChange("primaryCtaBgColor", c);
              }}
              bgLabel="Primary Button Background"
            />
            <input
              type="text"
              value={props.primaryCta || props.ctaText || ""}
              onChange={(e) => {
                onChange("primaryCta", e.target.value);
                onChange("ctaText", e.target.value);
              }}
              placeholder="Primary CTA"
              className="sb-control-input text-xs"
            />
          </div>
          <div>
            <FieldLabelWithColor
              label="Secondary Button"
              color={props.secondaryCtaColor}
              onColorChange={(c) => onChange("secondaryCtaColor", c)}
              bgColor={props.secondaryCtaBgColor}
              onBgColorChange={(c) => onChange("secondaryCtaBgColor", c)}
              bgLabel="Secondary Button Background"
            />
            <input
              type="text"
              value={props.secondaryCta || ""}
              onChange={(e) => onChange("secondaryCta", e.target.value)}
              placeholder="Secondary CTA"
              className="sb-control-input text-xs"
            />
          </div>
        </div>

        {/* Button Links */}
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="sb-control-label flex items-center gap-1">
              <Link2 className="w-3 h-3 text-pink-400" />
              <span>Primary Link</span>
            </label>
            <input
              type="text"
              value={props.primaryCtaLink || props.ctaLink || ""}
              onChange={(e) => {
                onChange("primaryCtaLink", e.target.value);
                onChange("ctaLink", e.target.value);
              }}
              placeholder="e.g. #contact, /demo"
              className="sb-control-input text-xs font-mono"
            />
          </div>
          <div>
            <label className="sb-control-label flex items-center gap-1">
              <Link2 className="w-3 h-3 text-pink-400" />
              <span>Secondary Link</span>
            </label>
            <input
              type="text"
              value={props.secondaryCtaLink || ""}
              onChange={(e) => onChange("secondaryCtaLink", e.target.value)}
              placeholder="e.g. #pricing, /about"
              className="sb-control-input text-xs font-mono"
            />
          </div>
        </div>

        <ThemeColorPicker
          value={props.themeColor}
          onChange={onChange}
          label="Hero Button & Accent Color"
          templateId={templateId}
          onApplyColor={onApplyThemeColor}
        />

        {/* Stats */}
        {(props.stat1Value !== undefined || props.stat2Value !== undefined) && (
          <div className="grid grid-cols-2 gap-2 pt-2">
            <div>
              <FieldLabelWithColor
                label="Stat 1"
                color={props.stat1Color || props.statColor}
                onColorChange={(c) => onChange("statColor", c)}
              />
              <input
                type="text"
                value={props.stat1Value || ""}
                onChange={(e) => onChange("stat1Value", e.target.value)}
                placeholder="Value"
                className="sb-control-input text-xs mb-1"
              />
              <input
                type="text"
                value={props.stat1Label || ""}
                onChange={(e) => onChange("stat1Label", e.target.value)}
                placeholder="Label"
                className="sb-control-input text-xs"
              />
            </div>
            <div>
              <FieldLabelWithColor
                label="Stat 2"
                color={props.stat2Color || props.statColor}
                onColorChange={(c) => onChange("statColor", c)}
              />
              <input
                type="text"
                value={props.stat2Value || ""}
                onChange={(e) => onChange("stat2Value", e.target.value)}
                placeholder="Value"
                className="sb-control-input text-xs mb-1"
              />
              <input
                type="text"
                value={props.stat2Label || ""}
                onChange={(e) => onChange("stat2Label", e.target.value)}
                placeholder="Label"
                className="sb-control-input text-xs"
              />
            </div>
          </div>
        )}
      </div>
    );
  }

  // 📄 6. GENERAL CONTENT / ABOUT / STORY CONTROLS
  return (
    <div className="space-y-3.5">
      <div className="flex items-center justify-between p-2.5 rounded-lg border border-border/60 bg-muted/30">
        <span className="text-[11px] font-bold text-foreground">Section Background</span>
        <InlineColorPicker
          value={props.sectionBgColor}
          onChange={(c) => onChange("sectionBgColor", c)}
          label="Section Background Color"
          placeholder="BG"
        />
      </div>
      <div>
        <FieldLabelWithColor
          label="Badge Text"
          color={props.badgeColor}
          onColorChange={(c) => onChange("badgeColor", c)}
          bgColor={props.badgeBgColor}
          onBgColorChange={(c) => onChange("badgeBgColor", c)}
          bgLabel="Badge Background"
        />
        <input
          type="text"
          value={props.badgeText || ""}
          onChange={(e) => onChange("badgeText", e.target.value)}
          placeholder="Badge / Tag"
          className="sb-control-input text-xs"
        />
      </div>
      <div>
        <FieldLabelWithColor
          label="Component Title"
          color={props.titleColor}
          onColorChange={(c) => {
            onChange("titleColor", c);
            onChange("headlineColor", c);
          }}
        />
        <input
          type="text"
          value={props.title || props.headline || ""}
          onChange={(e) => {
            onChange("title", e.target.value);
            onChange("headline", e.target.value);
          }}
          placeholder="Section Title"
          className="sb-control-input font-bold"
        />
      </div>
      <div>
        <FieldLabelWithColor
          label="Subtitle / Hook"
          color={props.subtitleColor}
          onColorChange={(c) => {
            onChange("subtitleColor", c);
            onChange("subheadlineColor", c);
          }}
        />
        <input
          type="text"
          value={props.subtitle || props.subheadline || ""}
          onChange={(e) => {
            onChange("subtitle", e.target.value);
            onChange("subheadline", e.target.value);
          }}
          placeholder="e.g. 8 Years of experience building the web."
          className="sb-control-input text-xs"
        />
      </div>
      <div>
        <FieldLabelWithColor
          label="Description / Bio Narrative"
          color={props.storyColor}
          onColorChange={(c) => {
            onChange("storyColor", c);
            onChange("descriptionColor", c);
          }}
        />
        <textarea
          rows={5}
          value={props.story || props.description || ""}
          onChange={(e) => {
            onChange("story", e.target.value);
            onChange("description", e.target.value);
          }}
          placeholder="Detailed narrative or bio story..."
          className="sb-control-input resize-none leading-relaxed text-xs"
        />
      </div>
      {props.mission !== undefined && (
        <div>
          <FieldLabelWithColor
            label="Mission Statement"
            color={props.missionColor}
            onColorChange={(c) => onChange("missionColor", c)}
          />
          <textarea
            rows={2}
            value={props.mission || ""}
            onChange={(e) => onChange("mission", e.target.value)}
            placeholder="Mission statement..."
            className="sb-control-input resize-none text-xs"
          />
        </div>
      )}
      {props.teamCount !== undefined && (
        <div>
          <label className="sb-control-label">Team Scale</label>
          <input
            type="text"
            value={props.teamCount || ""}
            onChange={(e) => onChange("teamCount", e.target.value)}
            placeholder="e.g. 24 Engineers"
            className="sb-control-input text-xs"
          />
        </div>
      )}
      {props.ctaText !== undefined && (
        <div className="space-y-2">
          <div>
            <FieldLabelWithColor
              label="Button CTA"
              color={props.ctaColor}
              onColorChange={(c) => onChange("ctaColor", c)}
              bgColor={props.ctaBgColor}
              onBgColorChange={(c) => onChange("ctaBgColor", c)}
              bgLabel="Button Background"
            />
            <input
              type="text"
              value={props.ctaText || ""}
              onChange={(e) => onChange("ctaText", e.target.value)}
              placeholder="e.g. Learn More"
              className="sb-control-input text-xs font-bold"
            />
          </div>
          <div>
            <label className="sb-control-label flex items-center gap-1">
              <Link2 className="w-3 h-3 text-pink-400" />
              <span>Button Link / Target</span>
            </label>
            <input
              type="text"
              value={props.ctaLink || props.primaryCtaLink || ""}
              onChange={(e) => {
                onChange("ctaLink", e.target.value);
                onChange("primaryCtaLink", e.target.value);
              }}
              placeholder="e.g. #contact or /about"
              className="sb-control-input text-xs font-mono"
            />
          </div>
        </div>
      )}

      {/* Dynamic Section Tabs / Pills (if present) */}
      {Array.isArray(props.tabs) && props.tabs.length > 0 && (
        <div className="p-3.5 rounded-xl border border-border/80 bg-card/60 space-y-2 mt-2">
          <div className="flex items-center justify-between">
            <label className="sb-control-label mb-0">Navigation Tabs ({props.tabs.length})</label>
            <button
              type="button"
              onClick={() => onChange("tabs", [...props.tabs, "New Tab"])}
              className="flex items-center gap-1 text-[10px] font-bold text-pink-400 hover:text-pink-300 px-2 py-0.5 rounded-lg bg-pink-500/10 hover:bg-pink-500/20"
            >
              <Plus className="w-3 h-3" /> Add Tab
            </button>
          </div>
          <div className="space-y-1.5">
            {props.tabs.map((tabText, tIdx) => (
              <div key={tIdx} className="flex items-center gap-1.5">
                <span className="text-[10px] font-mono text-muted-foreground w-4 text-right flex-shrink-0">{tIdx + 1}</span>
                <input
                  type="text"
                  value={tabText}
                  onChange={(e) => {
                    const updated = [...props.tabs];
                    updated[tIdx] = e.target.value;
                    onChange("tabs", updated);
                  }}
                  className="sb-control-input text-xs flex-1"
                />
                <button
                  type="button"
                  onClick={() => {
                    const updated = props.tabs.filter((_, i) => i !== tIdx);
                    onChange("tabs", updated);
                  }}
                  className="p-1 text-rose-400 hover:bg-rose-500/15 rounded"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Category Filters (if present) */}
      {Array.isArray(props.filters) && props.filters.length > 0 && (
        <div className="p-3.5 rounded-xl border border-border/80 bg-card/60 space-y-2 mt-2">
          <div className="flex items-center justify-between">
            <label className="sb-control-label mb-0">Category Filters ({props.filters.length})</label>
            <button
              type="button"
              onClick={() => onChange("filters", [...props.filters, "NEW FILTER"])}
              className="flex items-center gap-1 text-[10px] font-bold text-pink-400 hover:text-pink-300 px-2 py-0.5 rounded-lg bg-pink-500/10 hover:bg-pink-500/20"
            >
              <Plus className="w-3 h-3" /> Add Filter
            </button>
          </div>
          <div className="space-y-1.5">
            {props.filters.map((fltText, fIdx) => (
              <div key={fIdx} className="flex items-center gap-1.5">
                <span className="text-[10px] font-mono text-muted-foreground w-4 text-right flex-shrink-0">{fIdx + 1}</span>
                <input
                  type="text"
                  value={fltText}
                  onChange={(e) => {
                    const updated = [...props.filters];
                    updated[fIdx] = e.target.value;
                    onChange("filters", updated);
                  }}
                  className="sb-control-input text-xs flex-1 uppercase"
                />
                <button
                  type="button"
                  onClick={() => {
                    const updated = props.filters.filter((_, i) => i !== fIdx);
                    onChange("filters", updated);
                  }}
                  className="p-1 text-rose-400 hover:bg-rose-500/15 rounded"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Social Links (if present) */}
      {Array.isArray(props.socialLinks) && props.socialLinks.length > 0 && (
        <div className="p-3.5 rounded-xl border border-border/80 bg-card/60 space-y-2 mt-2">
          <label className="sb-control-label mb-0">Social Network Channels ({props.socialLinks.length})</label>
          <div className="space-y-2">
            {props.socialLinks.map((soc, sIdx) => (
              <div key={sIdx} className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  value={soc.platform || ""}
                  onChange={(e) => {
                    const updated = [...props.socialLinks];
                    updated[sIdx] = { ...updated[sIdx], platform: e.target.value };
                    onChange("socialLinks", updated);
                  }}
                  placeholder="Platform"
                  className="sb-control-input text-xs font-bold"
                />
                <input
                  type="text"
                  value={soc.url || ""}
                  onChange={(e) => {
                    const updated = [...props.socialLinks];
                    updated[sIdx] = { ...updated[sIdx], url: e.target.value };
                    onChange("socialLinks", updated);
                  }}
                  placeholder="URL (e.g. # or https://...)"
                  className="sb-control-input text-xs font-mono"
                />
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Universal Extra Template Text Items (100% Text Capture) */}
      {Array.isArray(props.textItems) && props.textItems.length > 0 && (
        <div className="p-3.5 rounded-xl border border-border/80 bg-card/60 space-y-2 mt-2">
          <div className="flex items-center justify-between">
            <label className="sb-control-label mb-0">Additional Template Texts ({props.textItems.length})</label>
            <button
              type="button"
              onClick={() => {
                const lastItem = props.textItems[props.textItems.length - 1] || {};
                const newItem = {
                  id: `text-${Date.now()}-${props.textItems.length}`,
                  label: lastItem.label || "<SPAN> TEXT",
                  text: lastItem.text || `Item #${props.textItems.length + 1}`,
                  originalText: ""
                };
                onChange("textItems", [...props.textItems, newItem]);
              }}
              className="flex items-center gap-1 text-[10px] font-bold text-pink-400 hover:text-pink-300 px-2 py-0.5 rounded-lg bg-pink-500/10 hover:bg-pink-500/20 transition-colors cursor-pointer"
              title="Add another text field with the same structure as the previous one"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Text</span>
            </button>
          </div>
          <div className="space-y-2">
            {props.textItems.map((ti, tIdx) => (
              <div key={ti.id || tIdx} className="space-y-1">
                <div className="flex items-center justify-between">
                  <label className="text-[10px] text-muted-foreground uppercase font-mono">{ti.label || `Text #${tIdx + 1}`}</label>
                  <div className="flex items-center gap-1.5">
                    <InlineColorPicker
                      value={ti.color}
                      onChange={(c) => {
                        const updated = [...props.textItems];
                        updated[tIdx] = { ...updated[tIdx], color: c };
                        onChange("textItems", updated);
                      }}
                      label={`${ti.label || "Text"} Color`}
                    />
                    <button
                      type="button"
                      onClick={() => {
                        const updated = props.textItems.filter((_, i) => i !== tIdx);
                        onChange("textItems", updated);
                      }}
                      className="p-1 text-muted-foreground hover:text-rose-400 hover:bg-rose-500/15 rounded transition-colors cursor-pointer"
                      title="Remove text"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </div>
                </div>
                <input
                  type="text"
                  value={ti.text || ""}
                  onChange={(e) => {
                    const updated = [...props.textItems];
                    updated[tIdx] = { ...updated[tIdx], text: e.target.value };
                    onChange("textItems", updated);
                  }}
                  placeholder={`Enter ${ti.label || "text"}...`}
                  className="sb-control-input text-xs"
                />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
