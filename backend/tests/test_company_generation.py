import ast
import io
import json
import pytest

from app.services.release_audit_agent import ReleaseAuditAgent
from app.services.package_integrity import ProjectZipFile, package_reference_issues, rebase_css
from app.services.studio_service import _split_inline_assets, _ensure_styles, _contrast_text_for_bg, _hex_luminance
from app.services.fullstack_scaffold import fullstack_scaffold_generator
from app.services.requirement_analyzer import requirement_analyzer


def test_release_helpers_repair_real_inputs():
    agent = ReleaseAuditAgent()
    files = {"frontend/package.json": '{"scripts":{"build":"vite build"}}',
             "frontend/src/main.jsx": "import React from 'react';"}
    assert agent._audit_and_fix_package_json(files)
    assert "react" in json.loads(files["frontend/package.json"])["dependencies"]
    backend = {"backend/main.py": "import os\nname = os.getenv('APP_NAME')"}
    assert agent._audit_and_fix_env_example(backend, {})
    assert "APP_NAME=" in backend["backend/.env.example"]


@pytest.mark.asyncio
async def test_dockerfile_alone_is_not_a_website():
    *_, report = await ReleaseAuditAgent().audit_and_fix_before_packaging(
        is_framework=True, pages={}, backend_files={}, react_files={"frontend/Dockerfile": "FROM nginx"})
    assert report["passed"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("framework", ["vue", "angular"])
async def test_framework_provider_failure_stops_generation(framework, monkeypatch):
    from app.services.backend_generator import backend_generator
    from app.services.ai_service import ai_service

    async def unavailable(*args, **kwargs):
        raise RuntimeError("Provider unavailable")

    monkeypatch.setattr(ai_service, "_generate_content", unavailable)
    with pytest.raises(RuntimeError, match="complete application"):
        await backend_generator.generate_react_frontend(
            architecture={}, stack_key=f"{framework}-fastapi-postgresql",
            prompt="Company site", plan={"pages": [{"name": "Home", "filename": "index.html"}]},
            design="Blue", answers={}, image_context="")


@pytest.mark.asyncio
async def test_hybrid_does_not_require_framework_frontend():
    *_, report = await ReleaseAuditAgent().audit_and_fix_before_packaging(
        is_framework=True, pages={"index.html": "<html><head><title>Company</title></head><body><main>Company</main></body></html>"},
        backend_files={"backend/main.py": "x = 1"}, react_files={})
    assert not any("Frontend application" in finding["message"] for finding in report["findings"])


def test_package_rejects_collisions_and_unsafe_paths():
    with ProjectZipFile(io.BytesIO(), "w") as bundle:
        bundle.writestr("index.html", "home")
        bundle.writestr("index.html", "home")
        assert len(bundle.namelist()) == 1
        with pytest.raises(ValueError):
            bundle.writestr("index.html", "different")
        with pytest.raises(ValueError):
            bundle.writestr("../secret", "bad")


def test_css_references_resolve_in_exported_package():
    css = rebase_css("a{background:url('assets/photo.png')}", "index.html", "assets/css/index.css")
    assert "../photo.png" in css
    with ProjectZipFile(io.BytesIO(), "w") as bundle:
        bundle.writestr("index.html", '<link href="assets/css/index.css">')
        bundle.writestr("assets/css/index.css", css)
        assert package_reference_issues(bundle)
        bundle.writestr("assets/photo.png", b"image")
        assert package_reference_issues(bundle) == []


def test_styles_keep_media_and_cascade_order():
    pages, assets = _split_inline_assets({"index.html": '<style media="print">a{color:red}</style><link href="other.css"><style>a{color:blue}</style>'})
    html = pages["index.html"]
    assert 'media="print"' in html
    assert html.index("index.css") < html.index("other.css") < html.index("index-2.css")
    assert len(assets) == 2


def test_environment_examples_keep_service_variables_separate():
    backend = {"backend/main.py": "import os\nsecret=os.getenv('SECRET_KEY')", "backend/.env.example": "KEEP_ME=yes\n"}
    frontend = {"frontend/main.js": "const url = import.meta.env.VITE_API_URL;"}
    ReleaseAuditAgent()._audit_and_fix_env_example(backend, frontend)
    assert "SECRET_KEY=" in backend["backend/.env.example"]
    assert "KEEP_ME=yes" in backend["backend/.env.example"]
    assert "VITE_API_URL=" in frontend["frontend/.env.example"]
    assert "SECRET_KEY" not in frontend["frontend/.env.example"]


def test_sitemap_does_not_invent_a_company_domain():
    from app.services.site_compiler import generate_sitemap_xml, generate_robots_txt
    assert generate_sitemap_xml(["index.html"]) == ""
    assert "example.com" not in generate_robots_txt()


@pytest.mark.asyncio
async def test_failed_build_credit_refund_is_idempotent(db):
    import uuid
    from app.models.user import User
    from app.services.entitlement_service import EntitlementService
    user = User(email=f"company-{uuid.uuid4().hex}@example.org", username=f"company-{uuid.uuid4().hex[:8]}",
                hashed_password="test-only", ai_credits=10, purchased_ai_credits=0)
    db.add(user)
    await db.commit()
    service = EntitlementService(db)
    build_id = str(uuid.uuid4())
    for _ in range(2):
        await service.refund_ai_credits(user, "website_generation", 5, allocation={}, metadata={"build_id": build_id})
        await db.commit()
    await db.refresh(user)
    assert user.ai_credits == 15


def test_scripts_do_not_mix_classic_and_module_execution():
    pages, assets = _split_inline_assets({"index.html": '<html><head></head><body><script>window.x=1;</script><script type="module">export const y=2;</script></body></html>'})
    classic = [code for code in assets.values() if "window.x" in code]
    assert len(classic) == 1 and "export const" not in classic[0]
    assert 'type="module"' in pages["index.html"]


def test_unstyled_page_gets_baseline_and_readable_midgray_text():
    assert "font:16px/1.65" in _ensure_styles("<html><head></head><body>Hello</body></html>")
    text, _, _ = _contrast_text_for_bg("#999999")
    a, b = sorted([_hex_luminance(text), _hex_luminance("#999999")])
    assert (b + .05) / (a + .05) >= 4.5


def test_fullstack_selection_keeps_payment_capability():
    spec = requirement_analyzer.analyze_post_plan("Store with Stripe checkout", requested_stack="vue-fastapi-postgresql")
    assert spec.payment_required


def test_post_plan_preserves_company_contact_requirement():
    spec = requirement_analyzer.analyze_post_plan("Company website with an interactive contact form", plan={})
    assert spec.backend_required


def test_api_contract_uses_mounted_prefix_not_route_tail():
    from app.services.generated_api_contract import fastapi_routes
    files = {
        "backend/app/main.py": 'from fastapi import FastAPI\nfrom app.routes.payment import router as payment_router\napp=FastAPI()\napp.include_router(payment_router, prefix="/api")',
        "backend/app/routes/payment.py": 'from fastapi import APIRouter\nrouter=APIRouter(prefix="/payment")\n@router.post("/create-checkout-session")\ndef checkout(): pass',
    }
    routes = fastapi_routes(files)
    assert ("POST", "/api/payment/create-checkout-session") in routes
    assert ("POST", "/api/stripe/create-checkout-session") not in routes


@pytest.mark.asyncio
async def test_frontend_build_stages_uploaded_binary_assets(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    from app.services.framework_auditor import framework_auditor
    from app.services.studio_runtime import studio_runtime
    logo = b"\x89PNG\r\n\x1a\nfixture"

    def check_staged(project_root, **kwargs):
        assert (Path(project_root) / "public/assets/logo.png").read_bytes() == logo
        (Path(project_root) / "dist").mkdir()
        (Path(project_root) / "dist/index.html").write_text("<html></html>")
        return SimpleNamespace(exit_code=0, logs="fixture staging verified")

    monkeypatch.setattr(studio_runtime, "run_project_build_sync", check_staged)
    ok, _, _ = await framework_auditor.verify_frontend_build(
        {"frontend/package.json": '{"scripts":{"build":"vite build"}}'},
        allow_repair=False, asset_files={"frontend/public/assets/logo.png": logo})
    assert ok


@pytest.mark.asyncio
async def test_contact_and_newsletter_survive_email_failure_and_restart(tmp_path, monkeypatch):
    import sys
    import types
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from sqlalchemy.orm import DeclarativeBase
    from sqlalchemy import select, func
    from starlette.requests import Request
    from fastapi import HTTPException

    class Base(DeclarativeBase):
        pass

    database = types.ModuleType("app.database")
    database.Base = Base
    database.get_db = lambda: None
    monkeypatch.setitem(sys.modules, "app.database", database)
    module = types.ModuleType("company_contact_fixture")
    monkeypatch.setitem(sys.modules, module.__name__, module)
    exec(fullstack_scaffold_generator._build_route_contact_py(), module.__dict__)

    async def unavailable(*args):
        raise HTTPException(503, "Mail offline")

    module._dispatch_email = unavailable
    monkeypatch.setenv("NOTIFICATION_EMAIL", "team@example.org")
    url = f"sqlite+aiosqlite:///{tmp_path / 'company.db'}"
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    request = Request({"type": "http", "headers": [], "client": ("127.0.0.1", 1234)})
    async with async_sessionmaker(engine)() as db:
        result = await module.submit_contact(module.ContactPayload(name="Owner", email="owner@example.org", message="Please send an estimate."), request, db)
        assert result["status"] == "success" and result["provider"] == "not_sent"
        for _ in range(2):
            await module.subscribe_newsletter(module.NewsletterPayload(email="owner@example.org"), request, db)
    await engine.dispose()
    reopened = create_async_engine(url)
    async with async_sessionmaker(reopened)() as db:
        assert await db.scalar(select(func.count()).select_from(module.WebsiteInquiry)) == 1
        assert await db.scalar(select(func.count()).select_from(module.WebsiteSubscriber)) == 1
    await reopened.dispose()


def test_generated_contact_module_is_valid_and_persistent():
    code = fullstack_scaffold_generator._build_route_contact_py()
    ast.parse(code)
    assert '@router.post("/leads")' in code
    assert "await db.commit()" in code
    assert "WebsiteInquiry" in code and "WebsiteSubscriber" in code
    assert 'request.headers.get("x-forwarded-for"' not in code


@pytest.mark.asyncio
async def test_frontend_build_validates_build_commands_and_enforces_ts(monkeypatch):
    from types import SimpleNamespace
    from app.services.framework_auditor import framework_auditor
    from app.services.studio_runtime import studio_runtime

    called_pkg = {}

    def fake_build(project_root, **kwargs):
        from pathlib import Path
        called_pkg["text"] = (Path(project_root) / "package.json").read_text(encoding="utf-8")
        (Path(project_root) / "dist").mkdir()
        (Path(project_root) / "dist/index.html").write_text("<html></html>")
        return SimpleNamespace(exit_code=0, logs="dist/index.html built")

    monkeypatch.setattr(studio_runtime, "run_project_build_sync", fake_build)

    # 1. Placeholder build command must fail honestly when allow_repair=False
    ok_fake, msg_fake, _ = await framework_auditor.verify_frontend_build(
        {"frontend/package.json": '{"scripts":{"build":"echo ok"}}'},
        allow_repair=False,
    )
    assert ok_fake is False
    assert "placeholder" in msg_fake.lower()

    # 2. Chained npm run <missing> script must fail honestly
    ok_chain, msg_chain, _ = await framework_auditor.verify_frontend_build(
        {"frontend/package.json": '{"scripts":{"build":"npm run typecheck && vite build"}}'},
        allow_repair=False,
    )
    assert ok_chain is False
    assert "typecheck" in msg_chain

    # 3. TypeScript + Vite project with allow_repair=True upgrades "vite build" -> "tsc --noEmit && vite build"
    ts_files = {
        "frontend/package.json": json.dumps({
            "scripts": {"build": "vite build"},
            "dependencies": {"react": "^18.2.0"},
            "devDependencies": {"vite": "^5.1.0", "typescript": "^5.2.2"},
        }),
        "frontend/tsconfig.json": '{"compilerOptions": {"strict": true}}',
        "frontend/src/App.tsx": "export default function App() { return <div />; }",
    }
    ok_ts, _, updated_ts_files = await framework_auditor.verify_frontend_build(
        ts_files, allow_repair=True
    )
    assert ok_ts is True
    upgraded_build = json.loads(updated_ts_files["frontend/package.json"])["scripts"]["build"]
    assert "tsc --noEmit" in upgraded_build
    assert "tsc --noEmit" in called_pkg["text"]


@pytest.mark.asyncio
async def test_frontend_build_docker_unavailable_uses_real_local_npm_no_fake_pass(monkeypatch):
    import shutil
    import subprocess
    from pathlib import Path
    from types import SimpleNamespace
    from app.core.config import settings
    from app.services.framework_auditor import framework_auditor
    from app.services.studio_runtime import studio_runtime, StudioRuntimeError

    def docker_down(*args, **kwargs):
        raise StudioRuntimeError("Docker daemon offline")

    monkeypatch.setattr(studio_runtime, "run_project_build_sync", docker_down)
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")

    # Case A: Local npm missing -> must fail honestly (no fake pass)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    ok_no_npm, msg_no_npm, _ = await framework_auditor.verify_frontend_build(
        {"frontend/package.json": '{"scripts":{"build":"vite build"}}'},
        allow_repair=False,
    )
    assert ok_no_npm is False
    assert "npm" in msg_no_npm.lower()

    # Case B: Local npm runs and exits 0 WITHOUT dist/index.html for Vite -> must fail honestly
    monkeypatch.setattr(shutil, "which", lambda name: "npm")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="ok", stderr=""),
    )
    ok_no_dist, msg_no_dist, _ = await framework_auditor.verify_frontend_build(
        {"frontend/package.json": '{"scripts":{"build":"vite build"}}'},
        allow_repair=False,
    )
    assert ok_no_dist is False
    assert "dist/index.html" in msg_no_dist

    # Case C: Local npm runs and actually creates dist/index.html -> passes with local runtime label
    def real_like_npm(cmd, **kwargs):
        if len(cmd) >= 3 and cmd[1] == "run" and cmd[2] == "build":
            dist = Path(kwargs["cwd"]) / "dist"
            dist.mkdir(parents=True, exist_ok=True)
            (dist / "index.html").write_text("<html></html>", encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="built 1 module", stderr="")

    monkeypatch.setattr(subprocess, "run", real_like_npm)
    ok_local, msg_local, _ = await framework_auditor.verify_frontend_build(
        {"frontend/package.json": '{"scripts":{"build":"vite build"}}'},
        allow_repair=False,
    )
    assert ok_local is True
    assert "local node runtime" in msg_local.lower()


