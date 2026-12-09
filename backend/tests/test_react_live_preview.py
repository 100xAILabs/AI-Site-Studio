"""Regression test for React live preview runner & JSX/TSX normalization."""

import io
import uuid
import zipfile
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.category import Category
from app.models.stored_file import StoredFile
from app.models.template import Template, TemplateFramework, TemplateStatus
from app.models.user import User, UserRole


@pytest.mark.asyncio
async def test_react_live_preview_strips_ts_exports_and_uses_explicit_boot(
    client: AsyncClient, db: AsyncSession
):
    seller = User(
        id=uuid.uuid4(),
        email=f"react-prev-{uuid.uuid4().hex[:8]}@example.com",
        hashed_password="hashed",
        full_name="React Seller",
        role=UserRole.USER,
        subscription_tier="extreme",
    )
    cat = Category(
        id=uuid.uuid4(),
        name=f"ReactCat-{uuid.uuid4().hex[:6]}",
        slug=f"reactcat-{uuid.uuid4().hex[:6]}",
    )
    db.add_all([seller, cat])
    await db.flush()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "package.json",
            '{"name":"demo-react","dependencies":{"react":"^18.0.0","react-dom":"^18.0.0"}}',
        )
        zf.writestr(
            "public/images/hero.png",
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde",
        )
        zf.writestr(
            "src/components/Hero.tsx",
            (
                "import React from 'react';\n"
                "export interface HeroProps { title: string; }\n"
                "export default function Hero({ title }: HeroProps) {\n"
                "  return <section><h1>{title}</h1><img src=\"/images/hero.png\" alt=\"Hero\" /><img src=\"https://images.unsplash.com/photo-123\" alt=\"Ext\" /></section>;\n"
                "}\n"
            ),
        )
        zf.writestr(
            "src/api/client.ts",
            (
                "export const MOCK_MENU = [\n"
                "  { id: 'm1', name: 'Silver Needle Tea', price: 340 },\n"
                "];\n"
            ),
        )
        zf.writestr(
            "src/App.tsx",
            (
                "import React from 'react';\n"
                "import { Sparkles, X } from 'lucide-react';\n"
                "import Hero from './components/Hero';\n"
                "export type ThemeMode = 'dark' | 'light';\n"
                "const API_URL = import.meta.env.VITE_API_URL || '';\n"
                "export default function App() {\n"
                "  return <main data-api={API_URL}><Sparkles /><X /><Hero title=\"Hello React\" /></main>;\n"
                "}\n"
            ),
        )

    file_id = uuid.uuid4()
    stored = StoredFile(
        id=file_id,
        storage_key=f"test/{file_id}.zip",
        original_filename="react-demo.zip",
        content_type="application/zip",
        size=len(buf.getvalue()),
        data=buf.getvalue(),
    )
    db.add(stored)
    await db.flush()

    tpl = Template(
        id=uuid.uuid4(),
        seller_id=seller.id,
        category_id=cat.id,
        title="React Preview Test Kit",
        slug=f"react-preview-test-{uuid.uuid4().hex[:8]}",
        short_description="React TSX test template",
        description="React TSX test template description",
        price=Decimal("29.00"),
        thumbnail_url="https://example.com/thumb.png",
        framework=TemplateFramework.REACT,
        status=TemplateStatus.PUBLISHED,
        is_marketplace=True,
        is_deleted=False,
        download_assets={"zip": f"/api/v1/files/{file_id}"},
    )
    db.add(tpl)
    await db.commit()

    res = await client.get(f"/api/v1/preview/live/{tpl.id}/")
    assert res.status_code == 200, res.text
    html = res.text
    assert "bootReactPreview" in html
    assert "window.__studioRenderError" in html
    assert 'id="root" data-loading="1"' in html
    # TS export keywords and ESM imports must be stripped so Babel doesn't throw SyntaxError
    assert "export interface HeroProps" not in html
    assert "export type ThemeMode" not in html
    assert "export default function App" not in html
    assert "import { Sparkles } from 'lucide-react'" not in html
    assert "import.meta" not in html
    assert "window.__STUDIO_IMPORT_META__.env.VITE_API_URL" in html
    assert "STUDIO_PREVIEW_RUNTIME_ERROR" in html
    assert "STUDIO_PREVIEW_REQUEST_AI_FIX" in html
    assert "_createAxiosInstance" in html
    assert "inst.create" in html
    assert "window.__studioNavigate" in html
    assert "_createFallbackComponent('X')" in html
    assert "_resolvePreviewAssetSrc" in html
    assert "_resolveBackendApiUrl" in html

    # Verify live Backend API Bridge works for both Demo & Preview Editor
    be_health = await client.get(f"/api/v1/preview/live/{tpl.id}/backend-api/api/health")
    assert be_health.status_code == 200
    assert be_health.json()["status"] == "ok"

    be_menu = await client.get(f"/api/v1/preview/live/{tpl.id}/backend-api/api/menu")
    assert be_menu.status_code == 200
    assert any(item["name"] == "Silver Needle Tea" for item in be_menu.json())

    be_res_post = await client.post(
        f"/api/v1/preview/live/{tpl.id}/backend-api/api/reservations",
        json={"name": "Navin", "guests": 2},
    )
    assert be_res_post.status_code == 200
    be_res_get = await client.get(f"/api/v1/preview/live/{tpl.id}/backend-api/api/reservations")
    assert be_res_get.status_code == 200
    assert any(r["name"] == "Navin" for r in be_res_get.json())

    # Verify asset file in public/images/hero.png is served directly (not gray placeholder SVG)
    img_res = await client.get(f"/api/v1/preview/live/{tpl.id}/images/hero.png")
    assert img_res.status_code == 200
    assert img_res.content.startswith(b"\x89PNG")

    # Verify /assets scans code references (both local path and external URL)
    assets_res = await client.get(f"/api/v1/preview/live/{tpl.id}/assets")
    assert assets_res.status_code == 200, assets_res.text
    asset_list = assets_res.json()["assets"]
    assert any(a.get("rel_path", "").endswith("images/hero.png") for a in asset_list)
    assert any(a.get("code_ref") == "https://images.unsplash.com/photo-123" for a in asset_list)


