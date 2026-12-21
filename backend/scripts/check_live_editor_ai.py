"""Opt-in, real-provider smoke test; uses disposable data and never mocks AI.

Run from backend with: python scripts/check_live_editor_ai.py
Configured providers may charge for the requests. Results go under .cache/live-editor-ai/.
"""

import asyncio
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / ".cache" / "live-editor-ai" / time.strftime("%Y%m%d-%H%M%S")
RUN.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))
# Keep credentials/provider routing from .env, but isolate all application state.
os.environ.update({
    "ENVIRONMENT": "test", "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
    "COMMERCE_DATABASE_URL": "", "REDIS_URL": "",
    "GENERATED_PROJECTS_DIR": str(RUN / "projects"),
    "APP_LOG_DIR": str(RUN / "logs"),
})
(RUN / "tmp").mkdir()
tempfile.tempdir = str(RUN / "tmp")

from httpx import ASGITransport, AsyncClient
from bs4 import BeautifulSoup
from app.core.config import settings
from app.core.database import Base, engine, AsyncSessionLocal, get_db
from app.core.security import create_access_token
from app.main import app
from app.models.user import User
from app.models.category import Category
from app.models.template import Template, TemplateStatus, TemplateFramework
from app.models.stored_file import StoredFile
from app.services.ai_service import AIService
from app.services.agent_memory import agent_memory
from app.api.v1.routes.preview import _load_template_zip_bytes

agent_memory.memory_file = RUN / "agent-memory.json"
REPORT = {"transport": "authenticated application HTTP routes via ASGI", "real_ai": True, "calls": [], "cases": []}
original_generate = AIService._generate_content


def redact(value):
    text = json.dumps(value, ensure_ascii=False, default=str)
    for key, secret in settings.model_dump().items():
        if any(word in key for word in ("KEY", "SECRET", "PASSWORD", "TOKEN")) and isinstance(secret, str) and len(secret) > 6:
            text = text.replace(secret, "[REDACTED]")
    return text


def save_report():
    (RUN / "report.json").write_text(redact(REPORT), encoding="utf-8")


async def observe_generate(self, prompt, **kwargs):
    call = {"feature": kwargs.get("feature_name"), "started": time.monotonic()}
    REPORT["calls"].append(call)
    previous_callback = kwargs.get("on_provider_success")

    def selected(provider, model):
        call.update(provider=provider, model=model)
        if previous_callback:
            previous_callback(provider, model)

    kwargs["on_provider_success"] = selected
    try:
        # Delegate unchanged to the real provider implementation.
        response = await original_generate(self, prompt, **kwargs)
        call["response"] = response
        return response
    except BaseException as exc:
        call["error_type"] = type(exc).__name__
        raise
    finally:
        call["seconds"] = round(time.monotonic() - call.pop("started"), 2)
        save_report()


AIService._generate_content = observe_generate


