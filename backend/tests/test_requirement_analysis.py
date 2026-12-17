import pytest
from app.services.requirement_analyzer import (
    requirement_analyzer,
    ArchitectureType,
    ProjectSpecification,
)
from app.services.studio_service import detect_stack_from_prompt
from app.services.backend_generator import SUPPORTED_STACKS
from app.services.architect_agent import architect_agent


def test_ats_tracking_classification_fullstack():
    """ATS and recruitment portals must be classified as Full-Stack with PostgreSQL and Auth."""
    prompt = "Build an ATS tracking platform for our recruitment team with candidate pipelines, resume screening, and recruiter login."
    spec: ProjectSpecification = requirement_analyzer.analyze_requirements(
        prompt=prompt,
        category="SaaS & Technology",
        genre="Applicant Tracking System",
    )

    assert spec.architecture_type == ArchitectureType.FULLSTACK
    assert spec.stack_key == "react-fastapi-postgresql"
    assert spec.frontend_framework == "react"
    assert spec.backend_required is True
    assert spec.backend_framework == "fastapi"
    assert spec.database_required is True
    assert spec.database_type == "postgresql"
    assert spec.auth_required is True
    assert spec.auth_type == "jwt_rbac"
    assert spec.deployment_target == "fullstack_container"
    assert "DATABASE_URL" in spec.required_env_vars
    assert "JWT_SECRET" in spec.required_env_vars
    assert any("ATS" in f or "Applicant" in f for f in spec.features_detected)

    # Check suggested pages
    page_names = [p.name for p in spec.suggested_pages]
    assert "Dashboard" in page_names
    assert "Jobs" in page_names
    assert "Candidates" in page_names
    assert "Pipeline" in page_names

    # Check studio_service stack detection matches
    detected_stack = detect_stack_from_prompt(prompt, "SaaS & Technology", "Applicant Tracking System")
    assert detected_stack == "react-fastapi-postgresql"


def test_ecommerce_store_classification_fullstack():
    """E-Commerce with cart and checkout must be Full-Stack with Stripe and PostgreSQL."""
    prompt = "Create an online store for luxury watches with shopping cart with stripe checkout and order management system."
    spec = requirement_analyzer.analyze_requirements(
        prompt=prompt,
        category="E-Commerce",
        genre="Storefront",
    )

    assert spec.architecture_type == ArchitectureType.FULLSTACK
    assert spec.stack_key == "react-fastapi-postgresql"
    assert spec.database_required is True
    assert spec.database_type == "postgresql"
    assert spec.payment_required is True
    assert spec.payment_gateway == "stripe"
    assert "STRIPE_SECRET_KEY" in spec.required_env_vars
    assert "DATABASE_URL" in spec.required_env_vars


def test_crm_admin_portal_classification_fullstack():
    """CRM or customer portal with database CRUD and user authentication must be Full-Stack."""
    prompt = "Build a real estate CRM system with client portal, user login system, and admin crud portal with database schema."
    spec = requirement_analyzer.analyze_requirements(
        prompt=prompt,
        category="Business",
        genre="CRM Portal",
    )

    assert spec.architecture_type == ArchitectureType.FULLSTACK
    assert spec.stack_key == "react-fastapi-postgresql"
    assert spec.database_required is True
    assert spec.database_type == "postgresql"
    assert spec.auth_required is True


def test_hybrid_website_classification():
    """Content sites with contact form or email inquiries must be Hybrid with serverless API."""
    prompt = "Design a sleek corporate website for an architectural consulting agency with an interactive contact form and quote request form to send inquiries."
    spec = requirement_analyzer.analyze_requirements(
        prompt=prompt,
        category="Business",
        genre="Consulting Agency",
    )

    assert spec.architecture_type == ArchitectureType.HYBRID
    assert spec.stack_key == "hybrid-serverless-api"
    assert spec.backend_required is True
    assert spec.backend_framework == "serverless"
    assert spec.database_required is False
    assert spec.email_required is True
    assert spec.email_service == "smtp_resend"
    assert "RESEND_API_KEY" in spec.required_env_vars
    assert spec.deployment_target == "hybrid_serverless"


