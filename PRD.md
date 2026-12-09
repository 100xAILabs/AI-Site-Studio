# Product Requirements Document (PRD)
## Project Name: AI Site Studio
## Status: Live Draft

---

## 1. Executive Summary & Objective

**AI Site Studio** is an **AI Website Builder, Template Marketplace, and Cloud Hosting Platform**. Traditional template marketplaces sell static codebases that users must manually download, configure, populate with custom copy, and deploy on their own.

**AI Site Studio solves this by combining an end-to-end AI Website Builder with a live marketplace:**
*   **AI Website Builder (Studio):** Users describe their website in natural language, review an AI-generated sitemap and color palette, and let specialized AI agents build a responsive, animated website ready for live preview, download, or one-click hosting.
*   **Discovery:** Users can perform semantic searches using natural language to find matched templates.
*   **Customization:** Users can preview templates live, populate website copy using **Smart Fill** (AI Fill), and apply tailored color palettes for their brand and industry.
*   **Hosting & Auto-Heal:** Users can deploy built or customized websites in one click with managed TLS, custom domains, visitor telemetry, and automated **Auto-Heal** repairs.
*   **Admin/Creator Ingestion:** Automated scanners parse uploaded ZIPs or Git repositories to verify template quality, auto-tag features, and generate metadata.

---

## 2. Product Features & Scope

### A. AI Website Builder (`/studio`)
*   **Guided Natural-Language Planning:** Users enter unlimited project details, select single-page or multi-page structure, choose a category/site type, and receive a structured sitemap with customizable sections and color palette.
*   **Multi-Agent Website Generation:** Coordinated AI agents (Planning, UI Designer, Architect, Frontend Dev, SEO & A11y, Testing & Audit, Packaging) stream live progress while generating responsive, visibly animated websites with zero-dependency motion and mobile-first layouts.
*   **Live Preview & Export:** Generated websites can be previewed immediately in the browser, exported as clean `.zip` packages, deployed to live hosting, or listed on the marketplace.

### B. Template Discovery & Semantic Vector Search
*   **Keyword & Taxonomy Search:** Filter templates by framework (`React`, `NextJS`, `Vue`, `Svelte`, `Angular`, `HTML`), tags, price, and category.
*   **AI Semantic Search:** Users search with natural-language intent (e.g. *"dark-mode SaaS dashboard with clean typography"*).
*   **LLM Re-ranking:** A Gemini re-ranking pipeline orders semantic candidates by relevance to the user's query.

### C. Interactive Preview Builder & Smart Fill
*   **Live Preview Canvas:** Renders HTML and modern framework templates inside an interactive browser canvas with desktop, tablet, and mobile viewport toggles.
*   **AI-Powered Copywriting:** Generates headlines, taglines, service descriptions, and CTAs tailored to the user's business.
*   **Color Palette Suggestions:** Generates cohesive hex color palettes (primary, accent, surface, background, text) matching the selected mood.
*   **Pre-purchase Protection:** Applies dynamic watermarks on preview assets prior to purchase or Pro/Extreme licensing.

### D. Cloud Hosting, Custom Domains & Auto-Heal (`/deployments`)
*   **One-Click Hosting:** Publishes websites to platform subdomains (`*.aisitestudio.com`) or connected custom domains with managed TLS.
*   **Production Diagnostics & Telemetry:** Tracks live visitor counts, device/referrer breakdowns, deployment logs, and production readiness checks.
*   **Autonomous Auto-Heal:** Detects broken assets or layout/runtime issues and applies automated patches (consuming 5 AI credits per repair).

### E. Developer & Admin Portal
*   **Project Uploader:** Upload website templates via ZIP archive or Git Clone pipeline.
*   **Automated Quality Audit:** Validates uploaded archives, checks responsiveness and link integrity, and prevents unsafe files.
*   **AI Metadata Tagging:** Scans template source code to generate titles, descriptions, categories, feature lists, and improvement suggestions.

### F. Billing, Plans, AI Credits & Licensing
*   **Dual Payment Gateways:** Supports **Stripe** and **Razorpay** with live FX currency conversion and location-aware currency preferences.
*   **Subscription Plans & Token Packs:** Supports Free, **Pro**, and **Extreme** tiers along with one-time AI credit packs for Website Builder generations, Smart Fill, and Auto-Heal.
*   **Licensing Rules:** Offers "Regular" and "Extended" usage licenses for marketplace templates.

---

## 3. Tech Stack & Environment Architecture

| Layer | Technologies Used |
| :--- | :--- |
| **Frontend Framework** | React 19, Vite 8, React Router DOM, Zustand (State Management) |
| **Styles & Animations** | Vanilla CSS, Tailwind CSS, Framer Motion |
| **Backend API Gateway** | FastAPI, SQLAlchemy (asyncpg), Alembic, Pydantic, Celery |
| **Databases** | PostgreSQL (Supabase persistent layer), Redis (Caching & Job Broker) |
| **Vector DB** | Qdrant (supports dense semantic vector storage) |
| **AI Integration** | Google Gemini, Groq, Cline/Ollama local fallback |
| **Image Processing** | Pillow (image watermarking overlays) |

---

## 4. System Directory Map

Below is a map of the repository's major files and directory components:

