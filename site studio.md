# Site Studio (AI Site Studio)

**Site Studio** is a full-stack AI website builder, template marketplace, and one-click cloud hosting platform. Users can search or browse verified templates, customize copy and branding in a live canvas using AI (**Smart Fill**), generate complete static or full-stack applications in **Studio**, and deploy or sell their sites on the marketplace.

---

## Key Features

- **AI Studio Builder (`/studio`)**
  - Multi-agent pipeline (Planning, UI Designer, Architect, DB Schema, Backend Dev, Frontend Dev, SEO & A11y, Testing & Audit, Packaging).
  - Automatically selects **Static (`HTML · CSS · JavaScript`)** for showcase/portfolio sites or **Full-Stack (`React / Vue / Angular + FastAPI + PostgreSQL`)** for SaaS, Tech, E-Commerce, ATS, payment, and database-driven apps.
  - Live streaming agent progress, interactive color palette tuning, and downloadable `.zip` source packages.
- **Template Marketplace (`/marketplace`)**
  - Semantic vector search powered by Gemini embeddings and Qdrant.
  - Live sandboxed preview & demo runner (supports both static HTML and React/Vue/Angular apps in-browser).
  - Creator storefront & resale licensing.
- **Deployments & Auto-Heal (`/deployments`)**
  - One-click deployments with platform subdomains (`*.aisitestudio.com`), custom domain mapping, TLS, visitor telemetry, and production readiness checks.
  - Autonomous & manual **Auto-Heal** repairs (`5` credits per repair).
- **Payments, Credits & Plans**
  - Supports **Razorpay** and **Stripe** for **Pro** / **Extreme** subscriptions, one-time token packs, and template purchases, with live FX currency conversion.

---

## Tech Stack

- **Frontend**: React 19, Vite 8, React Router (`react-router-dom` alias to `react-router` v8), Zustand, Framer Motion, Vanilla CSS + Tailwind CSS.
- **Backend**: FastAPI (Python 3.12), SQLAlchemy 2.0 (asyncpg), Alembic, Pydantic, Celery (Redis), PostgreSQL.
- **Vector Search**: Qdrant (`3072`-dim embeddings).
- **AI Providers**: Google Gemini, Groq, Cline/Ollama local fallback.

---

## Project Structure

```text
AI-Site-Studio-main/
├── backend/
│   ├── alembic/                 # Database migrations
│   └── app/
│       ├── api/v1/routes/       # FastAPI routes (auth, studio, payment, deployments, preview, etc.)
│       ├── core/                # Config, DB engines, security, plans, local project manager
│       ├── models/              # SQLAlchemy ORM models
│       ├── repositories/        # Data access layer
│       ├── schemas/             # Pydantic request/response schemas
│       └── services/            # AI, Studio pipeline, scaffold, auditor, location, entitlement services
└── frontend/
    └── src/
        ├── app/                 # Page components (studio, dashboard, marketplace, deployments, checkout, etc.)
        ├── components/          # Shared UI & landing page components
        └── store/               # Zustand stores (authStore, currencyStore, etc.)
```

---

## Quick Start

### Backend
```bash
cd backend
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm run dev
```

### Tests
```bash
cd backend
pytest
```