def test_pure_static_website_classification():
    """Static presentation showcases with zero dynamic forms should be pure Static."""
    prompt = "Create a minimal showcase website displaying my photography gallery with external Instagram links."
    spec = requirement_analyzer.analyze_requirements(
        prompt=prompt,
        category="Portfolio",
        genre="Photography",
    )

    assert spec.architecture_type == ArchitectureType.STATIC
    assert spec.stack_key == "html-css-js"
    assert spec.backend_required is False
    assert spec.database_required is False
    assert spec.auth_required is False


def test_developer_skills_scrubbing_preserves_portfolio():
    """
    When an author lists resume skills ('I am a full stack React, Python, PostgreSQL developer'),
    the analyzer scrubs the skills and does not mistakenly generate an enterprise SaaS backend for a personal portfolio.
    """
    prompt = "I am a full stack software engineer with 6 years experience in React, Python, PostgreSQL, and FastAPI. Build my personal developer portfolio showcasing my past work and projects."
    spec = requirement_analyzer.analyze_requirements(
        prompt=prompt,
        category="Portfolio",
        genre="Developer Portfolio",
    )

    # Should NOT be classified as fullstack SaaS
    assert spec.architecture_type in {ArchitectureType.STATIC, ArchitectureType.HYBRID}
    assert spec.stack_key in {"html-css-js", "hybrid-serverless-api"}
    assert spec.database_required is False


def test_explicit_stack_override():
    """Explicit requested stack must always be honored."""
    prompt = "Build a local bakery menu website."
    spec = requirement_analyzer.analyze_requirements(
        prompt=prompt,
        category="Restaurant",
        genre="Bakery",
        requested_stack="react-fastapi-postgresql",
    )
    assert spec.architecture_type == ArchitectureType.FULLSTACK
    assert spec.stack_key == "react-fastapi-postgresql"

    spec_static = requirement_analyzer.analyze_requirements(
        prompt=prompt,
        category="Restaurant",
        genre="Bakery",
        requested_stack="html-css-js",
    )
    assert spec_static.architecture_type == ArchitectureType.STATIC
    assert spec_static.stack_key == "html-css-js"


def test_explicit_framework_directive():
    """Explicit framework directive in prompt must be honored."""
    prompt = "Build a modern portfolio for a 3D designer using Vue.js."
    spec = requirement_analyzer.analyze_requirements(
        prompt=prompt,
        category="Portfolio",
        genre="3D Designer",
    )
    assert spec.architecture_type == ArchitectureType.FULLSTACK
    assert spec.stack_key == "vue-fastapi-postgresql"
    assert spec.frontend_framework == "vue"


def test_supported_stacks_integrity():
    """Ensure all stacks defined in requirement analyzer exist in backend generator SUPPORTED_STACKS."""
    for stack in ["html-css-js", "hybrid-serverless-api", "react-fastapi-postgresql", "vue-fastapi-postgresql", "angular-fastapi-postgresql"]:
        assert stack in SUPPORTED_STACKS
        assert "label" in SUPPORTED_STACKS[stack]
        assert "frontend" in SUPPORTED_STACKS[stack]


def test_architect_agent_embeds_project_specification():
    """Architect manifest must carry the authoritative project specification."""
    spec = requirement_analyzer.analyze_requirements(
        prompt="Build an ATS tracking platform for recruiters",
        category="SaaS & Technology",
        genre="ATS",
    )
    plan = {
        "title": "RecruitAI ATS",
        "pages": [
            {"name": "Dashboard", "filename": "index.html", "purpose": "Overview"},
            {"name": "Candidates", "filename": "candidates.html", "purpose": "Candidate List"},
        ],
        "project_specification": spec.model_dump(),
    }
    manifest = architect_agent._build_fallback_manifest(
        prompt="Build an ATS tracking platform for recruiters",
        category="SaaS & Technology",
        genre="ATS",
        plan=plan,
        answers={},
        stack=spec.stack_key,
    )
    assert "project_specification" in manifest
    assert manifest["project_specification"]["architecture_type"] == "fullstack"
    assert manifest["project_specification"]["stack_key"] == "react-fastapi-postgresql"
    assert manifest["project_specification"]["database_type"] == "postgresql"


