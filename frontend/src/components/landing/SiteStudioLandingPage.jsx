"use client";

import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Lenis from "lenis";
import { ShoppingBag, ArrowUpRight } from "lucide-react";
import { useAppUser } from "../../lib/auth.jsx";
import { api } from "../../lib/api.js";
import { SiteStudioLogoIcon } from "../layout/SiteStudioLogo";
import Navbar from "../layout/Navbar";
import AiArchitecture3D from "./AiArchitecture3D";
import imgBurgerTemplate from "../../Imgs/4620127.jpg";
import imgHealthTemplate from "../../Imgs/6242609.jpg";
import imgFutureTech from "../../Imgs/future-visions-business-technology-concept.jpg";
import imgAiHandshake from "../../Imgs/ai-background-business-technology-digital-transformation.jpg";
import imgWebDesign from "../../Imgs/web-design-concepts-with-blurred-background.jpg";
import "./Studio.css";

gsap.registerPlugin(ScrollTrigger);

const CDN = "https://cdn.prod.website-files.com/6ab10c6812c9a26ecd26fe6f/";
const BLOG_CDN = "https://cdn.prod.website-files.com/6ab11a77c9b7b1d2579e9839/";
const VIDEO_CTRL_PAUSE = "https://cdn.prod.website-files.com/6022af993a6b2191db3ed10c/628299f8aa233b83918e24fd_Pause.svg";
const VIDEO_CTRL_PLAY = "https://cdn.prod.website-files.com/6022af993a6b2191db3ed10c/628298b20ae0236682d4b87f_Play-24.svg";

const SCRAMBLE_CHARS = "!<>-_\\/[]{}=+*^?#@$%&";
const SCRAMBLE_BAND = 3;

const HERO_HEADING_WORDS = ["Design,", "customize,", "and", "launch", "intelligent", "websites", "fast"];
const HERO_SUBTEXT_WORDS =
  "Discover production Next.js, React, Vue, and HTML templates, personalize brand copy with Site Studio Smart Fill, and deploy live in seconds.".split(" ");

const LOADER_IMAGES = {
  1: {
    src: imgBurgerTemplate,
    alt: "Burger Resto dark and amber landing page template showcase",
  },
  2: {
    src: imgFutureTech,
    alt: "Analyst reviewing live analytics and developer workflows on dual display",
  },
  3: {
    src: imgHealthTemplate,
    alt: "Healthcare and medical clinic appointment landing page template showcase",
  },
  4: {
    src: imgAiHandshake,
    alt: "Human executive and automated digital technology partnership for transformation",
  },
  5: {
    src: imgWebDesign,
    alt: "Web design strategy, creative architecture, and branding concept desk",
  },
};

const SPOKE_CLASSES = ["", "is-first", "is-second", "is-third", "is-fourth", "is-fifth", "is-six", "is-seven"];

const HERO_GROUPS = [
  { key: "first", cls: "first", imgIds: [1, 2, 3, 4, 5, 1, 2, 3] },
  { key: "second", cls: "second", imgIds: [4, 5, 1, 2, 3, 4, 5, 1] },
  { key: "third", cls: "third", imgIds: [2, 3, 4, 5, 1, 2, 3, 4] },
];

const MARQUEE_STACK = [
  "Next.js",
  "React 19",
  "Vue & Nuxt",
  "Svelte",
  "Tailwind CSS",
  "Site Studio Smart Fill",
  "Auto-Heal Monitor",
  "Stripe & Razorpay",
];

const BEFORE_ITEMS = [
  "Rigid static templates locked to placeholder copy",
  "Slow manual setup across repos, DNS hosting, and SSL",
  "Expensive agency retainers for every layout or brand update",
  "Broken runtime assets with no automated recovery checks",
  "Zero built-in storefront to resell and monetize builds",
];

const AFTER_ITEMS = [
  "Semantic template discovery across verified production stacks",
  "Live canvas customization powered by Site Studio Smart Fill",
  "7-day cloud trial deploys and custom domain edge TLS hosting",
  "Autonomous Auto-Heal monitoring with verified repair patches",
  "Extreme Creator Portal to retail custom sites globally",
];

const HEATMAP_CELLS = [
  "o", "", "", "o", "l", "", "", "", "o", "l", "", "",
  "l", "", "l", "", "o", "l", "", "l", "", "l", "l", "o",
  "l", "o", "l", "", "", "", "o", "l", "", "o", "", "o",
  "o", "l", "l", "", "o", "l", "", "", "l", "", "l", "l",
  "l", "", "o", "l", "", "l", "l", "o", "", "l", "o", "o",
];

const MONTHS_12 = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

const BENEFITS = [
  {
    icon: `${CDN}6ab1171b36e07e7aee2200c6_icon-benefit-speed.svg`,
    title: "Smart Fill in Seconds",
    desc: "Adapt full-site copy, palettes, metadata, and domain sections to your brand directly inside the interactive Studio.",
  },
  {
    icon: `${CDN}6ab117412642dca0c8e3bfb4_icon-benefit-savings.svg`,
    title: "Zero Vendor Lock-In",
    desc: "Inspect full source code in live sandbox preview and export clean Next.js, React, Vue, Svelte, or HTML anytime.",
  },
  {
    icon: `${CDN}6ab117513b5120eb57a7ded0_icon-benefit-growth.svg`,
    title: "Managed Edge Hosting",
    desc: "Start with a 7-day *.site-studio.live trial, then upgrade to Pro or Extreme for custom domains, CDN, and SSL.",
  },
  {
    icon: `${CDN}6ab117560b2d68f7509c9643_icon-benefit-expert.svg`,
    title: "Auto-Heal & Creator Retail",
    desc: "Protect live sites with Automated Site Doctor repairs and unlock the Creator Storefront to sell builds worldwide.",
  },
];

const WORK_STEPS = [
  {
    num: 1,
    desktopLabel: "[step 1]",
    mobileLabel: "[1]",
    title: "Pick a verified template",
    desc: "Search the Site Studio marketplace by goal or stack across Next.js, React, Vue, Svelte, and HTML5.",
  },
  {
    num: 2,
    desktopLabel: "[step 2]",
    mobileLabel: "[2]",
    title: "Personalize with Smart Fill",
    desc: "Edit brand copy, theme tokens, and multi-page layouts visually with real-time AI personalization.",
  },
  {
    num: 3,
    desktopLabel: "[step 3]",
    mobileLabel: "[3]",
    title: "Launch to cloud & custom domains",
    desc: "Ship instantly to a 7-day *.site-studio.live trial or connect custom domains with automatic edge TLS and backups.",
  },
  {
    num: 4,
    desktopLabel: "[step 4]",
    mobileLabel: "[4]",
    title: "Auto-Heal, scale, or resell",
    desc: "Keep sites monitored with Auto-Heal revisions, export code freely, or retail templates via Stripe and Razorpay.",
  },
];

const COMPARE_LABELS = [
  { text: "Verified Code Templates", cls: "is-r1" },
  { text: "AI Smart Fill", cls: "is-r2" },
  { text: "Custom Domain + Edge TLS", cls: "is-r3" },
  { text: "Autonomous Auto-Heal", cls: "is-r4" },
  { text: "Full Source Code Export", cls: "is-r5" },
  { text: "Creator Resale Storefront", cls: "is-r6" },
];

const CHECK_ICON = `${CDN}6ab2a5e68a2bbb6b89953edf_3-Check.svg`;
const CANCEL_ICON = `${CDN}6ab2a8579b519f6182ea8c74_cancel-01.svg`;

const PRICING_PLANS = [
  {
    id: "free",
    name: "Free Tier",
    desc: "Explore templates, inspect full source code, and run one complete trial site before committing.",
    monthly: 0,
    yearly: 0,
    miniItems: [
      "1 Free Smart Website Generation",
      "7-day *.site-studio.live trial",
      "Inspect full source code",
    ],
    dimItems: [false, true, true],
    features: [
      "1 Free Smart Website Generation included",
      "1 Free Trial Deployment (7 days on *.site-studio.live)",
      "Inspect complete source code & live preview",
      "1 deployment revision & 1-day backup retention",
      "On-demand Studio credit packs ($10 / 50 credits)",
    ],
    ctaLabel: "Start Free",
    secondaryCta: true,
    hasVideo: false,
  },
  {
    id: "pro",
    name: "Pro Plan",
    badge: "✦ Most Popular",
    desc: "For creators & businesses who need custom domain hosting, continuous Studio credits, and Auto-Heal.",
    monthly: 19,
    yearly: 190,
    miniItems: [
      "150 Studio Credits / mo",
      "1 Hosted Site + Custom Domain",
      "Auto-Heal (10 repairs / mo)",
    ],
    dimItems: [false, false, false],
    features: [
      "150 Studio Credits / billing month",
      "1 Active Hosted Website + Custom Domain",
      "Up to 3 project slots · Edge CDN & Instant SSL",
      "Autonomous Auto-Heal (1 site · 10 repairs/mo)",
      "40% discount on additional Studio token packs",
    ],
    ctaLabel: "Upgrade to Pro",
    secondaryCta: false,
    hasVideo: true,
  },
  {
    id: "extreme",
    name: "Extreme Plan",
    badge: "⚡ Full Power",
    desc: "Maximum scale: 1,000 Studio credits, 3 hosted production sites, 3 Auto-Heal slots, and Retailer License.",
    monthly: 50,
    yearly: 500,
    miniItems: [
      "1,000 Studio Credits / mo",
      "3 Hosted Sites + Domain Credit",
      "Marketplace Retailer License",
    ],
    dimItems: [false, false, false],
    features: [
      "Marketplace Retailer License (sell sites globally)",
      "1,000 Studio Credits / billing month",
      "3 Active Hosted Websites + Custom Domains",
      "Autonomous Auto-Heal (3 sites · 30 repairs/mo)",
      "60% off credit packs · 30 revisions & backups",
    ],
    ctaLabel: "Get Extreme Plan",
    secondaryCta: true,
    hasVideo: false,
  },
];

const BLOG_POSTS = [
  {
    to: "/marketplace?category=saas-technology",
    img: `${BLOG_CDN}6acf7b3664cb9495b82a1981_b3.avif`,
    chip: "Marketplace",
    date: "Next.js & React 19",
    title: "Browse Smart & SaaS Templates Ready to Customize",
  },
  {
    to: "/studio",
    img: `${BLOG_CDN}6acf7afd2f1258c958553fb9_b4.avif`,
    chip: "Live Studio",
    date: "AI Smart Fill",
    title: "Personalize Copy, Colors & Brand Tokens Live",
  },
  {
    to: "/creator/setup",
    img: `${BLOG_CDN}6acf7ad90a60fc4155f5b06d_b5.avif`,
    chip: "Creator Portal",
    date: "Extreme License",
    title: "Launch Your Branded Storefront & Sell Builds",
  },
  {
    to: "/pricing",
    img: `${BLOG_CDN}6acf7a708bf16f2b383ae761_b6.avif`,
    chip: "Infrastructure",
    date: "Edge CDN + Auto-Heal",
    title: "Automated Custom Domains & Site Doctor Protection",
  },
];

