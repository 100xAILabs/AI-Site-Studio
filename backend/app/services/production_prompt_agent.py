"""Production Prompt Agent — generates deployment-ready, production-hardened build prompts."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.services.ai_service import ai_service

logger = logging.getLogger(__name__)


class ProductionPromptAgent:
    """Builds a structured, deployment-ready project specification for code-generation agents."""

    async def generate_production_prompt(
        self,
        *,
        prompt: str,
        category: str,
        genre: str,
        page_structure: str,
        stack: str,
        stack_guidance: str,
        profile_guidance: str,
        identity_note: str,
        plan: dict[str, Any],
        answers: dict[str, Any],
        image_urls: list[str],
        image_assets: list[dict[str, str]],
        provider_order: list[str],
    ) -> str:
        architecture_mandate = (
            "SINGLE-PAGE APPLICATION: Deliver only index.html (or the equivalent single route in the chosen framework). "
            "Every navigation item and CTA must target a real section on that same page with a matching id. "
            "Never emit .html links to separate pages. Include all approved sitemap content as distinct scrolling sections."
            if page_structure == "single_page"
            else "MULTI-PAGE APPLICATION: Implement every approved page as a real page/route and make all navigation links resolve to it."
        )

        user_ds = plan.get("design_system") if isinstance(plan.get("design_system"), dict) else {}
        ds_summary = ", ".join(
            f"{k}: {user_ds[k]}"
            for k in ("primary", "accent", "surface", "background", "text", "aesthetic_direction")
            if user_ds.get(k)
        )

        request = f"""You are the Production Prompt Agent. Create the complete, structured "Act as a..." project prompt that will be passed directly to code-generation agents so the resulting project is 100% production-ready and deployment-ready out of the box.
Start the generated prompt with a clear role directive such as:
"Act as a principal web architect, senior UI/UX designer, and production {stack} engineer. Your task is to design and build..."

Original request: <brief>{prompt[:100000]}</brief>
{identity_note}
Category/site type: {category} / {genre}
Chosen architecture: {page_structure}
{architecture_mandate}
{stack_guidance}
Approved sitemap and sections: {json.dumps(plan.get('pages', []), ensure_ascii=False)[:7000]}
Owner answers: {json.dumps(answers, ensure_ascii=False)[:7000]}
Visual direction: {str(plan.get('design_direction') or '')[:2500]}
Approved color palette: {ds_summary or 'Use the approved visual direction'}
Owner-uploaded images and roles: {json.dumps(image_assets[:16], ensure_ascii=False)[:6000]}
Other image URLs: {json.dumps(image_urls[:16], ensure_ascii=False)[:4000]}
{profile_guidance}
If the owner supplied no usable images, relevant stock photos will be collected and attached during generation. Use those provided URLs; mark them as illustrative, never as the owner's portrait, team, or completed projects, and preserve their source credits when supplied.

Write a thorough, clear specification with headings for:
1. Project Goal
2. Target Audience & Primary User Journey
3. Visual & Interaction Direction
4. Technology Stack & Deployment-Ready Architecture
   - Explicitly detail the chosen technology stack ({stack}).
   - If full-stack or framework-based (such as React + FastAPI + PostgreSQL, Vue + FastAPI + PostgreSQL, or Angular + FastAPI + PostgreSQL):
     * Require a valid `frontend/package.json` listing EVERY imported dependency (`react`, `react-dom`, `react-router-dom`, `lucide-react`, `axios`, etc.) AND required `devDependencies` (`typescript`, `vite`, `@vitejs/plugin-react`, `tailwindcss`, `postcss`, `autoprefixer`) so `tsc && vite build` succeeds cleanly.
     * Require `frontend/vite.config.ts` (or `.js`) with `base: './'` for universal subpath/edge deployment, and `frontend/index.html` pointing to the exact `src/main.*` entry file.
     * Require a complete FastAPI REST API backend (`backend/app/main.py`, `backend/requirements.txt` with pinned pure-Python deps, `GET /api/health` returning 200 OK, CORS middleware, and PostgreSQL/asyncpg-compatible models & schemas).
     * Require `.env.example` documenting every environment variable (`DATABASE_URL`, `VITE_API_URL`, payment/SMTP keys) with zero hardcoded secrets.
   - If static HTML: Require semantic HTML5 (`<!DOCTYPE html>`, `<meta name="viewport" content="width=device-width, initial-scale=1.0">`), modular CSS3, and clean vanilla JS with zero broken relative paths.
5. Exact Page-by-Page Scope & Component/Section Details
   - NON-LAZY ALL-DATA MANDATE: Detail every section with full, rich content using ALL provided owner answers and skills.
   - 1:1 ASSET UTILIZATION: If owner-uploaded gallery or portfolio images are provided, explicitly require a dedicated card for EVERY single uploaded photograph without omitting or repeating any image.
6. Real Content & Working Actions (use owner answers for email, mobile, phone, address, and amenities/skills; wire forms to real API endpoints with graceful error handling)
7. Image Placement & Motion System (detail the exact placement of every uploaded photo: profile photo in About/Bio, logo in Header/Footer, and all uploaded photos in the gallery/showcase with zero duplicates; specify a unified motion language with choreographed hero entrances, staggered section and image reveals, scroll-linked progress or restrained parallax where appropriate, polished navigation transitions, distinctive card and gallery interactions, tactile controls, and reduced-motion behavior. Prefer the framework already in the project such as Framer Motion or GSAP when present, otherwise implement with CSS and IntersectionObserver. Avoid layout-thrashing animation, perpetual motion on large areas, and animation-only navigation.)
8. Production Readiness & Deployment Acceptance Criteria
   - Zero TypeScript, JSX, or Python syntax errors; zero missing imports or undeclared packages.
   - Responsive across 360px mobile, 768px tablet, and desktop with zero horizontal overflow.
   - Verified `/api/health` endpoint, `.env.example`, and clean production build output (`dist/`).

Make the site distinctive, polished, responsive, and visibly animated with reduced-motion support. Treat output completeness as a priority: fully specify every requested page, section, component state, responsive behavior, and real interaction. Do not compress the brief into a minimal landing page or omit approved requirements to save tokens. Use owner answers as source of truth. Never invent facts, credentials, testimonials, prices, results, or fake backend behavior. Avoid generic filler, broken links/images, repeated card grids, and browser-default styling. No code fences. Output only the editable prompt, plain text, 1200-8000 words maximum (prefer 1800-3200 words when the project scope warrants it)."""

        result = await ai_service._generate_content(
            request,
            response_mime_type="text/plain",
            feature_name="production_prompt_agent",
            preferred_provider="groq",
            provider_order_override=provider_order,
            request_timeout_seconds=60.0,
            max_local_model_attempts=1,
        )
        build_prompt = str(result or "").strip()
        if len(build_prompt) < 400:
            raise ValueError("The Production Prompt Agent returned an incomplete build prompt. Please regenerate it.")
        return build_prompt[:60000]


production_prompt_agent = ProductionPromptAgent()