def test_saas_tech_ecommerce_and_fullstack_prompts_classify_fullstack():
    """SaaS, Tech, E-Commerce, and explicit full-stack website prompts must build full-stack frontend + backend."""
    saas_spec = requirement_analyzer.analyze_requirements(
        prompt="Build a full stack SaaS website with pricing plans and analytics.",
        category="SaaS & Technology",
        genre="SaaS",
    )
    assert saas_spec.architecture_type == ArchitectureType.FULLSTACK
    assert saas_spec.stack_key == "react-fastapi-postgresql"
    assert saas_spec.backend_required is True

    tech_spec = requirement_analyzer.analyze_requirements(
        prompt="Create a modern tech platform website with pricing tiers.",
        category="Technology",
        genre="Tech Startup",
    )
    assert tech_spec.architecture_type == ArchitectureType.FULLSTACK
    assert tech_spec.stack_key == "react-fastapi-postgresql"
    assert tech_spec.backend_required is True

    ecom_spec = requirement_analyzer.analyze_requirements(
        prompt="Create an e-commerce website with product pricing and catalog.",
        category="E-Commerce",
        genre="Online Store",
    )
    assert ecom_spec.architecture_type == ArchitectureType.FULLSTACK
    assert ecom_spec.stack_key == "react-fastapi-postgresql"
    assert ecom_spec.backend_required is True


@pytest.mark.asyncio
async def test_fullstack_scaffold_fallback_produces_valid_backend_and_react_frontend(monkeypatch):
    """Even when AI providers fail during codegen, full-stack projects must still produce runnable backend + React frontend files."""
    from app.services.backend_generator import backend_generator
    from app.services.framework_auditor import framework_auditor
    from app.services.ai_service import ai_service

    async def fail_ai(*args, **kwargs):
        raise RuntimeError("Simulated provider outage")

    monkeypatch.setattr(ai_service, "_generate_content", fail_ai)

    architecture = {
        "db_tables": [{"name": "plans", "columns": [{"name": "id", "type": "Integer"}, {"name": "name", "type": "String"}]}],
        "api_routes": [{"method": "GET", "path": "/api/plans", "description": "List pricing plans"}],
        "auth_strategy": "jwt",
        "stripe_needed": True,
        "required_env_vars": ["DATABASE_URL", "JWT_SECRET", "STRIPE_SECRET_KEY"],
    }
    plan = {
        "title": "CloudPulse SaaS",
        "pages": [
            {"name": "Home", "filename": "index.html", "purpose": "Landing page"},
            {"name": "Pricing", "filename": "pricing.html", "purpose": "Subscription tiers"},
        ],
    }

    backend_files = await backend_generator.generate_all_files(
        architecture=architecture,
        stack_key="react-fastapi-postgresql",
        prompt="Build a full stack SaaS website with pricing plans",
    )
    assert any(p.endswith("main.py") for p in backend_files)
    assert "docker-compose.yml" in backend_files
    assert framework_auditor.check_python_syntax(backend_files) == []

    frontend_pairs = await backend_generator.generate_react_frontend(
        architecture=architecture,
        stack_key="react-fastapi-postgresql",
        prompt="Build a full stack SaaS website with pricing plans",
        plan=plan,
        design="Modern SaaS palette",
        answers={},
        image_context="",
    )
    frontend_files = dict(frontend_pairs)
    assert "frontend/package.json" in frontend_files
    assert "frontend/src/App.tsx" in frontend_files
    assert "frontend/vite.config.ts" in frontend_files
    assert "frontend/src/index.css" in frontend_files
    assert "frontend/src/styles/theme.css" in frontend_files


