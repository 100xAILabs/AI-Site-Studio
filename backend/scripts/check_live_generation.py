"""Opt-in real-AI tea and React SaaS generation checks, with isolated storage."""
import os
os.environ["STORAGE_BACKEND"] = "postgres"
os.environ["STUDIO_NPM_CACHE_VOLUME"] = "studio-live-test-npm-cache"

import asyncio
import io
import json
import re
import uuid
import zipfile
from urllib.parse import urlsplit
import posixpath

import check_live_editor_ai as live
from app.services.studio_service import studio_service
from app.services.package_integrity import package_reference_issues, ProjectZipFile
from app.services.python_runtime_check import verify_python_health


SCENARIOS = [
    {
        "name": "tea-site", "stack": "html-css-js", "genre": "tea cafe",
        "prompt": "Build a complete static multi-page tea cafe website for Willow Tea in Bengaluru. Pages: Home, About, Menu, Gallery, Contact. Menu: Assam tea INR 80, Darjeeling tea INR 100, Masala chai INR 70. Slogan: A quiet cup, a brighter day. Hours: daily 9am to 8pm. Email hello@willowtea.example and phone +91 9876543210. Use a warm cream and forest-green palette, accessible responsive navigation, subtle reduced-motion-friendly animation, and original CSS illustrations instead of external images. No forms, ordering, accounts, payments, database, invented reviews or awards. Contact uses only mailto and tel links. Every page and navigation link must work.",
        "pages": ["index.html", "about.html", "menu.html", "gallery.html", "contact.html"],
    },
    {
        "name": "saas-react", "stack": "react-fastapi-postgresql", "genre": "task management SaaS",
        "prompt": "Build a complete React and FastAPI SaaS application for ClearTask. Pages: Home, Features, Pricing, Dashboard, Login, Contact. Include email/password registration and login, protected task dashboard with persistent task creation, listing and deletion, and a working contact form. Use PostgreSQL in deployment with SQLite support for local tests. Pricing is informational: Starter free, Team USD 12 per month; no payment provider or checkout. Home must be a marketing homepage. Use a blue and white responsive design and CSS illustrations instead of external images. Never invent testimonials, customer logos or usage metrics. Email hello@cleartask.example. All navigation, forms, API errors, loading states and empty states must work.",
        "pages": ["index.html", "features.html", "pricing.html", "dashboard.html", "login.html", "contact.html"],
    },
]


def inspect_static(files, expected):
    checks = {"all_pages_present": all(p in files for p in expected)}
    details = {}
    for page in expected:
        if page not in files:
            continue
        soup = live.BeautifulSoup(files[page], "html.parser")
        broken = []
        for anchor in soup.find_all("a", href=True):
            url = urlsplit(anchor["href"])
            if url.scheme or url.netloc or not url.path:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(page), url.path))
            if target not in files:
                broken.append(anchor["href"])
        details[page] = {"title": bool(soup.title and soup.title.get_text(strip=True)), "main_content": bool(soup.find("main") and len(soup.find("main").get_text(strip=True)) > 80), "navigation": bool(soup.find("nav")), "broken_links": broken}
    checks["all_pages_have_content"] = len(details) == len(expected) and all(p["title"] and p["main_content"] and p["navigation"] for p in details.values())
    checks["internal_links_resolve"] = not any(p["broken_links"] for p in details.values())
    return checks, details