def archive(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as output:
        for name, source in files.items():
            output.writestr(name, source)
    return buffer.getvalue()


def static_files():
    files = {"assets/site.css": "body{margin:0;font:16px Arial;color:#172b4d;background:#f8fafc}header,footer{padding:24px;background:#172b4d;color:white}nav{display:flex;gap:24px}nav a,footer a{color:white}main{max-width:1000px;margin:auto;padding:64px 24px}.button{display:inline-flex;align-items:center;min-height:44px;padding:0 20px;background:#2763d7;color:white;border-radius:8px}.footer-grid{display:grid;grid-template-columns:1fr 1fr;gap:24px}@media(max-width:680px){nav{flex-wrap:wrap}.footer-grid{grid-template-columns:1fr}}@media(prefers-reduced-motion:reduce){*{animation:none!important}}"}
    for filename, title in [("index.html", "Home"), ("careers.html", "Careers"), ("contact.html", "Contact")]:
        files[filename] = f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} | OldHarbor</title><link rel="stylesheet" href="assets/site.css"></head><body><header><nav aria-label="Main"><a class="brand" href="index.html">OldHarbor</a><a href="careers.html">Careers</a><a href="contact.html">Contact</a></nav></header><main><h1>{title} at OldHarbor</h1><p>We build useful software with care.</p><a class="button" href="index.html">Apply now</a><p id="keep-copy">Keep this paragraph exactly as written.</p></main><footer><div class="footer-grid"><span>OldHarbor</span><a href="contact.html">Contact our team</a></div></footer></body></html>'''
    return files


async def add_project(db, owner, category, name, files):
    data = archive(files)
    blob = StoredFile(storage_key=f"live-ai/{uuid.uuid4().hex}.zip", original_filename=f"{name}.zip", data=data, size=len(data), content_type="application/zip")
    db.add(blob)
    await db.flush()
    project = Template(title=name, slug=f"live-ai-{uuid.uuid4().hex[:8]}", short_description="Disposable real-AI test", description="Disposable real-AI test", price=0, category_id=category.id, seller_id=owner.id, framework=TemplateFramework.HTML, thumbnail_url="https://example.com/test.png", status=TemplateStatus.DRAFT, template_origin="custom_draft", is_marketplace=False, download_assets={"zip": f"/api/v1/files/{blob.id}"})
    db.add(project)
    await db.commit()
    return project


async def preview_case(client, db, owner, category, name, files, prompt, scope, active_page, validate):
    case = {"name": name, "prompt": prompt, "checks": {}}
    REPORT["cases"].append(case)
    project = await add_project(db, owner, category, name, files)
    case_dir = RUN / name
    case_dir.mkdir()
    (case_dir / "before.zip").write_bytes(archive(files))
    credits = owner.ai_credits
    start_calls = len(REPORT["calls"])
    payload = {"prompt": prompt, "scope": scope, "active_page": active_page}
    response = await asyncio.wait_for(client.post(f"/api/v1/preview/live/{project.id}/plan-ai", json=payload), 100)
    case["plan_status"] = response.status_code
    case["plan_response"] = response.json()
    case["checks"]["real_planning_response"] = any(c.get("provider") for c in REPORT["calls"][start_calls:])
    await db.refresh(owner)
    case["checks"]["planning_free"] = owner.ai_credits == credits
    if response.status_code != 200:
        save_report()
        return
    plan = response.json()["plan"]
    case["checks"]["nonempty_plan"] = bool(plan["steps"])
    if name == "single-page":
        case["checks"]["correct_plan_scope"] = plan["scope"] == "current_page" and {s["file"] for s in plan["steps"]} == {"careers.html"}
    if name == "react-component":
        case["checks"]["plans_component_edit"] = any(s["file"] == "src/App.jsx" for s in plan["steps"])
    before_edit_calls = len(REPORT["calls"])
    edited = await asyncio.wait_for(client.post(f"/api/v1/preview/live/{project.id}/edit-ai", json={**payload, "plan": plan}), 240)
    case["edit_status"] = edited.status_code
    case["edit_response"] = edited.json()
    case["checks"]["real_edit_response"] = any(c.get("provider") for c in REPORT["calls"][before_edit_calls:])
    case["checks"]["edit_success"] = edited.status_code == 200 and edited.json().get("status") == "success"
    await db.refresh(project)
    updated_zip = await _load_template_zip_bytes(db, project)
    (case_dir / "after.zip").write_bytes(updated_zip)
    with zipfile.ZipFile(io.BytesIO(updated_zip)) as data:
        after = {n: data.read(n).decode("utf-8") for n in data.namelist() if not n.endswith("/")}
    case["checks"].update(validate(files, after))
    case["checks"]["no_original_files_lost"] = set(files).issubset(after)
    await db.refresh(owner)
    case["credits_used"] = credits - owner.ai_credits
    save_report()
    print(f"LIVE CASE {name}: {case['checks']}", flush=True)


def validate_single(before, after):
    soup = BeautifulSoup(after["careers.html"], "html.parser")
    apply = soup.find("a", string="Apply now")
    return {"requested_heading": soup.h1.get_text() == "Build Tomorrow at NovaWorks", "working_apply_link": apply is not None and apply.get("href") == "contact.html", "siblings_unchanged": all(after[n] == before[n] for n in ("index.html", "contact.html", "assets/site.css")), "unrelated_copy_preserved": soup.find(id="keep-copy").get_text() == "Keep this paragraph exactly as written."}


def validate_global(before, after):
    pages = [n for n in before if n.endswith(".html")]
    return {"all_pages_renamed": all("OldHarbor" not in after[n] and "NovaWorks" in after[n] for n in pages), "stylesheet_unchanged": after["assets/site.css"] == before["assets/site.css"], "copy_preserved": all("Keep this paragraph exactly as written." in after[n] for n in pages)}


async def main():
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as db:
        async def session_override():
            yield db
        app.dependency_overrides[get_db] = session_override
        owner = User(email="live-check@example.com", username="live-check", role="seller", subscription_tier="extreme", ai_credits=100, is_active=True, is_email_verified=True)
        category = Category(name="Live check", slug="live-check")
        db.add_all([owner, category])
        await db.commit()
        headers = {"Authorization": f"Bearer {create_access_token(subject=str(owner.id))}"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers=headers, timeout=240) as client:
            prompt = "Build a static software consulting company website for CedarWorks in Sacramento CA with Home, About, Services, Projects, and Contact pages only. Use the supplied email hello@cedarworks.example. Contact is email and telephone links only; no forms, accounts, payments or database. Do not invent clients, awards, prices or testimonials."
            studio = {"name": "studio-new-site", "prompt": prompt, "checks": {}}
            REPORT["cases"].append(studio)
            start_calls = len(REPORT["calls"])
            try:
                response = await asyncio.wait_for(client.post("/api/v1/studio/plan", json={"prompt": prompt, "category": "Business", "genre": "consulting", "page_structure": "multi_page", "stack": "auto"}), 180)
                studio["status"] = response.status_code
                studio["response"] = response.json()
                plan = response.json().get("plan", {})
                studio["checks"] = {"http_success": response.status_code == 200, "real_planning_response": any(c.get("provider") and c["feature"] == "planning_agent" for c in REPORT["calls"][start_calls:]), "exact_pages": [p["filename"] for p in plan.get("pages", [])] == ["index.html", "about.html", "services.html", "projects.html", "contact.html"], "cta_labels_are_strings": all(isinstance(p.get("primary_action"), str) for p in plan.get("pages", [])), "name_correct": plan.get("extracted_facts", {}).get("name") == "CedarWorks", "location_correct": plan.get("extracted_facts", {}).get("address") == "Sacramento CA", "static_scope": not plan.get("needs_fullstack", True)}
            except Exception as exc:
                studio["error_type"] = type(exc).__name__
            save_report()
            print(f"LIVE CASE studio-new-site: {studio['checks']}", flush=True)
            react = {"index.html": '<!DOCTYPE html><html><head><title>Demo</title></head><body><div id="root"></div><script type="module" src="/src/main.jsx"></script></body></html>', "src/main.jsx": "import React from 'react'; import {createRoot} from 'react-dom/client'; import App from './App'; createRoot(document.getElementById('root')).render(<App/>);", "src/App.jsx": 'export default function App(){return <main><h1 className="hero-title">Original headline</h1><p>Keep this description unchanged.</p></main>}', "package.json": json.dumps({"name": "live-test", "type": "module", "dependencies": {"react": "^18.3.1", "react-dom": "^18.3.1"}})}
            cases = [
                ("single-page", static_files(), "On careers.html only, change the h1 to Build Tomorrow at NovaWorks and make the Apply now link point to contact.html. Keep all other pages, shared CSS, and unrelated text unchanged.", "current_page", "careers.html", validate_single),
                ("site-wide", static_files(), "Rename OldHarbor to NovaWorks everywhere on all pages, including page titles, navigation, headings and footers. Change no other wording, styles, files or layout.", "all_pages", "index.html", validate_global),
                ("react-component", react, "Change only the main heading in the existing React App component from Original headline to Build Better Together. Keep the paragraph, imports, dependencies, and HTML mount document unchanged.", "current_page", "index.html", lambda before, after: {"requested_heading": "Build Better Together" in after["src/App.jsx"] and "Original headline" not in after["src/App.jsx"], "paragraph_preserved": "Keep this description unchanged." in after["src/App.jsx"], "other_files_unchanged": all(after[n] == before[n] for n in before if n != "src/App.jsx")}),
            ]
            for case in cases:
                try:
                    await preview_case(client, db, owner, category, *case)
                except Exception as exc:
                    REPORT["cases"][-1]["error_type"] = type(exc).__name__
                    save_report()
                    print(f"LIVE CASE {case[0]} ERROR: {type(exc).__name__}", flush=True)
    app.dependency_overrides.clear()
    await engine.dispose()
    REPORT["passed"] = all(c.get("checks") and all(c["checks"].values()) and not c.get("error_type") for c in REPORT["cases"])
    save_report()
    print(f"LIVE REPORT {RUN / 'report.json'} passed={REPORT['passed']}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