def test_post_plan_chooses_fullstack_when_plan_needs_backend():
    """Post-plan analysis selects Full-Stack (React + FastAPI + PostgreSQL) when planned pages need DB/auth/CRUD."""
    plan = {
        "title": "Clinic Booking Hub",
        "summary": "Patient portal with login, appointment booking database, and admin dashboard.",
        "pages": [
            {"name": "Home", "filename": "index.html", "purpose": "Overview", "sections": ["Hero", "Services"]},
            {"name": "Dashboard", "filename": "dashboard.html", "purpose": "Manage appointments", "sections": ["Bookings Table", "CRUD Modal"]},
            {"name": "Login", "filename": "login.html", "purpose": "User sign in", "sections": ["JWT Login Form"]},
        ],
    }
    spec = requirement_analyzer.analyze_post_plan(
        prompt="Create a modern clinic website.",
        category="Healthcare",
        genre="Clinic",
        plan=plan,
    )
    assert spec.architecture_type == ArchitectureType.FULLSTACK
    assert spec.stack_key == "react-fastapi-postgresql"
    assert spec.backend_required is True
    assert spec.database_type == "postgresql"


def test_post_plan_chooses_static_when_fullstack_not_needed():
    """Post-plan analysis chooses Static (HTML + CSS + JS) when planned pages have no backend/database requirements."""
    plan = {
        "title": "Artisan Bistro",
        "summary": "Showcase restaurant website with menu, chef story, and location details.",
        "pages": [
            {"name": "Home", "filename": "index.html", "purpose": "Hero and highlights", "sections": ["Hero", "Featured Dishes"]},
            {"name": "Menu", "filename": "menu.html", "purpose": "Food and drink menu", "sections": ["Starters", "Mains"]},
            {"name": "Contact", "filename": "contact.html", "purpose": "Hours and contact form", "sections": ["Contact Form", "Map"]},
        ],
    }
    spec = requirement_analyzer.analyze_post_plan(
        prompt="Create a website for Artisan Bistro with menu and contact form.",
        category="Restaurant & Food",
        genre="Restaurant",
        plan=plan,
    )
    assert spec.architecture_type == ArchitectureType.STATIC
    assert spec.stack_key == "html-css-js"
    assert spec.backend_required is False
    assert spec.database_required is False


@pytest.mark.asyncio
async def test_studio_service_plan_selects_stack_after_planning(monkeypatch):
    """studio_service.plan() runs planning first, then attaches post-plan framework_recommendation."""
    import json
    from app.services.studio_service import studio_service
    from app.services.ai_service import ai_service

    async def fake_generate(prompt_arg, **kwargs):
        if kwargs.get("feature_name") == "planning_agent":
            return json.dumps({
                "title": "TeamFlow CRM",
                "summary": "CRM workspace with customer database and login.",
                "architecture_type": "multi_page",
                "needs_fullstack": True,
                "recommended_stack": "react-fastapi-postgresql",
                "framework_reasoning": "Requires PostgreSQL persistence and authenticated CRM dashboard.",
                "design_direction": "Clean modern SaaS",
                "preview": {"headline": "TeamFlow", "subheadline": "CRM", "primary_action": "Get started"},
                "pages": [
                    {"name": "Dashboard", "filename": "index.html", "purpose": "Overview", "required": True, "sections": ["KPIs", "Pipeline"]},
                    {"name": "Contacts", "filename": "manage.html", "purpose": "Customer CRUD", "required": False, "sections": ["Contacts Table"]},
                ],
                "questions": [],
                "image_uploads": [],
                "image_searches": [],
                "facts_to_confirm": [],
            })
        return json.dumps({"aesthetic_direction": "clean_saas", "primary": "#2563EB", "accent": "#4F46E5", "background": "#FFFFFF", "surface": "#F8FAFC", "text": "#0F172A", "text_muted": "#475569"})

    monkeypatch.setattr(ai_service, "_generate_content", fake_generate)

    result = await studio_service.plan(
        prompt="Build a CRM platform to manage leads and customer pipelines.",
        category="Business",
        genre="CRM",
        page_structure="multi_page",
        stack="auto",
    )
    assert result["stack"] == "react-fastapi-postgresql"
    assert result["architecture_tier"] == "fullstack"
    assert result["framework_recommendation"]["needs_fullstack"] is True
    assert result["framework_recommendation"]["stack"] == "react-fastapi-postgresql"