@pytest.mark.asyncio
async def test_cross_file_ts_error_extraction_and_pre_build_repair(tmp_path):
    from app.services.debugger_service import ai_debugger

    src_pages = tmp_path / "src" / "pages"
    src_api = tmp_path / "src" / "api"
    src_pages.mkdir(parents=True)
    src_api.mkdir(parents=True)
    about_file = src_pages / "AboutUs.tsx"
    client_file = src_api / "client.ts"
    about_file.write_text("import { api } from '../api/client';\n", encoding="utf-8")
    client_file.write_text("export const apiClient = {};\n", encoding="utf-8")

    err_log = "src/pages/AboutUs.tsx(3,10): error TS2305: Module '../api/client' has no exported member 'api'."
    extracted = ai_debugger.extract_failing_files_from_error(str(tmp_path), err_log, framework="react")
    assert str(about_file.resolve()) in extracted
    assert str(client_file.resolve()) in extracted

    # ReleaseAuditAgent pre-build hygiene repairs client.ts export before framework_auditor runs
    backend_f, react_f, pre_fixes = await ReleaseAuditAgent().prepare_before_framework_audit(
        is_framework=True,
        backend_files={},
        react_files={
            "frontend/package.json": '{"scripts":{"build":"tsc && vite build"}}',
            "frontend/tsconfig.json": '{"compilerOptions":{"noUnusedLocals":true}}',
            "frontend/src/api/client.ts": "export const apiClient = {};\n",
            "frontend/src/pages/AboutUs.tsx": "import { api } from '../api/client';\n",
        },
    )
    assert pre_fixes
    assert "export const api = apiClient;" in react_f["frontend/src/api/client.ts"]
    assert json.loads(react_f["frontend/tsconfig.json"])["compilerOptions"]["noUnusedLocals"] is False