const FAQ_ITEMS = [
  {
    q: "How do monthly Studio credits work?",
    a: "Pro subscribers receive 150 Studio credits per month and Extreme subscribers receive 1,000 credits per month for full generations, Smart Fill copy edits, and Auto-Heal repairs — plus 40% (Pro) or 60% (Extreme) off top-up packs.",
  },
  {
    q: "How does managed website hosting work across tiers?",
    a: "Free accounts include a 7-day trial deployment on *.site-studio.live. Pro includes 1 active hosted website with custom domain support, and Extreme includes 3 active hosted sites with edge CDN, automated TLS certificates, and DDoS protection.",
  },
  {
    q: "What is autonomous Auto-Heal (Site Doctor)?",
    a: "Auto-Heal continuously monitors registered live deployments for runtime errors, broken assets, and layout regressions, automatically generating verified repair patches (10 repairs/mo on Pro, 30 repairs/mo on Extreme).",
  },
  {
    q: "Can I inspect and export the complete source code?",
    a: "Yes. Every plan lets you inspect full multi-page Next.js, React, Vue, Svelte, or HTML code in live preview and download clean production code with zero vendor lock-in.",
  },
  {
    q: "Can I resell the websites I generate or customize?",
    a: "Yes. Subscribers on the Extreme Plan ($50/mo) unlock an exclusive Marketplace Retailer License and Creator Portal (/creator/setup) to list custom sites, set USD retail prices, and receive payouts.",
  },
  {
    q: "Which payment gateways are supported?",
    a: "Site Studio supports Stripe (international cards, Apple Pay, Google Pay) and Razorpay (cards, UPI, NetBanking) with instant webhook-verified billing and order receipts.",
  },
];

const FOOTER_MAIN_LINKS = [
  { label: "Home", to: "/" },
  { label: "Marketplace", to: "/marketplace" },
  { label: "Live Studio", to: "/studio" },
  { label: "Launch Project", to: "/studio/launch" },
  { label: "Pricing & Plans", to: "/pricing" },
  { label: "Creator Portal", to: "/creator/setup" },
  { label: "About Us", to: "/about" },
];

const FOOTER_UTILITY_LINKS = [
  { label: "Contact & Support", to: "/contact" },
  { label: "Live Preview", to: "/preview" },
  { label: "Privacy Policy", to: "/privacy" },
  { label: "Terms of Service", to: "/terms" },
];

const DIGITS = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0"];

function runTextScramble(target, duration) {
  if (!target) return;
  if (!target._scramble) {
    const text = target.textContent || "";
    const wrap = document.createElement("span");
    const original = document.createElement("span");
    const layer = document.createElement("span");
    const typed = document.createElement("span");
    const noise = document.createElement("span");
    const cursor = document.createElement("span");

    original.textContent = text;
    target.textContent = "";
    wrap.append(original, layer);
    layer.append(typed, noise, cursor);
    target.appendChild(wrap);

    gsap.set(wrap, { position: "relative", display: "inline-block" });
    gsap.set(layer, {
      position: "absolute",
      left: 0,
      top: 0,
      whiteSpace: "nowrap",
      pointerEvents: "none",
      display: "none",
    });
    gsap.set(noise, { color: "var(--base-color-brand--accent, #ff5a1f)" });
    gsap.set(cursor, {
      display: "inline-block",
      width: 2,
      height: "1em",
      marginLeft: 1,
      verticalAlign: "-0.1em",
      backgroundColor: "currentColor",
    });

    target._scramble = { text, original, layer, typed, noise, cursor };
  }

  const s = target._scramble;
  const { text } = s;
  const length = text.length;
  const state = { progress: 0 };

  gsap.set(s.original, { color: "transparent" });
  gsap.set(s.layer, { display: "block" });
  gsap.set(s.cursor, { opacity: 1 });

  const tl = gsap.timeline({
    onComplete: () => {
      gsap.set(s.original, { clearProps: "color" });
      gsap.set(s.layer, { display: "none" });
    },
  });

  tl.to(state, {
    progress: 1,
    duration,
    ease: "none",
    onUpdate: () => {
      const head = Math.floor(state.progress * (length + SCRAMBLE_BAND));
      const start = Math.max(0, head - SCRAMBLE_BAND);
      const end = Math.min(length, head);
      let chars = "";
      for (let i = start; i < end; i++) {
        chars += text[i] === " " ? " " : SCRAMBLE_CHARS[Math.floor(Math.random() * SCRAMBLE_CHARS.length)];
      }
      s.typed.textContent = text.slice(0, start);
      s.noise.textContent = chars;
    },
  });
  tl.to(s.cursor, { opacity: 0, duration: 0.15, ease: "none" }, ">-0.15");

  target._tl?.kill();
  target._tl = tl;
}

function AnimatedHeading({ as: Tag = "h2", className = "", text, lines }) {
  const lineList = lines || [text];
  return (
    <Tag className={className} data-animation="heading">
      {lineList.map((line, lIdx) => {
        const words = String(line).split(" ");
        return (
          <span key={lIdx}>
            {words.map((word, wIdx) => (
              <span key={`${lIdx}-${wIdx}`}>
                <span className="xa-word-mask">
                  <span className="xa-word">{word}</span>
                </span>
                {wIdx < words.length - 1 ? " " : ""}
              </span>
            ))}
            {lIdx < lineList.length - 1 ? <br /> : null}
          </span>
        );
      })}
    </Tag>
  );
}

function ActionButton({ href = "#contact", to, label, variant = "primary", onClick }) {
  const isSecondary = variant === "secondary" || variant === "secondary-gray";
  const cls =
    variant === "secondary-gray"
      ? "button-secondary w-variant-c94d9c73-1963-6df2-a00b-65c651e248d6 w-inline-block"
      : isSecondary
        ? "button-secondary w-inline-block"
        : "button w-inline-block";

  const inner = (
    <div className={isSecondary ? "button-text-wrapper" : "button-text-wrap"}>
      <div className={isSecondary ? "button-text" : "button_text"}>{label}</div>
      <div aria-hidden="true" className={isSecondary ? "button-text is-absolute" : "button_text is-absolute"}>
        {label}
      </div>
    </div>
  );

  if (to) {
    return (
      <Link to={to} className={cls} onClick={onClick}>
        {inner}
      </Link>
    );
  }

  return (
    <a href={href} className={cls} onClick={onClick}>
      {inner}
    </a>
  );
}

function OdometerDigit({ target }) {
  return (
    <div className="xa-digit">
      <div className="xa-strip" data-target-digit={target}>
        {DIGITS.map((d, idx) => (
          <div className="xa-d" key={idx}>{d}</div>
        ))}
      </div>
    </div>
  );
}

function MiniComputerIcon() {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 18 18" fill="none">
      <path d="M10.5 1.5H7.5C5.04058 1.5 3.81087 1.5 2.93918 2.11036C2.61668 2.33618 2.33618 2.61668 2.11036 2.93918C1.5 3.81087 1.5 5.04058 1.5 7.5C1.5 9.95942 1.5 11.1891 2.11036 12.0608C2.33618 12.3833 2.61668 12.6638 2.93918 12.8896C3.81087 13.5 5.04058 13.5 7.5 13.5H10.5C12.9594 13.5 14.1891 13.5 15.0608 12.8896C15.3833 12.6638 15.6638 12.3833 15.8896 12.0608C16.5 11.1891 16.5 9.95942 16.5 7.5C16.5 5.04058 16.5 3.81087 15.8896 2.93918C15.6638 2.61668 15.3833 2.33618 15.0608 2.11036C14.1891 1.5 12.9594 1.5 10.5 1.5Z" stroke="currentColor" strokeLinecap="round" />
      <path d="M8.25 11.25H9.75" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M10.875 16.5L10.6384 16.1859C10.105 15.4777 9.97271 14.3958 10.3101 13.5M7.125 16.5L7.36162 16.1859C7.89505 15.4777 8.02729 14.3958 7.68992 13.5" stroke="currentColor" strokeLinecap="round" />
      <path d="M5.25 16.5H12.75" stroke="currentColor" strokeLinecap="round" />
    </svg>
  );
}