async def run_case(db, owner, category, scenario):
    record = {"name": scenario["name"], "checks": {}, "events": []}
    live.REPORT["cases"].append(record)
    live.save_report()
    plan = await studio_service.plan(scenario["prompt"], "Business", scenario["genre"], "multi_page", stack=scenario["stack"])
    record["plan"] = plan
    record["checks"]["exact_planned_pages"] = [p["filename"] for p in plan["pages"]] == scenario["pages"]
    live.save_report()
    build_prompt = await studio_service.create_build_prompt(prompt=scenario["prompt"], category="Business", genre=scenario["genre"], page_structure="multi_page", plan=plan, answers={}, image_urls=[], image_assets=[], stack=scenario["stack"])
    record["build_prompt"] = build_prompt
    result = None
    async for event in studio_service.generate(db=db, user=owner, prompt=scenario["prompt"], category_id=category.id, category_name="Business", genre=scenario["genre"], plan=plan, answers={}, image_urls=[], image_assets=[], build_prompt=build_prompt, stack=scenario["stack"]):
        record["events"].append(event)
        if event.get("type") == "complete":
            result = event
        live.save_report()
        print(f"GENERATION {scenario['name']} {event.get('agent', event.get('type'))}: {event.get('status', '')} {event.get('detail', '')[:180]}", flush=True)
    record["checks"]["generation_completed"] = bool(result)
    if not result:
        return
    project = await db.get(live.Template, uuid.UUID(result["project"]["id"]))
    package = await live._load_template_zip_bytes(db, project)
    case_dir = live.RUN / scenario["name"]
    case_dir.mkdir(exist_ok=True)
    (case_dir / "generated.zip").write_bytes(package)
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        files = {n: archive.read(n).decode("utf-8", errors="replace") for n in archive.namelist() if not n.endswith("/")}
    record["file_list"] = sorted(files)
    record["release_status"] = result.get("release_status")
    record["checks"]["release_verified"] = result.get("release_status") == "verified"
    record["test_audit"] = result.get("test_audit")
    with ProjectZipFile(io.BytesIO(package)) as archive:
        record["reference_issues"] = package_reference_issues(archive)
    record["checks"]["package_references_resolve"] = not record["reference_issues"]
    record["checks"]["no_unrequested_stock_credits"] = not plan.get("stock_image_credits")
    remote_images = []
    for path, source in files.items():
        if path.endswith((".html", ".jsx", ".tsx", ".css")):
            remote_images.extend((path, match) for match in re.findall(
                r'''(?:<img[^>]+src\s*=\s*["']|url\(\s*["']?)(https?://[^"'\s)>]+)''', source,
                re.IGNORECASE,
            ))
    record["remote_images"] = remote_images
    record["checks"]["no_unrequested_remote_images"] = not remote_images
    if scenario["stack"] == "html-css-js":
        checks, details = inspect_static(files, scenario["pages"])
        record["checks"].update(checks)
        record["page_details"] = details
        record["checks"]["menu_items_preserved"] = all(item.lower() in files.get("menu.html", "").lower() for item in ("Assam", "Darjeeling", "Masala", "80", "100", "70"))
    else:
        backend = {n: c for n, c in files.items() if n.startswith("backend/")}
        record["checks"]["backend_delivered"] = bool(backend)
        record["checks"]["react_sources_delivered"] = any(n.endswith((".jsx", ".tsx")) for n in files)
        passed, log = await asyncio.to_thread(verify_python_health, backend)
        record["checks"]["backend_starts_and_health_works"] = passed
        record["backend_probe_log"] = log
    live.save_report()


async def main():
    async with live.engine.begin() as conn:
        await conn.run_sync(live.Base.metadata.create_all)
    async with live.AsyncSessionLocal() as db:
        owner = live.User(email="generation-check@example.com", username="generation-check", role="seller", subscription_tier="extreme", ai_credits=100, is_active=True, is_email_verified=True)
        category = live.Category(name="Business", slug="live-business", is_active=True)
        db.add_all([owner, category])
        await db.commit()
        for scenario in SCENARIOS:
            if os.getenv("STUDIO_LIVE_SCENARIO") and scenario["name"] != os.environ["STUDIO_LIVE_SCENARIO"]:
                continue
            try:
                await asyncio.wait_for(run_case(db, owner, category, scenario), 1800)
            except Exception as exc:
                live.REPORT["cases"][-1]["error"] = str(exc)
                live.REPORT["cases"][-1]["error_type"] = type(exc).__name__
                live.save_report()
                print(f"GENERATION {scenario['name']} ERROR {type(exc).__name__}", flush=True)
                await db.rollback()
    await live.engine.dispose()
    live.REPORT["passed"] = all(
        c.get("checks") and all(c["checks"].values()) and not c.get("error_type")
        for c in live.REPORT["cases"]
    )
    live.save_report()
    print(f"GENERATION REPORT {live.RUN / 'report.json'}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