```
ai-site-studio/
├── backend/                             # Python FastAPI REST API backend
│   ├── alembic/                         # Database schema migrations
│   ├── app/
│   │   ├── api/                         # Endpoint Router Modules
│   │   │   ├── auth.py                  # Custom OAuth + JWT authentication routes
│   │   │   ├── templates.py             # Template catalogs, listings, and uploads
│   │   │   └── search.py                # AI Semantic & Keyword query endpoints
│   │   ├── core/                        # System configuration & environment files
│   │   │   ├── config.py                # Global settings and secrets validation
│   │   │   └── storage.py               # Cloudflare R2 / Local disk binary storage wrappers
│   │   ├── models/                      # SQLAlchemy ORM Models
│   │   │   ├── user.py                  # User profiles and roles
│   │   │   ├── template.py              # Main template metadata & license definitions
│   │   │   ├── preview_session.py       # Live personalization sessions
│   │   │   ├── order.py                 # Invoice database schema
│   │   │   └── ai_history.py            # Audit records of LLM prompt usages
│   │   ├── repositories/                # Database abstraction pattern implementations
│   │   ├── schemas/                     # Pydantic schema validation structures
│   │   ├── services/                    # Core Business & AI logic services
│   │   │   ├── ai_service.py            # OpenAI copywriting & color palette prompts
│   │   │   ├── preview_service.py       # Pillow watermark overlay builder
│   │   │   ├── project_analyzer.py      # Automated zip scanner & technical audit agent
│   │   │   └── search_service.py        # Gemini dense vector embedder + Qdrant similarity
│   │   └── tasks/                       # Celery worker background tasks
│   ├── Dockerfile                       # Container deployment config
│   ├── docker-compose.yml               # PostgreSQL & Redis infrastructure config
│   └── requirements.txt                 # Backend dependencies manifest
│
└── frontend/                            # React Single Page App frontend
    ├── public/                          # Static browser assets
    ├── src/
    │   ├── App.jsx                      # Router routes configuration
    │   ├── main.jsx                     # SPA Entrypoint React hydration
    │   ├── app/                         # App pages
    │   │   ├── studio/                  # AI Website Builder workflow & live agent stream
    │   │   ├── marketplace/             # Template gallery & search page
    │   │   ├── preview/                 # Iframe sandbox custom preview UI
    │   │   ├── deployments/             # Live hosting, domains, logs & Auto-Heal console
    │   │   ├── dashboard/               # Projects, orders, profile & billing views
    │   │   └── globals.css              # Typography & styling tokens design system
    │   ├── components/                  # Global re-usable UI components
    │   │   └── support/                 # Customer care chatbot controls
    │   ├── hooks/                       # Shared React hooks
    │   └── store/                       # Zustand store modules
```

---

## 5. AI Services Detail Spec

### A. AI Copywriter & Palette Generator
*   **File Path:** [ai_service.py](file:///d:/Navin/Proj/Official/AI%20Site%20Studio/backend/app/services/ai_service.py)
*   **Operations:**
    *   `generate_business_content`: Generates JSON object with headlines, paragraphs, and CTAs utilizing structural prompts.
    *   `generate_seo`: Creates tags mapping industry keywords, descriptions, and OpenGraph variables.
    *   `generate_color_palette`: Suggestions of cohesive HEX palettes with accompanying reasoning.

### B. Project Analyzer & Technical Auditor
*   **File Path:** [project_analyzer.py](file:///d:/Navin/Proj/Official/AI%20Site%20Studio/backend/app/services/project_analyzer.py)
*   **Operations:**
    *   `analyze_zip` / `analyze_git_repo`: Extracts files, checks for backend framework triggers (e.g. Django, Flask, Express) to auto-reject backend files, and extracts page/component names.
    *   `_run_ai_analysis`: Generates template title, description, categories score distributions, performance estimates, and code optimizations.

### C. Dense Semantic Search & Re-ranking
*   **File Path:** [search_service.py](file:///d:/Navin/Proj/Official/AI%20Site%20Studio/backend/app/services/search_service.py)
*   **Operations:**
    *   `_get_gemini_embedding`: Calls Gemini `text-embedding-004` to create vector structures (3072 dimensions).
    *   `index_template`: Compiles name, tag list, category, features, typography, styles, and colors to create a dense vector description stored inside Qdrant.
    *   `semantic_search`: Conducts cosine-similarity search over Qdrant, yielding the top 30 templates.
    *   `_rank_templates`: Leverages RankGemini (LLM) to perform context-aware ranking of candidate results.

---

## 6. Core Database Schemas

### A. Template Table Model (`templates`)
*   `id`: UUID (Primary Key)
*   `title`: String (Template Name)
*   `slug`: String (SEO URL Key, Unique)
*   `short_description`: String
*   `description`: Text
*   `price`: Decimal
*   `framework`: Enum (`react`, `nextjs`, `vue`, `nuxt`, `html`, `angular`, `svelte`)
*   `thumbnail_url` & `preview_url`: String
*   `category_id`: ForeignKey (`categories.id`)

### B. Preview Session Table Model (`preview_sessions`)
*   `id`: UUID (Primary Key)
*   `template_id`: ForeignKey (`templates.id`)
*   `user_email`: String (Optional)
*   `business_data`: JSON (AI generated and personalized texts)
*   `is_ai_filled`: Boolean
*   `expires_at`: DateTime

---

## 7. Development & Verification Plan

### Automated Test Suites
Execute python endpoints verification:
```bash
cd backend
pytest
```

### Manual Verification
1. Open the local frontend server (`http://localhost:5173`).
2. Search templates using conversational phrasing in the search input (e.g., *"clean dashboard template"*).
3. Open the Preview Builder, click **AI Fill**, input business metadata, and verify generated layouts replace target copy blocks in the template preview.