@pytest.mark.asyncio
async def test_framework_auditor_verifies_backend_and_heals_frontend():
    from app.services.framework_auditor import framework_auditor

    be_ok, be_log, _ = await framework_auditor.verify_backend_build(
        {
            "backend/app/main.py": (
                "from fastapi import FastAPI\n"
                "app = FastAPI()\n"
                "@app.get('/api/health')\n"
                "async def health_check():\n"
                "    return {'ok': True}\n"
            )
        },
        stack_key="react-fastapi",
        max_attempts=1,
    )
    assert be_ok is True, be_log

    healed_fe, fixes = framework_auditor.heal_react_frontend(
        {
            "frontend/src/components/Card.tsx": "export function Card() { return <div>Hi</div>; }\nexport default App;\n",
            "frontend/src/main.tsx": "import App from './App';\n",
            "frontend/src/index.css": "body { margin: 0; }\n",
        }
    )
    assert "export default App;" not in healed_fe["frontend/src/components/Card.tsx"]
    assert "import './index.css';" in healed_fe["frontend/src/main.tsx"]
    assert "@tailwind base;" in healed_fe["frontend/src/index.css"]
    assert "@keyframes studioFadeUp" in healed_fe["frontend/src/index.css"]
    assert len(fixes) >= 4

    findings = framework_auditor.audit_fullstack_runtime_and_assets(
        backend_files={"backend/app/main.py": "@app.get('/api/health')\nasync def health(): return {'ok': True}\n"},
        react_files={
            "frontend/src/App.tsx": (
                "import { BrowserRouter, Routes, Route, Link } from 'react-router-dom';\n"
                "function App() {\n"
                "  fetch('/api/missing-endpoint');\n"
                "  return <BrowserRouter><Link to='/missing-page'>Go</Link><img src='/images/missing.png' /><Routes><Route path='/' element={<div/>} /><Route path='/about' element={<div/>} /></Routes></BrowserRouter>;\n"
                "}\n"
            )
        },
        stack_key="react-fastapi",
    )
    cats = {f["category"] for f in findings}
    assert {"missing_asset", "dead_route", "api_mismatch", "jsx_syntax", "missing_animations"}.issubset(cats)