function MiniGearIcon() {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 18 18" fill="none">
      <path d="M12.6792 10.0575C13.1075 9.82765 13.3216 9.71272 13.3835 9.63863C13.4328 9.57973 13.4354 9.57536 13.464 9.5041C13.5 9.41446 13.5 9.27631 13.5 9.00002C13.5 8.72368 13.5 8.58551 13.464 8.49585C13.4354 8.4246 13.4328 8.42021 13.3835 8.36131C13.3215 8.28721 13.1074 8.17233 12.6792 7.94258C12.1747 7.6719 11.8415 7.16344 11.8064 6.61621C11.7693 6.03613 11.7507 5.74609 11.7074 5.65734C11.6809 5.60287 11.6851 5.60949 11.647 5.56235C11.5849 5.48553 11.4615 5.41791 11.2146 5.28266C10.9686 5.14788 10.8456 5.08049 10.7461 5.06987C10.6893 5.0638 10.6889 5.06381 10.6321 5.07077C10.5329 5.08296 10.3116 5.2088 9.86894 5.46047C9.33727 5.76278 8.66343 5.76277 8.13176 5.46044C7.68916 5.20876 7.46786 5.08292 7.36858 5.07073C7.31183 5.06376 7.31146 5.06376 7.2546 5.06983C7.15514 5.08044 7.03213 5.14783 6.7861 5.28262C6.53929 5.41783 6.41588 5.48544 6.35383 5.56223C6.31573 5.60937 6.31996 5.60272 6.29338 5.65719C6.25007 5.74591 6.23143 6.036 6.19415 6.61618C6.15898 7.16345 5.82545 7.67196 5.32079 7.94263C4.89261 8.17228 4.67852 8.2871 4.61652 8.36121C4.56725 8.4201 4.56461 8.42451 4.536 8.49576C4.5 8.58543 4.5 8.72363 4.5 9.00002C4.5 9.27636 4.5 9.41454 4.53599 9.50419C4.56459 9.57544 4.56722 9.57984 4.61648 9.63873C4.67847 9.71283 4.89257 9.82771 5.32078 10.0575C5.82525 10.3281 6.15852 10.8366 6.19355 11.3838C6.23069 11.9639 6.24925 12.254 6.29256 12.3427C6.31914 12.3972 6.31492 12.3905 6.35301 12.4377C6.41508 12.5145 6.53851 12.5821 6.78538 12.7174C7.03147 12.8522 7.15451 12.9196 7.254 12.9302C7.31086 12.9363 7.31125 12.9363 7.36801 12.9293C7.46731 12.9171 7.68853 12.7912 8.13098 12.5395C8.66309 12.2367 9.33762 12.2367 9.86972 12.5394C10.3122 12.7912 10.5334 12.917 10.6327 12.9293C10.6895 12.9362 10.6899 12.9362 10.7467 12.9302C10.8462 12.9196 10.9692 12.8522 11.2153 12.7173C11.4623 12.5821 11.5857 12.5144 11.6478 12.4376C11.6859 12.3904 11.6817 12.397 11.7083 12.3426C11.7516 12.2538 11.7701 11.9638 11.807 11.3838C11.8419 10.8366 12.1749 10.3282 12.6792 10.0575Z" stroke="currentColor" strokeLinecap="round" />
      <circle cx="9" cy="9" r="1.3125" stroke="currentColor" />
      <path d="M14.25 1.5V3.64393C12.8972 2.31774 11.0441 1.5 9 1.5C4.85786 1.5 1.5 4.85786 1.5 9C1.5 10.0667 1.72267 11.0813 2.12407 12M3.75 16.5V14.3561C5.10281 15.6823 6.95591 16.5 9 16.5C13.1421 16.5 16.5 13.1421 16.5 9C16.5 7.93334 16.2773 6.91869 15.8759 6" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function MiniStarUserIcon() {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 18 18" fill="none">
      <path d="M9.375 16.5H4.94315C3.78412 16.5 2.86223 15.936 2.0345 15.1474C0.340023 13.5331 3.1221 12.243 4.18318 11.6112C5.87025 10.6066 7.86488 10.2832 9.75 10.6409" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M11.625 4.875C11.625 6.73896 10.114 8.25 8.25 8.25C6.38604 8.25 4.875 6.73896 4.875 4.875C4.875 3.01104 6.38604 1.5 8.25 1.5C10.114 1.5 11.625 3.01104 11.625 4.875Z" stroke="currentColor" />
      <path d="M14.0183 10.9333L14.5462 11.9979C14.6182 12.1461 14.8102 12.2882 14.9722 12.3154L15.9291 12.4757C16.541 12.5786 16.685 13.0262 16.244 13.4677L15.5001 14.2178C15.3741 14.3448 15.3051 14.5898 15.3441 14.7652L15.5571 15.6937C15.7251 16.4287 15.3381 16.713 14.6932 16.3289L13.7963 15.7936C13.6343 15.6968 13.3674 15.6968 13.2024 15.7936L12.3055 16.3289C11.6636 16.713 11.2736 16.4257 11.4416 15.6937L11.6546 14.7652C11.6935 14.5898 11.6246 14.3448 11.4986 14.2178L10.7547 13.4677C10.3167 13.0262 10.4577 12.5786 11.0696 12.4757L12.0265 12.3154C12.1855 12.2882 12.3775 12.1461 12.4495 11.9979L12.9774 10.9333C13.2654 10.3556 13.7333 10.3556 14.0183 10.9333Z" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function BgVideoWithToggle({ className, videoId, poster, mp4, webm }) {
  const videoRef = useRef(null);
  const [playing, setPlaying] = useState(true);

  const togglePlay = () => {
    const v = videoRef.current;
    if (!v) return;
    if (v.paused) {
      v.play().catch(() => { });
      setPlaying(true);
    } else {
      v.pause();
      setPlaying(false);
    }
  };

  return (
    <div className={`${className} w-background-video w-background-video-atom`}>
      <video
        ref={videoRef}
        id={videoId}
        autoPlay
        loop
        muted
        playsInline
        poster={poster}
        style={{ backgroundImage: `url("${poster}")` }}
      >
        <source src={mp4} type="video/mp4" />
        <source src={webm} type="video/webm" />
      </video>
      <div aria-live="polite">
        <button
          type="button"
          onClick={togglePlay}
          aria-controls={videoId}
          className="w-backgroundvideo-backgroundvideoplaypausebutton fade w-background-video--control"
          aria-label={playing ? "Pause video" : "Play video"}
        >
          <span hidden={!playing}>
            <img src={VIDEO_CTRL_PAUSE} loading="lazy" width="140" height="140" alt="Pause video" />
          </span>
          <span hidden={playing}>
            <img src={VIDEO_CTRL_PLAY} loading="lazy" width="140" height="140" alt="Play video" />
          </span>
        </button>
      </div>
    </div>
  );
}

export default function WildXeon() {
  const rootRef = useRef(null);
  const lenisRef = useRef(null);
  const preloaderRef = useRef(null);
  const priceRefs = useRef([]);

  const { user, isSignedIn } = useAppUser();
  const isExtreme =
    isSignedIn &&
    (user?.can_retail_templates ||
      user?.is_extreme_subscriber ||
      ["extreme", "agency", "enterprise"].includes(String(user?.subscription_tier || "").toLowerCase()) ||
      user?.role === "admin" ||
      user?.role === "super_admin");
  const sellTemplatesTo =
    isExtreme && user?.is_creator_onboarding_completed
      ? "/dashboard?tab=creator-studio"
      : "/creator/setup";

  const [preloaderDone, setPreloaderDone] = useState(false);
  const [activeWorkStep, setActiveWorkStep] = useState(0);
  const [isWorkPaused, setIsWorkPaused] = useState(false);
  const [openWorkMobileStep, setOpenWorkMobileStep] = useState(0);
  const [billing, setBilling] = useState("monthly");
  const [blogSlide, setBlogSlide] = useState(0);
  const [openFaq, setOpenFaq] = useState(0);
  const [newsletterEmail, setNewsletterEmail] = useState("");
  const [newsletterStatus, setNewsletterStatus] = useState("idle");
  const newsletterLoadedAt = useRef(Date.now() / 1000);

  // Smooth anchor scrolling helper synced with Lenis
  const scrollToTarget = (e, target) => {
    if (!target || !target.startsWith("#")) return;
    e.preventDefault();
    const el = rootRef.current?.querySelector(target) || document.querySelector(target);
    if (el && lenisRef.current) {
      lenisRef.current.scrollTo(el, { offset: -20 });
    } else if (el) {
      el.scrollIntoView({ behavior: "smooth" });
    }
  };

  // Switch Monthly / Yearly pricing with GSAP snap animation (exact port of lines 101-134 of wild.html)
  const handleBillingChange = (mode) => {
    setBilling(mode);
    priceRefs.current.forEach((el, idx) => {
      if (!el) return;
      const targetVal = Number(mode === "yearly" ? el.dataset.priceYearly : el.dataset.priceMonthly);
      const currentVal = Number(el.textContent) || targetVal;
      const obj = { val: currentVal };
      gsap.to(obj, {
        val: targetVal,
        duration: 0.8,
        delay: idx * 0.06,
        ease: "power2.out",
        snap: { val: 1 },
        overwrite: true,
        onUpdate: () => {
          if (el) el.textContent = String(Math.round(obj.val));
        },
      });
    });
  };

  // Lenis + Preloader + GSAP ScrollTrigger & Text Scramble animations
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return undefined;

    const prevScrollBehavior = document.documentElement.style.scrollBehavior;
    document.documentElement.style.scrollBehavior = "auto";

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const lenis = new Lenis({
      lerp: 0.1,
      wheelMultiplier: 1,
      gestureOrientation: "vertical",
      normalizeWheel: false,
      smoothTouch: false,
    });
    lenisRef.current = lenis;

    lenis.on("scroll", ScrollTrigger.update);
    const onTick = (time) => lenis.raf(time * 1000);
    gsap.ticker.add(onTick);
    gsap.ticker.lagSmoothing(0);

    // Nav link hover scramble
    const navLinks = Array.from(root.querySelectorAll(".studio-nav-card"));
    const navHandlers = [];
    if (!reducedMotion) {
      navLinks.forEach((link) => {
        const label = link.querySelector("span") || link;
        const handler = () => runTextScramble(label, 0.6);
        link.addEventListener("mouseenter", handler);
        navHandlers.push([link, handler]);
      });
    }

    const ctx = gsap.context(() => {
      // Hero words + CTA entrance timeline (fires smoothly as preloader curtain rises)
      const heroEyebrow = root.querySelector(".section_hero .eyebrow");
      const headingWords = root.querySelectorAll(".hero_heading .hero-word");
      const subtextWords = root.querySelectorAll(".hero_subtext .hero-subword");
      const ctaButtons = root.querySelectorAll(".hero_buttons-group > a");

      const heroIntroTl = gsap.timeline({ paused: reducedMotion ? false : true });
      if (!reducedMotion) {
        if (headingWords.length) {
          gsap.set(headingWords, { yPercent: 115, opacity: 0, rotateX: -24, filter: "blur(6px)" });
          heroIntroTl.to(
            headingWords,
            {
              yPercent: 0,
              opacity: 1,
              rotateX: 0,
              filter: "blur(0px)",
              duration: 0.8,
              stagger: 0.065,
              ease: "power3.out",
              clearProps: "transform,filter",
            },
            0.05
          );
        }
        if (heroEyebrow) {
          heroIntroTl.call(() => runTextScramble(heroEyebrow, 0.75), [], 0);
        }
        if (subtextWords.length) {
          gsap.set(subtextWords, { y: 14, opacity: 0, filter: "blur(4px)" });
          heroIntroTl.to(
            subtextWords,
            {
              y: 0,
              opacity: 1,
              filter: "blur(0px)",
              duration: 0.55,
              stagger: 0.022,
              ease: "power2.out",
              clearProps: "transform,filter",
            },
            0.28
          );
        }
        if (ctaButtons.length) {
          gsap.set(ctaButtons, { y: 16, opacity: 0, scale: 0.96 });
          heroIntroTl.to(
            ctaButtons,
            {
              y: 0,
              opacity: 1,
              scale: 1,
              duration: 0.55,
              stagger: 0.1,
              ease: "power3.out",
              clearProps: "transform",
            },
            0.46
          );
        }
      }

      // Preloader animation
      if (reducedMotion || !preloaderRef.current) {
        setPreloaderDone(true);
        if (!reducedMotion) heroIntroTl.play();
      } else {
        const bars = root.querySelectorAll(".preloader .bar");
        const percentList = root.querySelector(".percent_list");
        const preTl = gsap.timeline({
          onComplete: () => {
            setPreloaderDone(true);
            setTimeout(() => ScrollTrigger.refresh(), 60);
          },
        });
        bars.forEach((bar, idx) => {
          preTl.call(() => bar.classList.add("filled"), [], 0.12 + idx * 0.18);
        });
        preTl
          .to(
            percentList,
            {
              yPercent: -90.909,
              duration: 2.15,
              ease: "power1.inOut",
            },
            0.12
          )
          .to(
            preloaderRef.current,
            {
              yPercent: -100,
              autoAlpha: 0,
              duration: 0.65,
              ease: "power3.inOut",
            },
            "+=0.2"
          )
          .call(() => heroIntroTl.play(), [], "-=0.25");
      }

      // Hero 3D carousel groups rotation + scroll tilt
      const g1 = root.querySelector(".group.first");
      const g2 = root.querySelector(".group.second");
      const g3 = root.querySelector(".group.third");
      const ringStage = root.querySelector("._3d .ring_stage");

      if (!reducedMotion) {
        if (g1) gsap.fromTo(g1, { rotationZ: -15, z: 1 }, { rotationZ: 345, z: 1, duration: 60, ease: "none", repeat: -1 });
        if (g2) gsap.fromTo(g2, { rotationZ: -30, z: 1 }, { rotationZ: 330, z: 1, duration: 60, ease: "none", repeat: -1 });
        if (g3) gsap.fromTo(g3, { rotationZ: 0, z: 1 }, { rotationZ: 360, z: 1, duration: 60, ease: "none", repeat: -1 });
        if (ringStage) {
          gsap.fromTo(
            ringStage,
            { rotationX: -81 },
            {
              rotationX: -72,
              ease: "none",
              scrollTrigger: {
                trigger: ".section_hero",
                start: "top top",
                end: "bottom top",
                scrub: 1.1,
              },
            }
          );
        }
      }

      // Seamless partner logos marquee
      const marqueeTrack = root.querySelector(".marquee_track");
      if (marqueeTrack && !reducedMotion) {
        gsap.fromTo(
          marqueeTrack,
          { xPercent: 0 },
          { xPercent: -50, duration: 28, ease: "none", repeat: -1 }
        );
      }

      // Eyebrow scramble on scroll enter (skip hero eyebrow; triggered directly with heroIntroTl)
      if (!reducedMotion) {
        gsap.utils.toArray(".eyebrow", root).forEach((eyebrow) => {
          if (eyebrow.closest(".section_hero")) return;
          ScrollTrigger.create({
            trigger: eyebrow,
            start: "top 90%",
            once: true,
            onEnter: () => gsap.delayedCall(0.15, () => runTextScramble(eyebrow, 0.8)),
          });
        });

        // Heading scroll reveals across all section & card headers
        gsap.utils.toArray('[data-animation="heading"]', root).forEach((heading) => {
          const words = heading.querySelectorAll(".xa-word");
          if (words.length) {
            gsap.fromTo(
              words,
              { yPercent: 112, opacity: 0, rotateX: -18, filter: "blur(5px)" },
              {
                yPercent: 0,
                opacity: 1,
                rotateX: 0,
                filter: "blur(0px)",
                duration: 0.72,
                stagger: 0.045,
                ease: "power3.out",
                clearProps: "transform,filter",
                scrollTrigger: { trigger: heading, start: "top 95%", once: true },
              }
            );
          } else {
            gsap.from(heading, {
              y: 28,
              opacity: 0,
              duration: 0.85,
              ease: "power3.out",
              scrollTrigger: { trigger: heading, start: "top 95%", once: true },
            });
          }
        });

        // Difference Before/After cards entrance
        const compareCards = root.querySelectorAll(".section_difference .compare_card");
        if (compareCards.length) {
          gsap.fromTo(
            compareCards,
            { y: 36, opacity: 0, scale: 0.97 },
            {
              y: 0,
              opacity: 1,
              scale: 1,
              duration: 0.75,
              stagger: 0.14,
              ease: "power3.out",
              clearProps: "transform",
              scrollTrigger: { trigger: ".section_difference .compare_grid", start: "top 86%", once: true },
            }
          );
        }
      }

      // Card [1] Odometer + bars + fill triggers
      const panel1 = root.querySelector(".xa-panel-1");
      if (panel1) {
        const strips1 = panel1.querySelectorAll(".xa-strip");
        const barCols = panel1.querySelectorAll(".xa-bar");
        const fillA = panel1.querySelector(".xa-fill-a");
        const fillB = panel1.querySelector(".xa-fill-b");

        ScrollTrigger.create({
          trigger: panel1,
          start: "top 82%",
          once: true,
          onEnter: () => {
            strips1.forEach((strip, i) => {
              const targetDigit = Number(strip.dataset.targetDigit || 0);
              gsap.fromTo(
                strip,
                { y: 0 },
                { y: `${-targetDigit}em`, duration: 1.4, delay: i * 0.04, ease: "power3.out" }
              );
            });
            gsap.fromTo(
              barCols,
              { scaleY: 0 },
              { scaleY: 1, duration: 0.9, stagger: 0.08, ease: "power3.out" }
            );
            if (fillA) gsap.fromTo(fillA, { width: "0%" }, { width: "38.6%", duration: 1.1, ease: "power3.out" });
            if (fillB) gsap.fromTo(fillB, { width: "0%" }, { width: "83.3%", duration: 1.2, ease: "power3.out" });
          },
        });
      }

      // Card [2] Coins subtle float
      if (!reducedMotion) {
        root.querySelectorAll(".xa-coin").forEach((coin, i) => {
          gsap.to(coin, {
            y: i % 2 === 0 ? -8 : 8,
            duration: 2 + (i % 3) * 0.4,
            repeat: -1,
            yoyo: true,
            ease: "sine.inOut",
          });
        });
      }

      // Card [3] Odometer + heatmap pulse reveal
      const panel3 = root.querySelector(".xa-panel-3");
      if (panel3) {
        const strips3 = panel3.querySelectorAll(".xa-strip");
        const cells = panel3.querySelectorAll(".xa-cell");
        ScrollTrigger.create({
          trigger: panel3,
          start: "top 82%",
          once: true,
          onEnter: () => {
            strips3.forEach((strip, i) => {
              const targetDigit = Number(strip.dataset.targetDigit || 0);
              gsap.fromTo(
                strip,
                { y: 0 },
                { y: `${-targetDigit}em`, duration: 1.4, delay: i * 0.05, ease: "power3.out" }
              );
            });
            gsap.fromTo(
              cells,
              { opacity: 0.2, scale: 0.85 },
              { opacity: 1, scale: 1, duration: 0.5, stagger: { amount: 0.5, from: "random" }, ease: "power2.out" }
            );
          },
        });
      }

      // Featured review rolling stat reels (40% & 2x)
      const statContainer = root.querySelector(".testimonial_stats");
      if (statContainer) {
        const reels = statContainer.querySelectorAll(".stat_strip");
        ScrollTrigger.create({
          trigger: statContainer,
          start: "top 85%",
          once: true,
          onEnter: () => {
            reels.forEach((strip, i) => {
              const targetSteps = Number(strip.dataset.statSteps || 0);
              gsap.fromTo(
                strip,
                { y: 0 },
                { y: `${-targetSteps * 1.1}em`, duration: 1.35, delay: i * 0.12, ease: "power3.out" }
              );
            });
          },
        });
      }

      // Desktop scroll tracking for "How it works" steps
      const stepEls = root.querySelectorAll(".steps_content-wrap");
      stepEls.forEach((stepEl, idx) => {
        ScrollTrigger.create({
          trigger: stepEl,
          start: "top 55%",
          end: "bottom 45%",
          onEnter: () => setActiveWorkStep(idx),
          onEnterBack: () => setActiveWorkStep(idx),
        });
      });
    }, root);

    const refreshTimer = setTimeout(() => ScrollTrigger.refresh(), 500);
    const onLoadRefresh = () => ScrollTrigger.refresh();
    window.addEventListener("load", onLoadRefresh);

    return () => {
      clearTimeout(refreshTimer);
      window.removeEventListener("load", onLoadRefresh);
      navHandlers.forEach(([el, fn]) => el.removeEventListener("mouseenter", fn));
      ctx.revert();
      gsap.ticker.remove(onTick);
      lenis.destroy();
      document.documentElement.style.scrollBehavior = prevScrollBehavior;
    };
  }, []);

  const handleNewsletterSubmit = async (e) => {
    e.preventDefault();
    const cleanedEmail = newsletterEmail.trim();
    const valid = /\S+@\S+\.\S+/.test(cleanedEmail);
    if (!valid) {
      setNewsletterStatus("error");
      return;
    }
    setNewsletterStatus("submitting");
    try {
      await api.post("/email/newsletter", {
        email: cleanedEmail,
        site_name: "AI Site Studio",
        website: "",
        form_loaded_at: newsletterLoadedAt.current,
      });
      setNewsletterStatus("success");
      setNewsletterEmail("");
      newsletterLoadedAt.current = Date.now() / 1000;
    } catch (_) {
      setNewsletterStatus("error");
    }
  };

  return (
    <div className="wild-xeon-page page-wrapper" ref={rootRef}>
      {/* Preloader */}
      {!preloaderDone && (
        <div ref={preloaderRef} className="preloader" aria-hidden="true">
          <div className="bars">
            {Array.from({ length: 10 }).map((_, idx) => (
              <div className="bar" key={idx} />
            ))}
          </div>
          <div className="percent">
            <div className="percent_mask">
              <div className="percent_list">
                {[0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100].map((pct) => (
                  <p className="percent_num" key={pct}>{pct}%</p>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Unified Segmented Editorial Navbar */}
      <Navbar onScrollTarget={scrollToTarget} />

      <main className="main-wrapper">
        {/* Hero Section */}
        <section id="top" className="section_hero is-hero">
          <div className="container-large">
            <div className="hero_content-wrapper">
              <div className="hero_heading-wrapper">
                <div className="eyebrow">VISUAL WEBSITE BUILDER &amp; TEMPLATE MARKETPLACE</div>
                <div className="spacer w-variant-eaf34c82-22cf-4577-baa6-da1c498e1aa3" />
                <h1 className="hero_heading">
                  {HERO_HEADING_WORDS.map((word, idx) => (
                    <span key={word + idx}>
                      <span className="hero-word-mask">
                        <span className={`hero-word${idx >= 4 ? " is-accent" : ""}`}>{word}</span>
                      </span>
                      {idx < HERO_HEADING_WORDS.length - 1 ? " " : ""}
                    </span>
                  ))}
                </h1>
                <div className="spacer w-variant-5943f26b-e365-e9be-c0be-eae1cba3629b" />
                <p className="hero_subtext">
                  {HERO_SUBTEXT_WORDS.map((word, idx) => (
                    <span key={word + idx}>
                      <span className="hero-subword">{word}</span>
                      {idx < HERO_SUBTEXT_WORDS.length - 1 ? " " : ""}
                    </span>
                  ))}
                </p>
                <div className="spacer w-variant-55b89048-49d9-5090-bf0d-8f6cb4447927" />
                <div className="hero_buttons-group">
                  <ActionButton to="/marketplace" label="Explore Marketplace" />
                  <ActionButton
                    to="/studio"
                    label="Open Studio"
                    variant="secondary"
                  />
                </div>
              </div>

              <div className="spacer w-variant-20971ce9-ad9d-9a01-e406-e0f53445ba1c" />

              <div className="_3d">
                <div className="wrap">
                  <div className="ring_stage">
                    {HERO_GROUPS.map((grp) => (
                      <div key={grp.key} className={`group ${grp.cls}`}>
                        {grp.imgIds.map((imgId, idx) => {
                          const info = LOADER_IMAGES[imgId];
                          return (
                            <div key={`${grp.key}-${idx}`} className={`img3d ${SPOKE_CLASSES[idx]}`.trim()}>
                              <img
                                src={info.src}
                                loading="eager"
                                width="532"
                                height="521"
                                alt={info.alt}
                                className="image3d"
                              />
                            </div>
                          );
                        })}
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              <div className="spacer w-variant-20971ce9-ad9d-9a01-e406-e0f53445ba1c" />

              <div className="hero_reviews">
                <div className="review_shadow" />
                <div className="review_shadow _2" />
                <Link
                  to={sellTemplatesTo}
                  className="hero_reviews-wrap hero_sell-pill"
                  title={isExtreme ? "Open Creator Studio & Sell Templates" : "Sell Templates with the Extreme Plan"}
                >
                  <span className="hero_sell-icon" aria-hidden="true">
                    <ShoppingBag size={15} strokeWidth={2.2} />
                  </span>
                  <span className="hero_sell-label">Sell a Template</span>
                  <span className="hero_sell-badge">Extreme</span>
                  <ArrowUpRight size={15} strokeWidth={2.2} className="hero_sell-arrow" aria-hidden="true" />
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* Tech Stack & Capabilities Marquee */}
        <section className="section_marquee">
          <div className="marquee_track">
            {[0, 1].map((panelIdx) => (
              <div className="marquee_pannel" key={panelIdx}>
                {[...MARQUEE_STACK, ...MARQUEE_STACK].map((tech, idx) => (
                  <div key={`${panelIdx}-${idx}`} className="marquee_stack-badge">
                    <span className="marquee_stack-dot" />
                    <span>{tech}</span>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </section>

        {/* Difference (Before / After Section) */}
        <section id="difference" className="section_difference is-pin">
          <div className="container-large is-pin">
            <div className="section-heading is-narrow">
              <AnimatedHeading className="heading-style-h2 is-gradient" text="See the difference Site Studio makes" />
            </div>
            <div className="compare_grid">
              <div className="compare_card is-black">
                <p className="compare_label">Before</p>
                <div className="spacer w-variant-850e0dc1-ae3b-0687-72d0-5d0644e47564" />
                <div className="compare_brand-wrap">
                  <SiteStudioLogoIcon className="compare_brand-logo" />
                  <p className="compare_brand">Manual Builds</p>
                </div>
                <div className="spacer w-variant-55b89048-49d9-5090-bf0d-8f6cb4447927" />
                <AnimatedHeading as="h3" className="heading-style-h4 is-dif" text="Weeks of boilerplate before you even ship version one" />
                <div className="spacer w-variant-91b8aecf-cd94-52c9-7ac5-872aef47e7bb" />
                <ul role="list" className="compare_list">
                  {BEFORE_ITEMS.map((item) => (
                    <li className="compare_list-item is-cross" key={item}>{item}</li>
                  ))}
                </ul>
              </div>

              <div className="compare_card is-accent">
                <p className="compare_label">After</p>
                <div className="spacer w-variant-850e0dc1-ae3b-0687-72d0-5d0644e47564" />
                <div className="compare_brand-wrap">
                  <SiteStudioLogoIcon className="compare_brand-logo is-white" />
                  <p className="compare_brand">Site Studio</p>
                </div>
                <div className="spacer w-variant-55b89048-49d9-5090-bf0d-8f6cb4447927" />
                <AnimatedHeading as="h3" className="heading-style-h4 is-dif" text="Smart Fill customization, Auto-Heal, and instant deploys" />
                <div className="spacer w-variant-91b8aecf-cd94-52c9-7ac5-872aef47e7bb" />
                <ul role="list" className="compare_list">
                  {AFTER_ITEMS.map((item) => (
                    <li className="compare_list-item" key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>

        {/* Platform Capabilities (Animated 3-Card Feature Grid) */}
        <section id="features" className="section_choose w-variant-dbdce3f6-ccef-8dc8-2f73-07696cedcda6">
          <div className="container-large">
            <div className="section-heading is-narrow">
              <div className="eyebrow">Platform capabilities</div>
              <AnimatedHeading className="heading-style-h2 is-gradient is-choose" text="Everything you need to customize, deploy & scale" />
            </div>

            <div className="feature_grid">
              {/* Feature Card [1] */}
              <div className="card">
                <div className="feature_card-content">
                  <div className="text-label">[1]</div>
                  <AnimatedHeading as="h3" className="heading-style-h4 is-feature" text="Smart Fill & Live Canvas" />
                  <p className="text-style-muted is-feature">
                    Tailor brand copy, design tokens, and responsive multi-page layouts in real time inside the studio.
                  </p>
                </div>
                <div className="feature_card-visual">
                  <img
                    src={`${CDN}6ab2aa3090884bdf50770c75_1.avif`}
                    loading="lazy"
                    width="411"
                    height="320"
                    alt="Studio credits and Smart Fill automation preview"
                    className="feature_card-image"
                  />
                  <div className="xa-panel xa-panel-1">
                    <div className="xa-label">Monthly Studio credits</div>
                    <div className="xa-num-wrap">
                      <div className="xa-odo">
                        <OdometerDigit target={1} />
                        <div className="xa-sep">,</div>
                        <OdometerDigit target={0} />
                        <OdometerDigit target={0} />
                        <OdometerDigit target={0} />
                      </div>
                    </div>
                    <div className="xa-track">
                      <div className="xa-fill xa-fill-a">
                        <div className="xa-knob" />
                      </div>
                    </div>
                    <div className="xa-label">Template automation</div>
                    <div className="xa-num-wrap">
                      <div className="xa-odo">
                        <OdometerDigit target={8} />
                        <OdometerDigit target={4} />
                        <div className="xa-sep">%</div>
                      </div>
                    </div>
                    <div className="xa-track">
                      <div className="xa-fill xa-fill-b">
                        <div className="xa-knob" />
                      </div>
                    </div>
                    <div className="xa-row">
                      <div className="xa-label">Auto-Heal repairs</div>
                      <div className="xa-tasks">
                        <div className="xa-odo xa-odo-sm">
                          <OdometerDigit target={3} />
                          <OdometerDigit target={0} />
                        </div>
                        <div className="xa-unit"> / mo</div>
                      </div>
                    </div>
                    <div className="xa-bars">
                      {[
                        { cls: "xa-bar-1", m: "JAN" },
                        { cls: "xa-bar-2", m: "FEB" },
                        { cls: "xa-bar-3", m: "MAR" },
                        { cls: "xa-bar-4", m: "APR" },
                        { cls: "xa-bar-5", m: "MAY" },
                      ].map((b) => (
                        <div className="xa-bar-col" key={b.m}>
                          <div className={`xa-bar ${b.cls}`} />
                          <div className="xa-month">{b.m}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* Feature Card [2] */}
              <div className="card">
                <div className="feature_card-content">
                  <div className="text-label">[2]</div>
                  <AnimatedHeading as="h3" className="heading-style-h4 is-feature" text="Multi-Stack Code Export" />
                  <p className="text-style-muted is-feature">
                    Inspect and download clean Next.js, React, Vue, Svelte, or HTML code ready for export or hosting.
                  </p>
                </div>
                <div className="feature_card-visual">
                  <img
                    src={`${CDN}6ab2aa2f90884bdf50770c0b_2.avif`}
                    loading="lazy"
                    width="411"
                    height="320"
                    alt="Diagram of connected strategy tools"
                    className="feature_card-image"
                  />
                  <div className="xa-panel xa-panel-2">
                    <div className="xa-hline" />
                    {[1, 2, 3, 4, 5, 6, 7].map((c) => (
                      <div className={`xa-coin xa-coin-${c}`} key={c} />
                    ))}
                    <div className="xa-ico xa-ico-1">
                      <svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 16 16" fill="none" className="xa-ico-ring xa-ring-1">
                        <path d="M11.2704 8.94017C11.6404 8.74156 11.8255 8.64226 11.8793 8.58299C11.9398 8.51628 11.9431 8.51082 11.9732 8.42591C12 8.35047 12 8.23371 12 8.00018C12 7.76661 12 7.64983 11.9732 7.57437C11.9431 7.48947 11.9398 7.48398 11.8792 7.41729C11.8254 7.35801 11.6404 7.25875 11.2704 7.06023C10.822 6.81963 10.5258 6.36766 10.4946 5.88123C10.4623 5.37675 10.4462 5.12451 10.413 5.04913C10.3823 4.97934 10.3875 4.98748 10.3373 4.93011C10.283 4.86815 10.1782 4.81072 9.96855 4.69586C9.75979 4.5815 9.65541 4.52431 9.57291 4.51216C9.50175 4.50167 9.50107 4.50168 9.43009 4.51329C9.34779 4.52675 9.15599 4.6358 8.7724 4.85392C8.2998 5.12264 7.70083 5.12262 7.22823 4.85389C6.84465 4.63577 6.65286 4.52671 6.57056 4.51325C6.49958 4.50164 6.49889 4.50163 6.42773 4.51212C6.34523 4.52427 6.24085 4.58146 6.03209 4.69582C5.82249 4.81065 5.71769 4.86807 5.66346 4.93001C5.61323 4.98738 5.61843 4.9792 5.58771 5.04899C5.55454 5.12434 5.53833 5.37663 5.50591 5.88121C5.47465 6.36768 5.17818 6.81968 4.7296 7.06027C4.35963 7.2587 4.17464 7.35792 4.1208 7.41719C4.06022 7.48389 4.05693 7.48939 4.02679 7.5743C4 7.64977 4 7.76657 4 8.00018C4 8.23375 4 8.35053 4.02678 8.42599C4.05691 8.5109 4.06019 8.51638 4.12077 8.58308C4.17459 8.64235 4.35959 8.74161 4.72958 8.94013C5.178 9.18073 5.47424 9.6327 5.50538 10.1191C5.53767 10.6236 5.55382 10.8759 5.58698 10.9512C5.61769 11.021 5.61251 11.0129 5.66273 11.0703C5.71697 11.1322 5.8218 11.1896 6.03145 11.3045C6.24026 11.4189 6.34467 11.4761 6.42719 11.4882C6.49835 11.4987 6.49907 11.4987 6.57005 11.4871C6.65237 11.4736 6.8441 11.3645 7.22754 11.1464C7.70052 10.8773 8.30011 10.8772 8.77309 11.1463C9.15655 11.3645 9.34828 11.4736 9.4306 11.4871C9.50158 11.4987 9.50229 11.4987 9.57345 11.4882C9.65598 11.4761 9.76038 11.4189 9.96918 11.3045C10.1789 11.1896 10.2837 11.1321 10.338 11.0702C10.3882 11.0128 10.383 11.0209 10.4137 10.9511C10.4469 10.8757 10.463 10.6235 10.4951 10.1191C10.5262 9.63272 10.8222 9.18078 11.2704 8.94017Z" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" />
                        <circle cx="8.00016" cy="8.00016" r="1.16667" stroke="currentColor" strokeWidth="0.929995" />
                        <path d="M12.6668 1.3335V3.23921C11.4643 2.06037 9.81713 1.3335 8.00016 1.3335C4.31826 1.3335 1.3335 4.31826 1.3335 8.00016C1.3335 8.9483 1.53143 9.85021 1.88822 10.6668M3.3335 14.6668V12.7611C4.536 13.94 6.18319 14.6668 8.00016 14.6668C11.6821 14.6668 14.6668 11.6821 14.6668 8.00016C14.6668 7.05202 14.4689 6.15011 14.1121 5.3335" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                    </div>
                    <div className="xa-ico xa-ico-2">
                      <svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 16 16" fill="none" className="xa-ico-ring xa-ring-2">
                        <path d="M12.4106 13.3333H12.7374C13.504 13.3333 14.1137 12.984 14.6612 12.4956C16.0519 11.255 12.7827 9.99992 11.6666 9.99992M10.3333 3.3791C10.4846 3.34907 10.6418 3.33325 10.8031 3.33325C12.0164 3.33325 12.9999 4.22868 12.9999 5.33325C12.9999 6.43782 12.0164 7.33325 10.8031 7.33325C10.6418 7.33325 10.4846 7.31743 10.3333 7.28741" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" />
                        <path d="M2.98754 10.7407C2.20156 11.1619 0.140758 12.022 1.39592 13.0982C2.00906 13.6239 2.69194 13.9999 3.55048 13.9999H8.44952C9.30806 13.9999 9.99094 13.6239 10.6041 13.0982C11.8592 12.022 9.79844 11.1619 9.01246 10.7407C7.16934 9.75299 4.83066 9.75299 2.98754 10.7407Z" stroke="currentColor" strokeWidth="0.929995" />
                        <path d="M8.66667 4.99992C8.66667 6.47268 7.47276 7.66659 6 7.66659C4.52724 7.66659 3.33333 6.47268 3.33333 4.99992C3.33333 3.52716 4.52724 2.33325 6 2.33325C7.47276 2.33325 8.66667 3.52716 8.66667 4.99992Z" stroke="currentColor" strokeWidth="0.929995" />
                      </svg>
                    </div>
                    <div className="xa-ico xa-ico-3">
                      <svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 16 16" fill="none" className="xa-ico-ring xa-ring-3">
                        <ellipse cx="10.3333" cy="7.33333" rx="4.33333" ry="1.33333" stroke="currentColor" strokeWidth="0.929995" />
                        <path d="M14.6667 10.3335C14.6667 11.0699 12.7266 11.6668 10.3333 11.6668C7.9401 11.6668 6 11.0699 6 10.3335" stroke="currentColor" strokeWidth="0.929995" />
                        <path d="M14.6667 7.3335V13.2002C14.6667 14.0102 12.7266 14.6668 10.3333 14.6668C7.9401 14.6668 6 14.0102 6 13.2002V7.3335" stroke="currentColor" strokeWidth="0.929995" />
                        <ellipse cx="5.66683" cy="2.66683" rx="4.33333" ry="1.33333" stroke="currentColor" strokeWidth="0.929995" />
                        <path d="M10 4.00008V2.66675" stroke="currentColor" strokeWidth="0.929995" />
                      </svg>
                    </div>
                    <div className="xa-pill xa-pill-1">
                      <div className="xa-pill-item">
                        <svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 16 16" fill="none" className="xa-pi">
                          <path d="M4.33325 11.6667L4.33325 9.66675M7.66659 11.6667L7.66659 5.66675M10.9999 11.6667V9.00008" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" />
                          <path d="M14.3333 3.66675C14.3333 4.77132 13.4378 5.66675 12.3333 5.66675C11.2287 5.66675 10.3333 4.77132 10.3333 3.66675C10.3333 2.56218 11.2287 1.66675 12.3333 1.66675C13.4378 1.66675 14.3333 2.56218 14.3333 3.66675Z" stroke="currentColor" strokeWidth="0.929995" />
                          <path d="M14.3304 7.33341C14.3304 7.33341 14.3334 7.55977 14.3334 8.0001C14.3334 10.9857 14.3334 12.4784 13.4059 13.4059C12.4784 14.3334 10.9856 14.3334 8.00008 14.3334C5.01452 14.3334 3.52174 14.3334 2.59424 13.4059C1.66675 12.4784 1.66675 10.9857 1.66675 8.0001C1.66675 5.01454 1.66675 3.52176 2.59424 2.59426C3.52174 1.66677 5.01452 1.66677 8.00008 1.66677L8.66675 1.66675" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                        <div className="xa-pill-text">Semantic search</div>
                      </div>
                      <div className="xa-pill-item">
                        <svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 16 16" fill="none" className="xa-pi">
                          <path d="M11.3332 7.99984C11.3332 9.84077 9.84077 11.3332 7.99984 11.3332C6.15889 11.3332 4.6665 9.84077 4.6665 7.99984C4.6665 6.15889 6.15889 4.6665 7.99984 4.6665" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" />
                          <path d="M9.33325 1.46661C8.90245 1.37916 8.45652 1.33325 7.99992 1.33325C4.31802 1.33325 1.33325 4.31802 1.33325 7.99992C1.33325 11.6818 4.31802 14.6666 7.99992 14.6666C11.6818 14.6666 14.6666 11.6818 14.6666 7.99992C14.6666 7.54332 14.6207 7.09738 14.5333 6.66658" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" />
                          <path d="M8.02002 7.97493L11.0553 4.93965M13.1601 2.89633L12.7913 1.57157C12.7234 1.35333 12.4608 1.26635 12.2838 1.411C11.3264 2.19338 10.2834 3.24719 11.1352 4.90938C12.8513 5.70962 13.8309 4.63048 14.5821 3.72345C14.7315 3.54299 14.6414 3.2717 14.4163 3.20662L13.1601 2.89633Z" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                        <div className="xa-pill-text">Smart Fill</div>
                      </div>
                    </div>
                    <div className="xa-pill xa-pill-2">
                      <div className="xa-pill-item">
                        <svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 16 16" fill="none" className="xa-pi">
                          <ellipse cx="8.00008" cy="3.3335" rx="5.33333" ry="2" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" strokeLinejoin="round" />
                          <path d="M13.3334 8C13.3334 9.10457 10.9456 10 8.00008 10C5.05456 10 2.66675 9.10457 2.66675 8" stroke="currentColor" strokeWidth="0.929995" />
                          <path d="M13.3334 3.3335V12.6668C13.3334 13.7714 10.9456 14.6668 8.00008 14.6668C5.05456 14.6668 2.66675 13.7714 2.66675 12.6668V3.3335" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" strokeLinejoin="round" />
                          <path d="M5.33325 5.3335V6.66683" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" strokeLinejoin="round" />
                          <path d="M5.33325 10V11.3333" stroke="currentColor" strokeWidth="0.929995" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                        <div className="xa-pill-text">Full source export</div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Feature Card [3] */}
              <div className="card">
                <div className="feature_card-content">
                  <div className="text-label">[3]</div>
                  <AnimatedHeading as="h3" className="heading-style-h4 is-feature" text="Managed Edge Hosting & Auto-Heal" />
                  <p className="text-style-muted is-feature">
                    Instant TLS certificates, global edge CDN delivery, automated backups, and Site Doctor monitoring.
                  </p>
                </div>
                <div className="feature_card-visual">
                  <img
                    src={`${CDN}6ab2aa2f6272af36bc1f05e6_3.avif`}
                    loading="lazy"
                    width="411"
                    height="320"
                    alt="Hosting activity and deployment health overview"
                    className="feature_card-image"
                  />
                  <div className="xa-panel xa-panel-3">
                    <div className="xa-head">
                      <div className="xa-title">Extreme Studio Credits</div>
                      <div className="xa-yearly">Monthly ▾</div>
                    </div>
                    <div className="xa-total">
                      <div className="xa-odo xa-odo-lg">
                        <OdometerDigit target={1} />
                        <div className="xa-sep">,</div>
                        <OdometerDigit target={0} />
                        <OdometerDigit target={0} />
                        <OdometerDigit target={0} />
                      </div>
                      <div className="xa-legend">
                        150 <span className="xa-sq-l">■</span> 500 <span className="xa-sq-o">■</span> 1,000
                      </div>
                    </div>
                    <div className="xa-dash" />
                    <div className="xa-grid">
                      {HEATMAP_CELLS.map((variant, idx) => (
                        <div
                          key={idx}
                          className={`xa-cell${variant ? ` xa-cell-${variant}` : ""}`}
                        />
                      ))}
                    </div>
                    <div className="xa-months">
                      {MONTHS_12.map((m) => (
                        <div className="xa-m12" key={m}>{m}</div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Benefits Section */}
        <section className="section_results">
          <div className="container-large">
            <div className="section-header">
              <div className="section-heading center">
                <div className="eyebrow">The benefits you get</div>
                <AnimatedHeading className="heading-style-h2 is-gradient is-benefits" text="Ship production websites in minutes, not months" />
              </div>
              <div className="desktop-show">
                <ActionButton to="/marketplace" label="Open Marketplace" />
              </div>
            </div>
            <div className="benefit_grid">
              {BENEFITS.map((b) => (
                <div className="card" key={b.title}>
                  <div className="benefit_card-content">
                    <img src={b.icon} loading="lazy" width="60" height="60" alt="" className="benefit_card-icon" />
                    <div className="benefit_card-text">
                      <AnimatedHeading as="h3" className="heading-style-h4" text={b.title} />
                      <p className="text-style-muted">{b.desc}</p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
            <div className="desktop-hide">
              <ActionButton to="/marketplace" label="Open Marketplace" />
            </div>
          </div>
        </section>

        {/* Featured Testimonial Panel */}
        <section className="section_reviews">
          <div className="container-large">
            <div className="testimonial_panel">
              <p className="testimonial_quote">
                “With Site Studio, our team moved from browsing verified React templates to customizing brand copy with Smart Fill and deploying to a live custom domain in one afternoon.”
              </p>
              <div className="testimonial_footer">
                <div className="testimonial_person">
                  <img
                    src={`${CDN}6ab2b687260854cfbde0f858_image.avif`}
                    loading="lazy"
                    width="52"
                    height="52"
                    alt="Aria Verma"
                    className="testimonial_img"
                  />
                  <div>
                    <p className="testimonial_person-name">Aria Verma</p>
                    <p className="text-style-muted">Founder, StudioPulse Digital</p>
                  </div>
                </div>
                <div className="testimonial_stats">
                  <div className="testimonial_stat">
                    <div role="img" aria-label="40%" className="testimonial_stat-number is-count">
                      <div className="stat_reel">
                        <div className="stat_strip" data-stat-steps="4">
                          {[0, 1, 2, 3, 4].map((d) => (
                            <div className="stat_digit" key={d}>{d}</div>
                          ))}
                        </div>
                      </div>
                      <div className="stat_reel">
                        <div className="stat_strip" data-stat-steps="10">
                          {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0].map((d, i) => (
                            <div className="stat_digit" key={i}>{d}</div>
                          ))}
                        </div>
                      </div>
                      <div className="stat_digit">%</div>
                    </div>
                    <p className="testimonial_stat-label">Token pack savings on Pro Plan</p>
                  </div>
                  <div className="testimonial_stat">
                    <div role="img" aria-label="3x" className="testimonial_stat-number is-count">
                      <div className="stat_reel">
                        <div className="stat_strip" data-stat-steps="3">
                          {[0, 1, 2, 3].map((d) => (
                            <div className="stat_digit" key={d}>{d}</div>
                          ))}
                        </div>
                      </div>
                      <div className="stat_digit">x</div>
                    </div>
                    <p className="testimonial_stat-label">Hosted production sites on Extreme</p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* How It Works Timeline */}
        <section id="works" className="section_works">
          <div className="container-large">
            <div className="section-heading is-narrow">
              <p className="eyebrow">How it works</p>
              <AnimatedHeading className="heading-style-h2 is-gradient" text="How easy is it to go live with Site Studio?" />
            </div>
            <div className="steps_timeline-layout">
              <div className="steps_left-col">
                {WORK_STEPS.map((step, idx) => {
                  const isMobileOpen = openWorkMobileStep === idx;
                  const isDesktopActive = activeWorkStep === idx;
                  return (
                    <div
                      key={step.num}
                      className={`steps_content-wrap${isDesktopActive ? " is-active" : " is-dim"}`}
                      onMouseEnter={() => {
                        setIsWorkPaused(true);
                        setActiveWorkStep(idx);
                      }}
                      onMouseLeave={() => setIsWorkPaused(false)}
                      onClick={() => {
                        setActiveWorkStep(idx);
                        setOpenWorkMobileStep(isMobileOpen ? -1 : idx);
                      }}
                    >
                      <div className="steps_dot" />
                      <div className="step_content">
                        <p className="text-label is-desktop">{step.desktopLabel}</p>
                        <p className="text-label is-mobile">{step.mobileLabel}</p>
                        <h3 className="heading-style-h3">{step.title}</h3>
                        <img
                          src={`${CDN}6acd1f93ca99857cb329348d_chevron-right.svg`}
                          loading="lazy"
                          width="20"
                          height="20"
                          alt=""
                          className={`step_chevron${isMobileOpen ? " is-open" : ""}`}
                        />
                        <p className={`text-style-muted is-step${isMobileOpen ? " is-open" : ""}`}>
                          {step.desc}
                        </p>
                      </div>
                    </div>
                  );
                })}
                <div className="steps_line" />
              </div>

              <div className={`steps_visual-wrap step-${activeWorkStep + 1}`}>
                <AiArchitecture3D
                  activeStep={activeWorkStep}
                  isPaused={isWorkPaused}
                  onSelectStep={(idx) => {
                    setActiveWorkStep(idx);
                    setOpenWorkMobileStep(idx);
                  }}
                  onAutoCycleStep={() => {
                    setActiveWorkStep((prev) => (prev + 1) % WORK_STEPS.length);
                  }}
                />
              </div>
            </div>
          </div>
        </section>

        {/* Compare Table + Background Video */}
        <section id="compare" className="section_compare">
          <div className="container-large">
            <div className="section-heading">
              <p className="eyebrow">Platform comparison</p>
              <AnimatedHeading className="heading-style-h2 is-gradient" text="Why Build on Site Studio" />
              <p className="text-style-muted compare-subtext">
                See how Site Studio compares against custom agency builds and locked-in no-code platforms.
              </p>
            </div>
            <div className="compare_scroll">
              <div className="compare_table">
                <div className="compare_glass" />

                {/* Criteria Column */}
                <div className="compare_col">
                  <div className="compare_body">
                    <div className="compare_head-cell is-empty" />
                    {COMPARE_LABELS.map((item) => (
                      <div key={item.cls} className={`compare_cell is-label ${item.cls}`}>
                        <p>{item.text}</p>
                      </div>
                    ))}
                  </div>
                  <div className="compare_total is-label">
                    <p>Starting plan range:</p>
                    <p className="compare_sub">Transparent monthly tiers</p>
                  </div>
                </div>

                {/* Site Studio Column */}
                <div className="compare_col">
                  <div className="compare_body is-accent">
                    <div className="compare_head-cell">
                      <div className="compare_brand-wrap">
                        <SiteStudioLogoIcon className="compare_brand-logo is-white" />
                        <p className="compare_brand">Site Studio</p>
                      </div>
                    </div>
                    {Array.from({ length: 6 }).map((_, idx) => (
                      <div key={idx} className="compare_cell is-glyph is-start">
                        <img src={CHECK_ICON} loading="lazy" width="22" height="21" alt="Included" className="compare_xeon-icon" />
                      </div>
                    ))}
                  </div>
                  <div className="compare_total">
                    <p>$0–$50/month</p>
                  </div>
                </div>

                {/* Custom Dev Agency Column */}
                <div className="compare_col">
                  <div className="compare_body">
                    <div className="compare_head-cell">
                      <p>Custom Dev Agency</p>
                    </div>
                    <div className="compare_cell"><p>Weeks</p></div>
                    <div className="compare_cell is-glyph"><img src={CANCEL_ICON} loading="lazy" width="24" height="24" alt="Not included" className="compare_xeon-icon" /></div>
                    <div className="compare_cell is-glyph"><img src={CHECK_ICON} loading="lazy" width="22" height="21" alt="Included" className="compare_xeon-icon" /></div>
                    <div className="compare_cell is-glyph"><img src={CANCEL_ICON} loading="lazy" width="24" height="24" alt="Not included" className="compare_xeon-icon" /></div>
                    <div className="compare_cell is-glyph"><img src={CHECK_ICON} loading="lazy" width="22" height="21" alt="Included" className="compare_xeon-icon" /></div>
                    <div className="compare_cell is-glyph"><img src={CANCEL_ICON} loading="lazy" width="24" height="24" alt="Not included" className="compare_xeon-icon" /></div>
                  </div>
                  <div className="compare_total">
                    <p>$1,500+/site</p>
                  </div>
                </div>

                {/* Closed Builders Column */}
                <div className="compare_col">
                  <div className="compare_body">
                    <div className="compare_head-cell">
                      <p>Closed Builders</p>
                    </div>
                    <div className="compare_cell is-end"><p>Limited</p></div>
                    <div className="compare_cell is-glyph is-end"><img src={CHECK_ICON} loading="lazy" width="22" height="21" alt="Included" className="compare_xeon-icon" /></div>
                    <div className="compare_cell is-glyph is-end"><img src={CHECK_ICON} loading="lazy" width="22" height="21" alt="Included" className="compare_xeon-icon" /></div>
                    <div className="compare_cell is-glyph is-end"><img src={CANCEL_ICON} loading="lazy" width="24" height="24" alt="Not included" className="compare_xeon-icon" /></div>
                    <div className="compare_cell is-glyph is-end"><img src={CANCEL_ICON} loading="lazy" width="24" height="24" alt="Not included" className="compare_xeon-icon" /></div>
                    <div className="compare_cell is-glyph is-end"><img src={CANCEL_ICON} loading="lazy" width="24" height="24" alt="Not included" className="compare_xeon-icon" /></div>
                  </div>
                  <div className="compare_total">
                    <p>High Lock-In</p>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <BgVideoWithToggle
            className="background-video"
            videoId="xeon-compare-bg-video"
            poster="https://cdn.prod.website-files.com/6ab10c6812c9a26ecd26fe6f%2F6ae08316932f5be03069dc77_Animate_butterflies_and_grass_mo%E2%80%A6_20260911154700_poster.0000000.jpg"
            mp4="https://cdn.prod.website-files.com/6ab10c6812c9a26ecd26fe6f%2F6ae08316932f5be03069dc77_Animate_butterflies_and_grass_mo%E2%80%A6_20260911154700_mp4.mp4"
            webm="https://cdn.prod.website-files.com/6ab10c6812c9a26ecd26fe6f%2F6ae08316932f5be03069dc77_Animate_butterflies_and_grass_mo%E2%80%A6_20260911154700_webm.webm"
          />
          <div className="compare_overlay" />
        </section>

        {/* Pricing Section */}
        <section id="pricing" className="section_pricing">
          <div className="container-large">
            <div className="section-heading is-narrow is-gap">
              <p className="eyebrow">Pricing</p>
              <AnimatedHeading className="heading-style-h2 is-gradient" text="Plans that grow with you" />
            </div>

            <div className="pricing_tabs w-tabs">
              <div className="pricing_toggle-bar" role="group" aria-label="Billing interval">
                <button
                  type="button"
                  aria-pressed={billing === "monthly"}
                  onClick={() => handleBillingChange("monthly")}
                  className={`pricing_toggle-btn${billing === "monthly" ? " is-active" : ""}`}
                >
                  Monthly
                </button>
                <button
                  type="button"
                  aria-pressed={billing === "yearly"}
                  onClick={() => handleBillingChange("yearly")}
                  className={`pricing_toggle-btn${billing === "yearly" ? " is-active" : ""}`}
                >
                  <span>Annual</span>
                  <span className="pricing_save-badge">Save 17%</span>
                </button>
              </div>
            </div>

            <div className="pricing_grid">
              {PRICING_PLANS.map((plan, pIdx) => (
                <div className="card is-pricing" key={plan.name}>
                  <div className="pricing_card-content">
                    <div className="pricing_header">
                      {plan.badge ? (
                        <div className="pricing_name-row">
                          <AnimatedHeading as="h3" className="heading-style-h4" text={plan.name} />
                          <p className="pricing_badge">{plan.badge}</p>
                        </div>
                      ) : (
                        <AnimatedHeading as="h3" className="heading-style-h4" text={plan.name} />
                      )}
                      <p className="text-style-muted">{plan.desc}</p>
                    </div>

                    <div className="pricing_box">
                      <div className={`pricing_box-inner${plan.hasVideo ? " center" : ""}`}>
                        <div className="pricing_price-row">
                          <p className="pricing_price-part">$</p>
                          <p
                            ref={(el) => {
                              priceRefs.current[pIdx] = el;
                            }}
                            data-price-yearly={plan.yearly}
                            data-price-monthly={plan.monthly}
                            className="pricing_price-part"
                          >
                            {plan.monthly}
                          </p>
                          <p className="pricing_price-part">{billing === "yearly" ? "/year" : "/month"}</p>
                        </div>
                        <ul role="list" className="pricing_mini-list">
                          <li className={`pricing_mini-item${plan.dimItems[0] ? " is-dim" : ""}`}>
                            <div className="pricing_mini-icon is-sprite is-computer">
                              <MiniComputerIcon />
                            </div>
                            <p>{plan.miniItems[0]}</p>
                          </li>
                          <li className={`pricing_mini-item${plan.dimItems[1] ? " is-dim" : ""}`}>
                            <div className="pricing_mini-icon is-sprite is-setup">
                              <MiniGearIcon />
                            </div>
                            <p>{plan.miniItems[1]}</p>
                          </li>
                          <li className={`pricing_mini-item${plan.dimItems[2] ? " is-dim" : ""}`}>
                            <div className="pricing_mini-icon is-sprite is-star">
                              <MiniStarUserIcon />
                            </div>
                            <p>{plan.miniItems[2]}</p>
                          </li>
                        </ul>

                        {plan.hasVideo && (
                          <BgVideoWithToggle
                            className="bg-video"
                            videoId="xeon-pricing-bg-video"
                            poster="https://cdn.prod.website-files.com/6ab10c6812c9a26ecd26fe6f%2F6aeb174fe039cc0010fb45dd_remix_scene_orange_2_poster.0000000.jpg"
                            mp4="https://cdn.prod.website-files.com/6ab10c6812c9a26ecd26fe6f%2F6aeb174fe039cc0010fb45dd_remix_scene_orange_2_mp4.mp4"
                            webm="https://cdn.prod.website-files.com/6ab10c6812c9a26ecd26fe6f%2F6aeb174fe039cc0010fb45dd_remix_scene_orange_2_webm.webm"
                          />
                        )}
                      </div>
                    </div>

                    <div className="pricing_list">
                      <ul role="list" className="pricing_features">
                        {plan.features.map((feat) => (
                          <li className="pricing_feature" key={feat}>
                            <div className="pricing_feature-icon is-sprite" />
                            <p>{feat}</p>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <div className="pricing_cta">
                      <ActionButton
                        to={
                          plan.id === "free"
                            ? "/marketplace"
                            : `/subscribe?plan=${plan.id}&billing=${billing === "yearly" ? "annual" : "monthly"}`
                        }
                        label={plan.ctaLabel}
                        variant={plan.secondaryCta ? "secondary-gray" : "primary"}
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Studio Workflows & Destinations */}
        <section id="insights">
          <div className="container-large">
            <div className="section-header is-blogs">
              <div className="section-heading is-left is-blogs">
                <p className="eyebrow">Studio Workflows</p>
                <AnimatedHeading className="heading-style-h2 is-gradient is-blogs" text="Explore templates, studio tools & creator paths" />
              </div>
              <div className="desktop-show">
                <ActionButton to="/marketplace" label="Open Marketplace" />
              </div>
            </div>

            <div className="blog_list-wrap w-dyn-list">
              <div
                role="list"
                className="blog_grid is-swipe w-dyn-items"
                style={{
                  transform: `translateX(-${blogSlide * 100}%)`,
                  transition: "transform 0.45s cubic-bezier(0.22, 1, 0.36, 1)",
                }}
              >
                {BLOG_POSTS.map((post) => (
                  <div role="listitem" className="blog_item is-slide w-dyn-item" key={post.title}>
                    <Link
                      to={post.to}
                      className="blog_card w-inline-block"
                    >
                      <img src={post.img} loading="lazy" width="1232" height="1660" alt={post.title} className="card-bg" />
                      <div className="blog_card-blur" />
                      <div className="card-overlay" />
                      <p className="blog_chip">{post.chip}</p>
                      <div className="blog_info">
                        <p className="blog_card-date">{post.date}</p>
                        <AnimatedHeading as="h3" className="blog_card-title" text={post.title} />
                      </div>
                    </Link>
                  </div>
                ))}
              </div>
            </div>

            <div className="blog_slider-nav">
              <button
                type="button"
                aria-label="Previous post"
                className="blog_slider-btn"
                onClick={() => setBlogSlide((s) => Math.max(0, s - 1))}
              >
                <img src={`${CDN}6acd1f93ca99857cb329348d_chevron-right.svg`} loading="lazy" width="20" height="20" alt="" className="blog_slider-icon is-prev" />
              </button>
              <div className="blog_slider-dots">
                {BLOG_POSTS.map((p, idx) => (
                  <button
                    key={p.title}
                    type="button"
                    aria-label={`Slide ${idx + 1}`}
                    onClick={() => setBlogSlide(idx)}
                    className={`blog_slider-dot${blogSlide === idx ? " is-active" : ""}`}
                  />
                ))}
              </div>
              <button
                type="button"
                aria-label="Next post"
                className="blog_slider-btn is-next"
                onClick={() => setBlogSlide((s) => Math.min(BLOG_POSTS.length - 1, s + 1))}
              >
                <img src={`${CDN}6acd1f93ca99857cb329348d_chevron-right.svg`} loading="lazy" width="20" height="20" alt="" className="blog_slider-icon" />
              </button>
            </div>
          </div>
        </section>

        {/* FAQ Section */}
        <section id="faq" className="section_faq">
          <div className="container-large">
            <div className="faq_layout">
              <div className="faq_side">
                <div className="section-heading is-center">
                  <div className="eyebrow">FAQ’s</div>
                  <AnimatedHeading className="heading-style-h2 is-gradient" lines={["Questions?", "We’re glad you asked."]} />
                </div>
                <div className="faq_contact">
                  <img
                    src={`${CDN}6ac37c4f0e50e273386498e2_faq-photo.avif`}
                    loading="lazy"
                    width="294"
                    height="348"
                    alt="Site Studio team support"
                    className="faq_contact-img"
                  />
                  <p className="heading-style-h5">More questions?</p>
                  <div className="tag is-available">
                    <div className="faq_dot" />
                    Available
                  </div>
                  <Link to="/contact" className="text-style-link is-muted">
                    Contact Site Studio support
                  </Link>
                </div>
              </div>

              <div id="w-node-_7ac434d1-2d45-2a15-940c-30d81dc9803e-1dc9802c" className="faq_list">
                {FAQ_ITEMS.map((item, idx) => {
                  const isOpen = openFaq === idx;
                  return (
                    <div
                      key={item.q}
                      className="faq_item is-hover"
                      onClick={() => setOpenFaq(isOpen ? -1 : idx)}
                    >
                      <div className="faq_summary" role="button" tabIndex={0} aria-expanded={isOpen}>
                        <p className="faq_number">{idx + 1}</p>
                        <AnimatedHeading as="h3" className="heading-style-h5" text={item.q} />
                        <div className="faq_icon">
                          <div className={`faq_icon-line${isOpen ? " is-open" : ""}`} />
                          <div className={`faq_icon-line is-v${isOpen ? " is-open" : ""}`} />
                        </div>
                      </div>
                      <div className={`faq_answer-wrap${isOpen ? " is-open" : ""}`}>
                        <div className="faq_answer-inner">
                          <p className="faq_answer">{item.a}</p>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer id="contact" className="footer">
        <div className="container-large">
          <div className="footer_wrap">
            <div className="footer_cta">
              <div className="section-heading is-flush">
                <p className="eyebrow">Get started today</p>
                <AnimatedHeading className="heading-style-h2 is-gradient" text="Ready to customize, deploy, and scale with Site Studio?" />
              </div>
              <div className="footer_cta-buttons">
                <ActionButton to="/marketplace" label="Browse Marketplace" />
                <ActionButton
                  to="/contact"
                  label="Contact Support"
                  variant="secondary"
                />
              </div>
              <BgVideoWithToggle
                className="cta_bg"
                videoId="xeon-footer-bg-video"
                poster="https://cdn.prod.website-files.com/6ab10c6812c9a26ecd26fe6f%2F6ae082ffd1446cf969086e9f_glass-animation-5_poster.0000000.jpg"
                mp4="https://cdn.prod.website-files.com/6ab10c6812c9a26ecd26fe6f%2F6ae082ffd1446cf969086e9f_glass-animation-5_mp4.mp4"
                webm="https://cdn.prod.website-files.com/6ab10c6812c9a26ecd26fe6f%2F6ae082ffd1446cf969086e9f_glass-animation-5_webm.webm"
              />
            </div>

            <div className="footer_main">
              <div className="footer_brand">
                <div className="footer_logo-row">
                  <SiteStudioLogoIcon className="footer_logo-svg" />
                  <span className="footer_logo-wordmark">Site Studio</span>
                </div>
                <div className="footer_brand-bottom">
                  <p className="footer_tagline">
                    The premier automated website studio and production template marketplace. Discover, customize in real-time, or launch your own storefront.
                  </p>
                  <div className="footer_social">
                    <Link aria-label="Marketplace" to="/marketplace" className="footer_social-link w-inline-block">
                      <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <rect width="7" height="7" x="3" y="3" rx="1" />
                        <rect width="7" height="7" x="14" y="3" rx="1" />
                        <rect width="7" height="7" x="14" y="14" rx="1" />
                        <rect width="7" height="7" x="3" y="14" rx="1" />
                      </svg>
                    </Link>
                      <Link aria-label="Live Studio" to="/studio" className="footer_social-link w-inline-block">
                        <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                          <path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z" />
                        </svg>
                      </Link>
                      <a aria-label="Email Support" href="mailto:navin@fynbosys.com" className="footer_social-link w-inline-block">
                        <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                          <rect width="20" height="16" x="2" y="4" rx="2" />
                          <path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7" />
                        </svg>
                      </a>
                  </div>
                </div>
              </div>

              <div className="footer_panel">
                <div className="footer_panel-top">
                  <div className="footer_columns">
                    <div className="footer_column">
                      <p className="footer_heading">Marketplace &amp; Studio</p>
                      {FOOTER_MAIN_LINKS.map((l) => (
                        <Link
                          key={l.label}
                          to={l.to}
                          className={`footer_link${l.to === "/" ? " w--current" : ""}`}
                        >
                          {l.label}
                        </Link>
                      ))}
                    </div>
                    <div className="footer_column">
                      <p className="footer_heading">Legal &amp; Support</p>
                      {FOOTER_UTILITY_LINKS.map((l) => (
                        <Link
                          key={l.label}
                          to={l.to}
                          className="footer_link"
                        >
                          {l.label}
                        </Link>
                      ))}
                    </div>
                    <a
                      href="#top"
                      onClick={(e) => scrollToTarget(e, "#top")}
                      className="footer_top-mobile"
                    >
                      <span>Back to the top</span>
                      <span className="footer_top-mobile-icon">↑</span>
                    </a>
                  </div>

                  <div className="footer_newsletter">
                    <p className="footer_heading">Template releases &amp; updates</p>
                    <div className="w-form">
                      <form onSubmit={handleNewsletterSubmit} className="footer_newsletter-form" noValidate>
                        <input
                          className="footer_input w-input"
                          maxLength={256}
                          aria-label="Email address"
                          placeholder="Email*"
                          type="email"
                          value={newsletterEmail}
                          onChange={(e) => setNewsletterEmail(e.target.value)}
                          required
                        />
                        <input
                          type="submit"
                          className="footer_subscribe w-button"
                          value={newsletterStatus === "submitting" ? "Subscribing..." : "Subscribe"}
                          disabled={newsletterStatus === "submitting"}
                        />
                      </form>
                      {newsletterStatus === "success" && (
                        <div className="form_message-success w-form-done" role="status">
                          <div>You&#39;re subscribed! Watch your inbox for Site Studio releases and updates.</div>
                        </div>
                      )}
                      {newsletterStatus === "error" && (
                        <div className="form_message-error w-form-fail" role="alert">
                          <div>We couldn&#39;t subscribe you right now. Please check your email and try again.</div>
                        </div>
                      )}
                    </div>
                  </div>
                </div>

                <div className="footer_bottom">
                  <div className="footer_legal">
                    <p className="footer_legal-item">© {new Date().getFullYear()} Site Studio Inc.</p>
                    <div className="footer_divider" />
                    <div className="footer_legal-item">
                      <p>Support:</p>
                      <a href="mailto:navin@fynbosys.com" className="text-style-link">navin@fynbosys.com</a>
                    </div>
                    <div className="footer_divider" />
                    <div className="footer_legal-item">
                      <Link to="/creator/setup" className="text-style-link">Creator Program</Link>
                    </div>
                  </div>
                  <a
                    href="#top"
                    onClick={(e) => scrollToTarget(e, "#top")}
                    className="footer_top-link w-inline-block"
                  >
                    <p>Back to the top</p>
                    <p className="footer_top-btn">↑</p>
                  </a>
                </div>
              </div>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
