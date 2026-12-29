"""
Framework Auditor & Production Healing Service.

Inspects full-stack project files across backend (FastAPI, Express, Django, NestJS)
and frontend (React, Vite, Next.js). Verifies every file, checks /api/health routes,
runs build verification (npm run build), and autonomously self-heals syntax, imports,
queries, route prefixes, and dependencies.
"""

from __future__ import annotations

import ast
import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.core.config import settings
from app.services.ai_service import ai_service, repair_truncated_jsx
from app.services.debugger_service import ai_debugger
from app.services.agent_memory import agent_memory
from app.services.generation_learning import frontend_regression_findings

logger = logging.getLogger(__name__)


class FrameworkAuditor:
    """
    Automated framework-aware auditor and self-healing engine.
    Ensures that every generated full-stack project runs cleanly with zero manual edits.
    """

    def __init__(self):
        pass

    # -------------------------------------------------------------------------
    # 1. Deterministic Backend Auto-Healers (FastAPI / SQLAlchemy 2.0 / Python)
    # -------------------------------------------------------------------------

    @staticmethod
    def _prepend_python_import(code: str, import_line: str) -> str:
        """Insert an import line safely after any module docstring and `from __future__` imports."""
        if import_line in code:
            return code
        future_matches = list(re.finditer(r"^\s*from\s+__future__\s+import\s+[^\n]+\r?\n?", code, flags=re.MULTILINE))
        if future_matches:
            pos = future_matches[-1].end()
            return code[:pos] + import_line + "\n" + code[pos:]
        return import_line + "\n" + code

    def heal_fastapi_backend(self, backend_files: Dict[str, str]) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
        """
        Detect and heal common LLM syntax, import, and SQLAlchemy 2.0 async defects.
        """
        healed = dict(backend_files)
        findings: List[Dict[str, Any]] = []

        is_sqlite = False
        uses_ujson = False

        # --- A. Heal database.py & Enforce PostgreSQL ---
        for fpath, code in list(healed.items()):
            if fpath.endswith("database.py"):
                orig = code
                # Enforce PostgreSQL instead of SQLite
                if "sqlite" in code.lower() or "aiosqlite" in code.lower():
                    code = re.sub(r'["\']sqlite\+aiosqlite:///[^"\']+["\']', 'os.environ["DATABASE_URL"]', code)
                    code = re.sub(r'["\']sqlite:///[^"\']+["\']', 'os.environ["DATABASE_URL"]', code)
                    if "import os" not in code:
                        code = "import os\n" + code
                    findings.append({"file": fpath, "fix": "Converted SQLite database connection to PostgreSQL (asyncpg)"})

                # Ensure AsyncSessionLocal is properly configured
                if "sessionmaker" in code and "create_async_engine" in code and "class_=AsyncSession" not in code and "async_sessionmaker" not in code:
                    code = code.replace("sessionmaker(engine", "sessionmaker(engine, class_=AsyncSession, expire_on_commit=False")
                    findings.append({"file": fpath, "fix": "Fixed AsyncSession sessionmaker binding"})

                if code != orig:
                    healed[fpath] = code

        # --- B. Heal models.py ---
        for fpath, code in list(healed.items()):
            if fpath.endswith("models.py"):
                if "sqlite" in code.lower() or "aiosqlite" in code.lower():
                    code = re.sub(r'["\']sqlite\+aiosqlite:///[^"\']+["\']', 'os.environ["DATABASE_URL"]', code)
                    code = re.sub(r'["\']sqlite:///[^"\']+["\']', 'os.environ["DATABASE_URL"]', code)
                    if "import os" not in code:
                        code = "import os\n" + code
                    healed[fpath] = code
                    findings.append({"file": fpath, "fix": "Converted SQLite in models.py to PostgreSQL (asyncpg)"})
        for fpath, code in list(healed.items()):
            if fpath.endswith("models.py"):
                orig = code

                # 1. Strip top-level synchronous `Base.metadata.create_all(engine)` on AsyncEngine
                if re.search(r'Base\.metadata\.create_all\s*\(\s*engine\s*\)', code):
                    code = re.sub(r'Base\.metadata\.create_all\s*\(\s*engine\s*\)\s*', '# Tables created asynchronously via app lifespan\n', code)
                    findings.append({"file": fpath, "fix": "Removed unsafe synchronous Base.metadata.create_all(engine) on AsyncEngine"})

                sa_imports = ["Column", "DateTime", "Float", "Integer", "String", "Text", "Boolean", "ForeignKey", "UUID"]
                missing_imports = [imp for imp in sa_imports if re.search(rf'\b{imp}\b', code) and not re.search(rf'\bfrom\s+sqlalchemy(?:\.[a-z_]+)?\s+import\s+[^;\n]*\b{imp}\b', code)]
                if missing_imports:
                    # Find existing from sqlalchemy import ...
                    match = re.search(r'(from\s+sqlalchemy\s+import\s+)([^\n]+)', code)
                    if match:
                        existing = [x.strip() for x in match.group(2).split(",") if x.strip()]
                        combined = sorted(set(existing + missing_imports))
                        code = code[:match.start()] + f"from sqlalchemy import {', '.join(combined)}" + code[match.end():]
                    else:
                        code = f"from sqlalchemy import {', '.join(missing_imports)}\n" + code
                    findings.append({"file": fpath, "fix": f"Added missing SQLAlchemy imports: {', '.join(missing_imports)}"})

                # 3. Ensure declarative Base and Mapped imports
                if "Mapped" in code and "from sqlalchemy.orm import" in code and "Mapped" not in re.search(r'from\s+sqlalchemy\.orm\s+import\s+([^\n]+)', code).group(1):
                    code = re.sub(r'(from\s+sqlalchemy\.orm\s+import\s+)([^\n]+)', r'\1Mapped, mapped_column, \2', code, count=1)
                
                if "declarative_base" in code and "from sqlalchemy.orm import declarative_base" not in code and "from sqlalchemy.ext.declarative import declarative_base" not in code:
                    code = "from sqlalchemy.orm import declarative_base\n" + code

                # 4. Ensure UUID primary key has default=uuid.uuid4
                if re.search(r'mapped_column\s*\(\s*UUID\s*,\s*primary_key=True', code) and "default=uuid.uuid4" not in code:
                    if "import uuid" not in code:
                        code = "import uuid\n" + code
                    code = re.sub(
                        r'(mapped_column\s*\(\s*UUID\s*,\s*primary_key=True)',
                        r'\1, default=uuid.uuid4',
                        code
                    )
                    findings.append({"file": fpath, "fix": "Added default=uuid.uuid4 generator to UUID primary key"})

                # 5. Fix SQLite-incompatible server_default="now()"
                if 'server_default="now()"' in code or "server_default='now()'" in code:
                    if "from datetime import datetime" not in code:
                        code = "from datetime import datetime\n" + code
                    code = re.sub(r"""server_default=["']now\(\)["']""", "default=datetime.utcnow", code)
                    findings.append({"file": fpath, "fix": "Converted server_default='now()' to universal default=datetime.utcnow"})

                if code != orig:
                    healed[fpath] = code

        # --- C. Heal crud.py ---
        for fpath, code in list(healed.items()):
            if fpath.endswith("crud.py"):
                orig = code

                # 1. Missing UUID or typing imports
                if "UUID" in code and not re.search(r'\bfrom\s+uuid\s+import\s+[^;\n]*\bUUID\b', code):
                    code = self._prepend_python_import(code, "from uuid import UUID")
                    findings.append({"file": fpath, "fix": "Added missing `from uuid import UUID` in crud.py"})

                missing_typing = [t for t in ["Optional", "List", "Dict", "Any"] if re.search(rf'\b{t}\b', code) and not re.search(rf'\bfrom\s+typing\s+import\s+[^;\n]*\b{t}\b', code)]
                if missing_typing:
                    code = f"from typing import {', '.join(missing_typing)}\n" + code
                    findings.append({"file": fpath, "fix": f"Added missing typing imports in crud.py: {', '.join(missing_typing)}"})

                # 2. Replace db.query(Model) with SQLAlchemy 2.0 select(Model)
                if ".query(" in code:
                    if not re.search(r'\bfrom\s+sqlalchemy\s+import\s+[^;\n]*\bselect\b', code):
                        code = "from sqlalchemy import select\n" + code
                    
                    # Pattern: return await db.query(X).offset(Y).limit(Z).all() -> result = await db.execute(select(X).offset(Y).limit(Z)); return result.scalars().all()
                    def replace_query(match: re.Match) -> str:
                        indent = match.group(1)
                        model = match.group(2)
                        modifiers = match.group(3) or ""
                        return f"{indent}result = await db.execute(select({model}){modifiers})\n{indent}return result.scalars().all()"

                    code = re.sub(
                        r'([ \t]*)return\s+await\s+db\.query\(([A-Za-z0-9_]+)\)((?:\.offset\([^)]+\)|\.limit\([^)]+\))*)\.all\(\)',
                        replace_query,
                        code
                    )
                    findings.append({"file": fpath, "fix": "Converted legacy db.query() to SQLAlchemy 2.0 select() in crud.py"})

                if code != orig:
                    healed[fpath] = code

        # --- D. Heal routes/*.py ---
        for fpath, code in list(healed.items()):
            if "/routes/" in fpath.replace("\\", "/") and fpath.endswith(".py"):
                orig = code

                # 1. Ensure typing & SQLAlchemy imports
                if "AsyncSession" in code and not re.search(r'\bimport\s+[^;\n]*\bAsyncSession\b', code):
                    code = "from sqlalchemy.ext.asyncio import AsyncSession\n" + code
                    findings.append({"file": fpath, "fix": "Added missing `from sqlalchemy.ext.asyncio import AsyncSession`"})
                if "UUID" in code and not re.search(r'\bimport\s+[^;\n]*\bUUID\b', code):
                    code = self._prepend_python_import(code, "from uuid import UUID")
                    findings.append({"file": fpath, "fix": "Added missing `from uuid import UUID`"})
                missing_typing = [t for t in ["List", "Optional", "Dict", "Any"] if re.search(rf'\b{t}\b', code) and not re.search(rf'\bfrom\s+typing\s+import\s+[^;\n]*\b{t}\b', code)]
                if missing_typing:
                    code = self._prepend_python_import(code, f"from typing import {', '.join(missing_typing)}")
                    findings.append({"file": fpath, "fix": f"Added missing typing imports: {', '.join(missing_typing)}"})
                
                # Replace invalid placeholder UUID("some_uuid") with uuid.uuid4()
                if 'UUID("some_uuid")' in code or "UUID('some_uuid')" in code:
                    if "import uuid" not in code:
                        code = "import uuid\n" + code
                    code = re.sub(r'UUID\(["\']some_uuid["\']\)', 'uuid.uuid4()', code)
                    findings.append({"file": fpath, "fix": "Replaced placeholder UUID with uuid.uuid4()"})

                # 2. Fix duplicate /api prefix in route decorators
                # When router is included with prefix="/api", @router.get("/api/x") creates /api/api/x
                has_double_prefix = bool(re.search(r'@router\.(get|post|put|delete|patch)\(\s*["\']/api/', code))
                if has_double_prefix:
                    code = re.sub(r'(@router\.(get|post|put|delete|patch)\(\s*["\'])/api/', r'\1/', code)
                    findings.append({"file": fpath, "fix": f"Stripped duplicate /api prefix in {fpath} to prevent 404s"})

                if code != orig:
                    healed[fpath] = code

        # --- E. Heal main.py ---
        for fpath, code in list(healed.items()):
            if fpath.endswith("main.py"):
                orig = code

                # Eliminate fragile UJSONResponse to ensure standard zero-dependency JSON serialization
                if "UJSONResponse" in code:
                    code = re.sub(r'from\s+fastapi\.responses\s+import\s+UJSONResponse\s*\n?', '', code)
                    code = re.sub(r',\s*default_response_class\s*=\s*UJSONResponse', '', code)
                    code = re.sub(r'default_response_class\s*=\s*UJSONResponse\s*,?', '', code)
                    code = re.sub(r'response_class\s*=\s*UJSONResponse\s*,?', '', code)
                    findings.append({"file": fpath, "fix": "Replaced fragile UJSONResponse with standard zero-dependency JSON serialization"})

                # Clean duplicate CORS imports
                cors_lines = [line for line in code.splitlines() if "CORSMiddleware" in line]
                if len(cors_lines) > 1:
                    code = re.sub(r'from\s+starlette\.middleware\.cors\s+import\s+CORSMiddleware\s*\n', '', code)
                    findings.append({"file": fpath, "fix": "Removed duplicate CORSMiddleware import in main.py"})

                # Fix shutdown hook invalid AsyncSessionLocal.close()
                if "AsyncSessionLocal.close()" in code:
                    code = re.sub(r'await\s+AsyncSessionLocal\.close\(\)', 'from app.database import engine\n    await engine.dispose()', code)
                    findings.append({"file": fpath, "fix": "Replaced invalid AsyncSessionLocal.close() with engine.dispose()"})

                # Fix startup hook raw SQL text() & unbound session
                if "async with AsyncSession() as session:" in code or 'session.execute("CREATE TABLE' in code:
                    # Replace with clean startup lifespan table init
                    safe_startup = """from app.database import engine
    from app.models import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)"""
                    code = re.sub(
                        r'async with AsyncSession\(\) as session:\s*\n\s*await session\.execute\([^\n]+\)',
                        safe_startup,
                        code
                    )
                    findings.append({"file": fpath, "fix": "Fixed startup database initialization to use engine.begin()"})

                # Ensure /api/health endpoint is present
                if "/api/health" not in code and "health.router" not in code and "/health" not in code:
                    health_snippet = """
@app.get("/api/health", tags=["health"])
async def health_check():
    return {"status": "ok", "version": "1.0.0"}
"""
                    code = code.strip() + "\n" + health_snippet
                    findings.append({"file": fpath, "fix": "Added /api/health endpoint to main.py"})

                if code != orig:
                    healed[fpath] = code

        # --- F. Heal requirements.txt (Detailed, Categorized & Pinned) ---
        req_path = next((p for p in healed if p.endswith("requirements.txt")), "backend/requirements.txt")
        current_reqs = healed.get(req_path, "")
        
        has_sqlite = is_sqlite or "sqlite" in current_reqs.lower()
        has_postgres = "asyncpg" in current_reqs.lower() or "psycopg" in current_reqs.lower()
        has_stripe = "stripe" in current_reqs.lower() or any("stripe" in c.lower() for c in healed.values())
        has_auth = any("jwt" in c.lower() or "hashed_password" in c.lower() for c in healed.values())

        detailed_req = [
            "# ==============================================================================",
            "# Backend Dependencies — FastAPI Application",
            "# Generated by AI Site Studio (configure & verify before production)",
            "# ==============================================================================",
            "",
            "# Core ASGI Web Framework & Server",
            "fastapi>=0.110.0,<1.0.0",
            "uvicorn[standard]>=0.29.0,<1.0.0",
            "",
            "# Data Validation & Pydantic v2 Settings",
            "pydantic>=2.7.0,<3.0.0",
            "pydantic-settings>=2.2.0,<3.0.0",
            "email-validator>=2.1.0,<3.0.0",
            "",
            "# Database ORM & Async Engine (SQLAlchemy 2.0)",
            "sqlalchemy>=2.0.30,<3.0.0",
        ]

        # Strictly enforce PostgreSQL (asyncpg) - No SQLite
        detailed_req.append("asyncpg>=0.29.0,<1.0.0            # Async PostgreSQL driver for production and local environments")
        if has_sqlite:
            detailed_req.append("aiosqlite>=0.20.0,<1.0.0")

        detailed_req.extend([
            "",
            "# Database Migrations",
            "alembic>=1.13.0,<2.0.0",
            "",
            "# Environment Variables & Utilities",
            "python-dotenv>=1.0.1,<2.0.0",
            "httpx>=0.27.0,<1.0.0",
            "python-multipart>=0.0.9,<1.0.0",
        ])

        if has_stripe:
            detailed_req.extend([
                "",
                "# Payments & Billing",
                "stripe>=8.0.0,<12.0.0",
            ])

        if has_auth:
            detailed_req.extend([
                "",
                "# Authentication & Security",
                "passlib[bcrypt]>=1.7.4,<2.0.0",
                "bcrypt>=4.0.1,<4.1.0",
                "python-jose[cryptography]>=3.3.0,<4.0.0",
            ])

        # Preserve additional declared runtime dependencies instead of silently
        # dropping packages imported by generated application code.
        known = {re.split(r"[\[<>=!~;\s]", line.strip(), 1)[0].lower().replace("_", "-")
                 for line in detailed_req if line.strip() and not line.startswith("#")}
        for line in current_reqs.splitlines():
            name = re.split(r"[\[<>=!~;\s]", line.strip(), 1)[0].lower().replace("_", "-")
            if re.fullmatch(r"[a-z0-9][a-z0-9.-]*", name) and name not in known:
                detailed_req.append(line)
                known.add(name)
        healed[req_path] = "\n".join(detailed_req) + "\n"
        findings.append({"file": req_path, "fix": "Generated comprehensive pinned requirements.txt with categorized details (zero fragile C dependencies)"})

        # --- G. Heal schemas.py (Pydantic v2 __root__ migration & UUID string union) ---
        for fpath, code in list(healed.items()):
            if fpath.endswith("schemas.py"):
                orig = code
                if "__root__" in code:
                    if "RootModel" not in code:
                        code = re.sub(r'from\s+pydantic\s+import\s+', 'from pydantic import RootModel, ', code, count=1)
                    code = re.sub(
                        r'class\s+([A-Za-z0-9_]+)\s*\([^)]*\)\s*:\s*\n\s*__root__\s*:\s*([^=\n]+)(?:=[^\n]*)?',
                        r'class \1(RootModel[\2]):\n    pass',
                        code
                    )
                    findings.append({"file": fpath, "fix": "Migrated legacy Pydantic __root__ model to RootModel for Pydantic v2 compatibility"})

                # Fix Pydantic v2 string validation errors when models return UUID
                if "id: str" in code:
                    if "from uuid import UUID" not in code:
                        code = self._prepend_python_import(code, "from uuid import UUID")
                    match_typ = re.search(r'from\s+typing\s+import\s+([^\n]+)', code)
                    if match_typ:
                        if "Union" not in match_typ.group(1):
                            code = code[:match_typ.start()] + f"from typing import Union, {match_typ.group(1)}" + code[match_typ.end():]
                    else:
                        code = "from typing import Union\n" + code
                    code = re.sub(r'\bid:\s*str\b', 'id: Union[UUID, str]', code)
                    code = re.sub(r'\bcreated_by:\s*str\b', 'created_by: Optional[Union[UUID, str]] = None', code)
                    findings.append({"file": fpath, "fix": "Permitted both UUID and string types in schemas to prevent ResponseValidationError"})

                if "BaseModel" in code and "from_attributes" not in code:
                    code = re.sub(
                        r'(class\s+[A-Za-z0-9_]+Read\s*\([^)]*\)\s*:\s*\n)',
                        r'\1    model_config = {"from_attributes": True}\n',
                        code
                    )

                if code != orig:
                    healed[fpath] = code

        from app.services.generated_api_contract import reconcile_model_imports
        healed, import_fixes, _ = reconcile_model_imports(healed)
        findings.extend(import_fixes)
        return healed, findings

    # -------------------------------------------------------------------------
    # 2. Deterministic Frontend Auto-Healers (React / TypeScript / Vite / Next)
    # -------------------------------------------------------------------------

    def heal_react_frontend(self, react_files: Dict[str, str]) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
        """
        Clean React/TypeScript frontend files:
        1. Guarantee frontend/src/vite-env.d.ts with /// <reference types="vite/client" />
        2. Remove spurious `export default App;` blindly added to non-App components
        3. Validate package.json scripts and tsconfig
        """
        healed = dict(react_files)
        findings: List[Dict[str, Any]] = []

        # 1. Guarantee vite-env.d.ts
        has_vite_env = any(p.endswith("vite-env.d.ts") for p in healed)
        if not has_vite_env:
            vite_env_path = "frontend/src/vite-env.d.ts"
            healed[vite_env_path] = '/// <reference types="vite/client" />\n'
            findings.append({"file": vite_env_path, "fix": "Generated missing vite-env.d.ts for Vite import.meta.env typing"})

        # 1b. Guarantee tsconfig.node.json if tsconfig.json references it
        tsconfig_entry = next((p for p in healed if p.endswith("tsconfig.json")), None)
        if tsconfig_entry and "tsconfig.node.json" in healed[tsconfig_entry] and not any(p.endswith("tsconfig.node.json") for p in healed):
            ts_node_path = os.path.dirname(tsconfig_entry).rstrip("/") + "/tsconfig.node.json"
            if ts_node_path.startswith("/"):
                ts_node_path = "tsconfig.node.json"
            healed[ts_node_path] = (
                '{\n  "compilerOptions": {\n    "composite": true,\n    "skipLibCheck": true,\n'
                '    "module": "ESNext",\n    "moduleResolution": "bundler",\n'
                '    "allowSyntheticDefaultImports": true,\n    "strict": true\n  },\n'
                '  "include": ["vite.config.ts"]\n}\n'
            )
            findings.append({"file": ts_node_path, "fix": "Generated missing tsconfig.node.json referenced by tsconfig.json"})

        # 2. Clean bogus `export default App;` in non-App components & sanitize JSX/TSX syntax
        for fpath, code in list(healed.items()):
            if fpath.endswith((".tsx", ".jsx", ".ts", ".js")):
                orig = code
                ext = os.path.splitext(fpath)[1].lower()
                basename = os.path.basename(fpath).split(".")[0]
                if basename != "App":
                    # If file has export default App; but does NOT define App
                    if re.search(r'export\s+default\s+App\s*;', code) and "function App" not in code and "const App" not in code:
                        code = re.sub(r'\n*export\s+default\s+App\s*;?\s*$', '', code).strip() + "\n"
                        findings.append({"file": fpath, "fix": f"Removed invalid `export default App;` from {basename}"})
                sanitized = ai_debugger.sanitize_code_heuristics(code, ext)
                if ext in (".tsx", ".jsx"):
                    sanitized = repair_truncated_jsx(sanitized)
                if sanitized != code:
                    code = sanitized
                    findings.append({"file": fpath, "fix": f"Sanitized JSX/TSX syntax and balanced tags in {os.path.basename(fpath)}"})
                if code != orig:
                    healed[fpath] = code

        # 3. Guarantee postcss.config.js for Tailwind processing
        has_postcss = any(p.endswith(("postcss.config.js", "postcss.config.cjs", "postcss.config.mjs")) for p in healed)
        if not has_postcss:
            postcss_path = "frontend/postcss.config.js"
            healed[postcss_path] = "export default {\n  plugins: {\n    tailwindcss: {},\n    autoprefixer: {},\n  },\n};\n"
            findings.append({"file": postcss_path, "fix": "Generated missing postcss.config.js so Tailwind CSS compiles into styles"})

        # 4. Heal CSS files (fix invalid @outline and ensure @tailwind directives)
        for fpath, code in list(healed.items()):
            if fpath.endswith((".css", ".scss")):
                orig = code
                imports = re.findall(r"^@import\s+[^;\n]+;\s*", code, flags=re.MULTILINE)
                if imports:
                    code = "\n".join(item.strip() for item in imports) + "\n" + re.sub(
                        r"^@import\s+[^;\n]+;\s*", "", code, flags=re.MULTILINE
                    )
                if "@outline:" in code:
                    code = code.replace("@outline:", "outline:")
                    findings.append({"file": fpath, "fix": "Fixed invalid CSS `@outline: none;` to `outline: none;`"})
                if fpath.endswith("index.css") and "@tailwind" not in code:
                    code = "@tailwind base;\n@tailwind components;\n@tailwind utilities;\n\n" + code
                    findings.append({"file": fpath, "fix": "Added missing `@tailwind` directives to index.css"})
                if fpath.endswith("index.css") and "@keyframes" not in code:
                    code += (
                        "\n/* Studio Rich Motion & Animation System */\n"
                        "html { scroll-behavior: smooth; }\n"
                        "@keyframes studioPageEnter {\n"
                        "  from { opacity: 0; transform: translateY(18px); }\n"
                        "  to { opacity: 1; transform: translateY(0); }\n"
                        "}\n"
                        "@keyframes studioTextReveal {\n"
                        "  from { opacity: 0; transform: translateY(38px); filter: blur(8px); }\n"
                        "  to { opacity: 1; transform: translateY(0); filter: blur(0); }\n"
                        "}\n"
                        "@keyframes studioFadeUp {\n"
                        "  from { opacity: 0; transform: translateY(32px); }\n"
                        "  to { opacity: 1; transform: translateY(0); }\n"
                        "}\n"
                        "@keyframes studioFadeLeft {\n"
                        "  from { opacity: 0; transform: translateX(-38px); }\n"
                        "  to { opacity: 1; transform: translateX(0); }\n"
                        "}\n"
                        "@keyframes studioFadeRight {\n"
                        "  from { opacity: 0; transform: translateX(38px); }\n"
                        "  to { opacity: 1; transform: translateX(0); }\n"
                        "}\n"
                        "@keyframes studioScaleIn {\n"
                        "  from { opacity: 0; transform: scale(0.9); }\n"
                        "  to { opacity: 1; transform: scale(1); }\n"
                        "}\n"
                        "@keyframes studioClipReveal {\n"
                        "  from { opacity: 0; clip-path: inset(14% 0 0 0 round 16px); transform: scale(1.08); }\n"
                        "  to { opacity: 1; clip-path: inset(0 0 0 0 round 16px); transform: scale(1); }\n"
                        "}\n"
                        "@keyframes studioFloat {\n"
                        "  0%, 100% { transform: translateY(0px); }\n"
                        "  50% { transform: translateY(-9px); }\n"
                        "}\n"
                        "@keyframes studioShimmer {\n"
                        "  0% { transform: translateX(-140%) skewX(-22deg); }\n"
                        "  100% { transform: translateX(250%) skewX(-22deg); }\n"
                        "}\n"
                        "main { animation: studioPageEnter 0.7s cubic-bezier(0.16, 1, 0.3, 1) both; }\n"
                        "main h1 { animation: studioTextReveal 0.9s cubic-bezier(0.16, 1, 0.3, 1) 0.1s both; }\n"
                        ".animate-fade-in, .animate-fade-up { animation: studioFadeUp 0.8s cubic-bezier(0.16, 1, 0.3, 1) both; }\n"
                        ".animate-fade-left { animation: studioFadeLeft 0.8s cubic-bezier(0.16, 1, 0.3, 1) both; }\n"
                        ".animate-fade-right { animation: studioFadeRight 0.8s cubic-bezier(0.16, 1, 0.3, 1) both; }\n"
                        ".animate-scale-in { animation: studioScaleIn 0.75s cubic-bezier(0.34, 1.56, 0.64, 1) both; }\n"
                        ".animate-clip-reveal { animation: studioClipReveal 0.95s cubic-bezier(0.16, 1, 0.3, 1) both; }\n"
                        ".animate-float { animation: studioFloat 4.2s ease-in-out infinite; }\n"
                        ".studio-card-hover { transition: transform 0.35s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.35s cubic-bezier(0.16, 1, 0.3, 1); }\n"
                        ".studio-card-hover:hover { transform: translateY(-8px) scale(1.015); box-shadow: 0 24px 44px -12px rgba(0, 0, 0, 0.18); }\n"
                        ".stagger-children > *:nth-child(1) { animation: studioFadeUp 0.7s cubic-bezier(0.16, 1, 0.3, 1) 0.05s both; }\n"
                        ".stagger-children > *:nth-child(2) { animation: studioFadeUp 0.7s cubic-bezier(0.16, 1, 0.3, 1) 0.13s both; }\n"
                        ".stagger-children > *:nth-child(3) { animation: studioFadeUp 0.7s cubic-bezier(0.16, 1, 0.3, 1) 0.21s both; }\n"
                        ".stagger-children > *:nth-child(4) { animation: studioFadeUp 0.7s cubic-bezier(0.16, 1, 0.3, 1) 0.29s both; }\n"
                        ".stagger-children > *:nth-child(5) { animation: studioFadeUp 0.7s cubic-bezier(0.16, 1, 0.3, 1) 0.37s both; }\n"
                        ".stagger-children > *:nth-child(6) { animation: studioFadeUp 0.7s cubic-bezier(0.16, 1, 0.3, 1) 0.45s both; }\n"
                        "@media (prefers-reduced-motion: reduce) {\n"
                        "  *, *::before, *::after {\n"
                        "    animation-duration: 0.01ms !important;\n"
                        "    transition-duration: 0.01ms !important;\n"
                        "    scroll-behavior: auto !important;\n"
                        "  }\n"
                        "}\n"
                    )
                    findings.append({"file": fpath, "fix": "Injected full rich keyframe motion system and reduced-motion rules into index.css"})
                if code != orig:
                    healed[fpath] = code

        # 5. Ensure CSS is imported in main entry file
        for fpath, code in list(healed.items()):
            if fpath.endswith(("main.tsx", "main.jsx", "index.tsx", "index.jsx")):
                if "index.css" not in code and "globals.css" not in code and "App.css" not in code:
                    code = "import './index.css';\n" + code
                    healed[fpath] = code
                    findings.append({"file": fpath, "fix": f"Added `import './index.css'` in {fpath} to apply stylesheets"})

        return healed, findings

    # -------------------------------------------------------------------------
    # 3. Python AST Syntax Check
    # -------------------------------------------------------------------------

    def check_python_syntax(self, backend_files: Dict[str, str]) -> List[Dict[str, str]]:
        """Run AST parsing on all .py files to catch syntax errors."""
        syntax_errors = []
        for fpath, code in backend_files.items():
            if fpath.endswith(".py"):
                try:
                    ast.parse(code, filename=fpath)
                except SyntaxError as e:
                    syntax_errors.append({
                        "file": fpath,
                        "line": str(e.lineno or 0),
                        "offset": str(e.offset or 0),
                        "message": str(e.msg),
                        "text": str(e.text or "").strip()
                    })
        return syntax_errors

    async def verify_backend_build(
        self,
        backend_files: Dict[str, str],
        stack_key: str = "react-fastapi",
        max_attempts: int = 2,
    ) -> Tuple[bool, str, Dict[str, str]]:
        """
        Verify backend build/compilation in an isolated temp directory:
        - Python (FastAPI / Django): AST parse + `python -m compileall -q`
        - Node (Express / NestJS): `node --check` on .js/.mjs or `npm run build` for TS
        Auto-heals failing files with AIDebuggerService and re-verifies.
        """
        current_files = dict(backend_files)
        if not current_files:
            return True, "No backend files to verify.", current_files

        is_node_backend = any(k in stack_key.lower() for k in ("express", "nest", "node")) or (
            any(p.endswith("package.json") for p in current_files) and not any(p.endswith(".py") for p in current_files)
        )

        temp_dir = tempfile.mkdtemp(prefix="studio_backend_build_")
        try:
            for attempt in range(1, max_attempts + 1):
                target_root = Path(temp_dir).resolve()
                for rel_path, content in current_files.items():
                    clean_rel = rel_path.replace("\\", "/").lstrip("/")
                    if clean_rel.startswith("backend/"):
                        clean_rel = clean_rel[len("backend/"):]
                    target = (target_root / clean_rel).resolve()
                    if not target.is_relative_to(target_root):
                        return False, "Generated backend contains an unsafe file path.", current_files
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content, encoding="utf-8")

                if not is_node_backend:
                    syntax_errors = self.check_python_syntax(current_files)
                    if not syntax_errors:
                        proc = await asyncio.to_thread(
                            subprocess.run,
                            [sys.executable, "-m", "compileall", "-q", str(target_root)],
                            capture_output=True,
                            text=True,
                            timeout=60,
                        )
                        if proc.returncode == 0:
                            return True, "Backend Python AST & compileall passed (runtime startup probe still required).", current_files
                        err_msg = (proc.stderr or proc.stdout or "compileall failed").strip()
                    else:
                        err_msg = "; ".join(f"{e['file']}:{e['line']} {e['message']}" for e in syntax_errors)

                    if attempt < max_attempts:
                        for err in syntax_errors:
                            fpath = err["file"]
                            if fpath in current_files:
                                fixed = await ai_debugger.debug_code_with_ai(
                                    code=current_files[fpath],
                                    filename=fpath,
                                    error_message=f"SyntaxError at line {err['line']}: {err['message']} in code: {err['text']}",
                                    framework="python",
                                )
                                if fixed:
                                    current_files[fpath] = fixed
                        continue
                    return False, f"Backend Python build check failed: {err_msg}", current_files

                # Node / TypeScript backend check
                has_ts_build = any(p.endswith("tsconfig.json") for p in current_files)
                pkg_entry = next((current_files[p] for p in current_files if p.endswith("package.json")), "")
                has_build_script = False
                if pkg_entry:
                    try:
                        has_build_script = "build" in (json.loads(pkg_entry).get("scripts") or {})
                    except Exception:
                        pass

                if has_ts_build and has_build_script:
                    from app.services.studio_runtime import studio_runtime
                    build_res = await asyncio.to_thread(
                        studio_runtime.run_project_build_sync,
                        temp_dir,
                        script_name="build",
                        timeout_seconds=int(getattr(settings, "STUDIO_BUILD_TIMEOUT_SECONDS", 240)),
                    )
                    if build_res.exit_code == 0:
                        return True, "Backend TypeScript `npm run build` verified (0 errors).", current_files
                    if attempt < max_attempts:
                        success, final_log, repaired = await ai_debugger.debug_project_build(
                            project_root=temp_dir,
                            build_cmd=["npm", "run", "build"],
                            initial_error_log=build_res.logs or "Backend build failed",
                            max_attempts=1,
                            framework="node",
                        )
                        for rel_repaired, fixed_content in repaired.items():
                            norm = rel_repaired.replace("\\", "/")
                            for candidate in (f"backend/{norm}", norm):
                                if candidate in current_files:
                                    current_files[candidate] = fixed_content
                        if success:
                            return True, "Backend TypeScript build repaired and verified.", current_files
                        continue
                    return False, f"Backend TypeScript build failed: {(build_res.logs or '')[:400]}", current_files

                # Plain JS syntax check via `node --check`
                node_bin = shutil.which("node")
                if not node_bin:
                    return False, "Backend build was not verified: node is unavailable for the required syntax check.", current_files

                js_errors: List[Tuple[str, str]] = []
                for rel_path in current_files:
                    if rel_path.endswith((".js", ".mjs", ".cjs")):
                        clean_rel = rel_path.replace("\\", "/").lstrip("/")
                        if clean_rel.startswith("backend/"):
                            clean_rel = clean_rel[len("backend/"):]
                        file_on_disk = (target_root / clean_rel).resolve()
                        if file_on_disk.exists():
                            proc = await asyncio.to_thread(
                                subprocess.run,
                                [node_bin, "--check", str(file_on_disk)],
                                capture_output=True,
                                text=True,
                                timeout=20,
                            )
                            if proc.returncode != 0:
                                js_errors.append((rel_path, (proc.stderr or proc.stdout or "Syntax error").strip()))

                if not js_errors:
                    return True, "Backend Node.js syntax check passed (runtime startup not probed).", current_files

                if attempt < max_attempts:
                    for rel_path, err_text in js_errors:
                        fixed = await ai_debugger.debug_code_with_ai(
                            code=current_files[rel_path],
                            filename=rel_path,
                            error_message=err_text,
                            framework="javascript",
                        )
                        if fixed:
                            current_files[rel_path] = fixed
                    continue
                return False, f"Backend Node.js syntax check failed: {js_errors[0][0]}: {js_errors[0][1][:300]}", current_files

            return False, "Backend build verification did not pass.", current_files
        except Exception as exc:
            logger.error("Backend build verification error: %s", exc)
            return False, f"Backend build verification failed: {exc}", current_files
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    # -------------------------------------------------------------------------
    # 4. Frontend Build Check (npm run build)
    # -------------------------------------------------------------------------

    async def verify_frontend_build(
        self,
        react_files: Dict[str, str],
        max_attempts: int = 2,
        framework: str = "react",
        allow_repair: bool = True,
        asset_files: Optional[Dict[str, bytes]] = None,
    ) -> Tuple[bool, str, Dict[str, str]]:
        """
        Staging frontend in temp directory and running `npm run build` (plus TypeScript checks when TS is present).
        Never reports a fake pass: validates build commands, falls back to real local `npm` only in non-production
        when Docker is unavailable, and invokes AIDebuggerService when `allow_repair=True`.
        """
        import json
        import re
        import subprocess
        import types

        temp_dir = tempfile.mkdtemp(prefix="studio_frontend_build_")
        current_files = dict(react_files)

        try:
            # Stage frontend files into temp_dir
            for rel_path, content in {**current_files, **(asset_files or {})}.items():
                clean_rel = rel_path.replace("\\", "/").lstrip("/")
                if clean_rel.startswith("frontend/"):
                    clean_rel = clean_rel[len("frontend/"):]
                target_root = Path(temp_dir).resolve()
                target = (target_root / clean_rel).resolve()
                if not target.is_relative_to(target_root):
                    return False, "Generated frontend contains an unsafe file path.", current_files
                target.parent.mkdir(parents=True, exist_ok=True)
                if isinstance(content, bytes):
                    target.write_bytes(content)
                else:
                    target.write_text(content, encoding="utf-8")

            # Check if package.json exists and validate its build command honestly
            pkg_json = Path(temp_dir) / "package.json"
            if not pkg_json.exists():
                return False, "Project does not contain a frontend 'package.json' entry point.", current_files

            # Auto-heal pre-build ONLY when repair is explicitly permitted
            if allow_repair:
                try:
                    from app.services.deployment_readiness_auditor import deployment_readiness_auditor
                    deployment_readiness_auditor.heal_pre_build(temp_dir)
                    for path in list(current_files):
                        relative = path.replace("\\", "/").removeprefix("frontend/")
                        staged_p = Path(temp_dir) / relative
                        if staged_p.exists():
                            current_files[path] = staged_p.read_text(encoding="utf-8")
                except Exception as e_pre_heal:
                    logger.warning(f"Frontend pre-heal warning: {e_pre_heal}")

            try:
                pkg_obj = json.loads(pkg_json.read_text(encoding="utf-8"))
            except Exception as exc_pkg:
                return False, f"Frontend package.json contains invalid JSON: {exc_pkg}", current_files

            scripts = pkg_obj.get("scripts") if isinstance(pkg_obj.get("scripts"), dict) else {}
            deps_all = {
                **(pkg_obj.get("dependencies") if isinstance(pkg_obj.get("dependencies"), dict) else {}),
                **(pkg_obj.get("devDependencies") if isinstance(pkg_obj.get("devDependencies"), dict) else {}),
            }
            build_cmd_str = str(scripts.get("build") or "").strip()

            is_placeholder_cmd = bool(
                not build_cmd_str
                or re.fullmatch(r"(?:echo\b.*|true|:|exit\s+0)", build_cmd_str, re.IGNORECASE)
            )
            if is_placeholder_cmd:
                if not allow_repair:
                    return False, f"Frontend package.json has missing or placeholder 'build' script: {build_cmd_str!r}.", current_files
                if "next" in deps_all:
                    build_cmd_str = "next build"
                elif (Path(temp_dir) / "tsconfig.json").exists() and "typescript" in deps_all and "vite" in deps_all:
                    build_cmd_str = "vue-tsc --noEmit && vite build" if framework == "vue" else "tsc --noEmit && vite build"
                elif "vite" in deps_all:
                    build_cmd_str = "vite build"
                else:
                    build_cmd_str = "vite build"
                pkg_obj.setdefault("scripts", {})["build"] = build_cmd_str
                updated_pkg_txt = json.dumps(pkg_obj, indent=2) + "\n"
                pkg_json.write_text(updated_pkg_txt, encoding="utf-8")
                pkg_key = next((k for k in current_files if k.replace("\\", "/").endswith("package.json")), "frontend/package.json")
                current_files[pkg_key] = updated_pkg_txt

            # Validate any chained `npm run <sub_script>` calls exist inside package.json scripts
            for sub_script in re.findall(r"\bnpm\s+run\s+([A-Za-z0-9:_-]+)", build_cmd_str):
                if sub_script not in scripts:
                    return False, f"Frontend build command references missing npm script '{sub_script}' in package.json.", current_files

            # Ensure TypeScript typechecking runs if project has .ts/.tsx files and uses plain `vite build`
            has_ts_sources = any(p.endswith((".ts", ".tsx")) for p in current_files)
            if (
                allow_repair
                and has_ts_sources
                and (Path(temp_dir) / "tsconfig.json").exists()
                and "typescript" in deps_all
                and "vite" in deps_all
                and re.fullmatch(r"(?:npx\s+)?vite\s+build(?:\s+.*)?", build_cmd_str)
                and "tsc" not in build_cmd_str
            ):
                checker = "vue-tsc --noEmit" if framework == "vue" else "tsc --noEmit"
                build_cmd_str = f"{checker} && {build_cmd_str}"
                pkg_obj.setdefault("scripts", {})["build"] = build_cmd_str
                updated_pkg_txt = json.dumps(pkg_obj, indent=2) + "\n"
                pkg_json.write_text(updated_pkg_txt, encoding="utf-8")
                pkg_key = next((k for k in current_files if k.replace("\\", "/").endswith("package.json")), "frontend/package.json")
                current_files[pkg_key] = updated_pkg_txt

            # A zero exit code alone is not proof that a deployable application
            # was produced. Retrieve the actual Vite/Next artifact from Docker.
            output_dir = None
            output_marker = None
            if re.search(r"\bvite\s+build\b", build_cmd_str):
                out_match = re.search(r"--outDir[=\s]+[\"']?([^\s\"']+)", build_cmd_str)
                output_dir = out_match.group(1) if out_match else "dist"
                if not out_match:
                    for name, source in current_files.items():
                        if "vite.config." in name:
                            configured = re.search(r"\boutDir\s*:\s*[\"']([^\"']+)[\"']", source)
                            if configured:
                                output_dir = configured.group(1)
                                break
                output_marker = "index.html"
            elif re.search(r"\bnext\s+build\b", build_cmd_str):
                output_dir, output_marker = ".next", "BUILD_ID"
            if output_dir:
                artifact_root = (Path(temp_dir) / output_dir).resolve()
                if artifact_root == Path(temp_dir).resolve() or not artifact_root.is_relative_to(Path(temp_dir).resolve()):
                    return False, "Frontend build output must stay inside its isolated project directory.", current_files
                if artifact_root.exists():
                    shutil.rmtree(artifact_root)

            logger.info("📦 [Framework Auditor] Running frontend build check (%s)...", build_cmd_str)
            import app.services.studio_runtime as _sr_mod
            studio_runtime = _sr_mod.studio_runtime
            runtime_err_cls = getattr(_sr_mod, "StudioRuntimeError", RuntimeError)
            timeout_secs = int(getattr(settings, "STUDIO_BUILD_TIMEOUT_SECONDS", 240))

            used_local_npm = False
            try:
                build_result = await asyncio.to_thread(
                    studio_runtime.run_project_build_sync,
                    temp_dir,
                    script_name="build",
                    timeout_seconds=timeout_secs,
                    output_dir=output_dir,
                )
            except Exception as exc_rt:
                if not isinstance(exc_rt, runtime_err_cls) and type(exc_rt).__name__ != "StudioRuntimeError":
                    raise
                env_mode = str(getattr(settings, "ENVIRONMENT", "development") or "development").lower()
                if env_mode == "production":
                    return False, f"Isolated Docker build runtime is unavailable in production: {exc_rt}", current_files
                npm_bin = shutil.which("npm")
                if not npm_bin:
                    return False, f"Docker runtime unavailable ({exc_rt}) and local npm binary is not installed.", current_files

                used_local_npm = True

                def _run_local_npm_build():
                    env_map = {**os.environ, "NODE_ENV": "development", "CI": "1"}
                    inst = subprocess.run(
                        [npm_bin, "install", "--include=dev", "--ignore-scripts", "--prefer-offline", "--no-audit", "--no-fund", "--progress=false"],
                        cwd=temp_dir,
                        env=env_map,
                        capture_output=True,
                        text=True,
                        timeout=timeout_secs,
                    )
                    if inst.returncode != 0:
                        return types.SimpleNamespace(
                            exit_code=inst.returncode,
                            logs=((inst.stdout or "") + "\n" + (inst.stderr or "")).strip(),
                        )
                    bld = subprocess.run(
                        [npm_bin, "run", "build"],
                        cwd=temp_dir,
                        env=env_map,
                        capture_output=True,
                        text=True,
                        timeout=timeout_secs,
                    )
                    logs_all = "\n".join(p for p in (inst.stdout, inst.stderr, bld.stdout, bld.stderr) if p and p.strip())
                    return types.SimpleNamespace(exit_code=bld.returncode, logs=logs_all)

                build_result = await asyncio.to_thread(_run_local_npm_build)

            build_logs_str = str(getattr(build_result, "logs", "") or "")
            if build_result.exit_code == 0 and 'Missing script: "build"' in build_logs_str:
                return False, "npm reported Missing script: 'build' despite exit code 0.", current_files

            if build_result.exit_code == 0:
                if output_dir and not (Path(temp_dir) / output_dir / output_marker).is_file():
                    return False, f"Frontend build exited 0 without producing {output_dir}/{output_marker}.", current_files
                mode_label = "local Node runtime" if used_local_npm else "isolated Studio Docker runtime"
                logger.info("🎉 [Framework Auditor] Frontend `npm run build` PASSED via %s!", mode_label)
                return True, f"Frontend `npm run build` ({build_cmd_str}) verified via {mode_label}.", current_files

            error_log = build_logs_str or "Isolated build failed without diagnostic output."
            agent_memory.record_validation(error_log, "frontend_build")
            if not allow_repair:
                return False, error_log, current_files
            if "command timed out" in error_log.lower():
                logger.warning("⚠️ [Framework Auditor] Frontend install/build exceeded the configured timeout; stopping this build without an AI repair loop.")
                return False, error_log, current_files
            logger.warning("⚠️ [Framework Auditor] Frontend `npm run build` failed: %s. Launching AI Debugger loop...", error_log[:300])

            # Launch AI Debugger loop (verifying required build artifact exists after repair)
            build_exec_cmd = ["npm", "run", "build"]
            resolved_fw = "nextjs" if ("next" in deps_all and framework == "react") else framework
            success, final_log, repaired = await ai_debugger.debug_project_build(
                project_root=temp_dir,
                build_cmd=build_exec_cmd,
                initial_error_log=error_log,
                max_attempts=max_attempts,
                framework=resolved_fw,
                output_dir=output_dir,
                output_marker=output_marker,
            )

            # Map repaired files back to react_files dict
            has_fe_prefix = any(k.replace("\\", "/").startswith("frontend/") for k in current_files)
            for rel_repaired, fixed_content in repaired.items():
                norm_rel = rel_repaired.replace("\\", "/").lstrip("./")
                orig_key = f"frontend/{norm_rel}"
                if orig_key in current_files:
                    current_files[orig_key] = fixed_content
                elif norm_rel in current_files:
                    current_files[norm_rel] = fixed_content
                else:
                    current_files[orig_key if has_fe_prefix else norm_rel] = fixed_content

            return success, final_log, current_files

        except Exception as exc:
            logger.error("Frontend build verification error: %s", exc)
            return False, f"Frontend build verification failed: {exc}", current_files
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    # -------------------------------------------------------------------------
    # 5. Full Orchestration Pipeline
    # -------------------------------------------------------------------------

    async def audit_and_heal_fullstack(
        self,
        stack_key: str,
        backend_files: Dict[str, str],
        react_files: Dict[str, str],
        prompt: str,
        architecture: Dict[str, Any],
        status_callback: Optional[Callable[[str], Any]] = None,
        asset_files: Optional[Dict[str, bytes]] = None,
    ) -> Tuple[Dict[str, str], Dict[str, str], Dict[str, Any]]:
        """
        Complete Framework Testing & Audit pipeline.
        1. Emits progress via status_callback.
        2. Heals backend code (SQLAlchemy 2.0, FastAPI, imports, route prefixes, health endpoint).
        3. Parses Python AST syntax across all backend files.
        4. Heals frontend code (vite-env.d.ts, export cleanups).
        5. Runs `npm run build` to verify production compilation.
        6. Returns (healed_backend_files, healed_react_files, audit_report).
        """
        audit_report: Dict[str, Any] = {
            "stack": stack_key,
            "backend_healed_fixes": [],
            "frontend_healed_fixes": [],
            "syntax_errors_found": [],
            "backend_build_verified": False,
            "backend_build_log": "",
            "build_verified": False,
            "build_log": "",
            "health_endpoint_verified": False,
        }

        # Step 1: Backend Healing & Build Check
        if backend_files:
            if status_callback:
                await status_callback("Auditing backend database models, API routes, and verifying backend build.")
            
            backend_files, be_fixes = self.heal_fastapi_backend(backend_files)
            audit_report["backend_healed_fixes"] = be_fixes

            from app.services.generated_api_contract import reconcile_model_imports
            backend_files, import_fixes, _ = reconcile_model_imports(backend_files)
            if import_fixes:
                audit_report["backend_healed_fixes"].extend(import_fixes)

            syntax_errors = self.check_python_syntax(backend_files)
            audit_report["syntax_errors_found"] = syntax_errors
            be_ok, be_log, backend_files = await self.verify_backend_build(
                backend_files, stack_key=stack_key, max_attempts=2
            )
            audit_report["backend_build_verified"] = be_ok
            audit_report["backend_build_log"] = be_log[:1000]

            # Verify /api/health route presence
            has_health = any("/api/health" in content or "read_health" in content or "health_check" in content for content in backend_files.values())
            audit_report["health_endpoint_present"] = has_health
            audit_report["health_endpoint_verified"] = False  # Set only by an actual runtime probe.

        # Step 2: Frontend Healing & Build Check
        if react_files:
            stack_low = stack_key.lower()
            if stack_low.startswith("vue-") or "vue" in stack_low.split("-"):
                frontend_framework = "vue"
            elif stack_low.startswith("angular-") or "angular" in stack_low.split("-"):
                frontend_framework = "angular"
            elif "next" in stack_low:
                frontend_framework = "nextjs"
            else:
                frontend_framework = "react"
            if status_callback:
                await status_callback("Validating frontend components, TypeScript typings, and verifying `npm run build`.")
            
            if frontend_framework == "react":
                react_files, fe_fixes = self.heal_react_frontend(react_files)
            else:
                fe_fixes = []
            audit_report["frontend_healed_fixes"] = fe_fixes

            # Run build verification
            success, build_log, react_files = await self.verify_frontend_build(react_files, max_attempts=2, framework=frontend_framework, asset_files=asset_files)
            audit_report["build_verified"] = success
            audit_report["build_log"] = build_log[:1000]

            # A timeout means the isolated runtime could not finish verification;
            # it does not mean the generated source should be discarded. Stop here
            # to avoid invoking repair agents and repeating the same slow build.
            if not success and "command timed out" in build_log.lower():
                audit_report["build_timed_out"] = True
                audit_report["runtime_findings"] = self.audit_fullstack_runtime_and_assets(
                    backend_files, react_files, stack_key, asset_paths=set(asset_files or {})
                )
                audit_report["passed"] = False
                audit_report["summary"] = (
                    "Frontend build verification timed out. Final verification must pass before packaging."
                )
                if status_callback:
                    await status_callback(
                        "Frontend build timed out; skipping build-dependent AI repairs. Release remains blocked until final verification passes."
                    )
                return backend_files, react_files, audit_report

            if status_callback:
                if success:
                    await status_callback("Frontend production build passed (`npm run build`, artifact verified).")
                else:
                    await status_callback("Frontend build verification flagged issues; running deep runtime & asset audit.")

        # Step 3: Deep Runtime, Image, Route, and API Contract Audit + Auto-Repair
        runtime_findings = self.audit_fullstack_runtime_and_assets(backend_files, react_files, stack_key, asset_paths=set(asset_files or {}))
        fe_issue_files = {
            f["file"] for f in runtime_findings
            if f.get("category") in ("jsx_syntax", "preview_compat", "missing_asset", "dead_route", "missing_animations", "missing_motion_accessibility", "component_prop_contract")
            and f.get("file") in react_files
        }
        fe_modified = False
        for fpath in fe_issue_files:
            issue_msgs = "; ".join(f["message"] for f in runtime_findings if f.get("file") == fpath)
            fixed_fe = await ai_debugger.debug_code_with_ai(
                code=react_files[fpath],
                filename=fpath,
                error_message=(
                    f"{issue_msgs}. Fix all listed issues: balance JSX/TSX braces/parens, "
                    "replace missing local image paths with valid project assets or verified placeholder URLs, "
                    "and ensure all <Link to> routes match declared <Route> paths."
                ),
                framework=frontend_framework if react_files else "react",
            )
            if fixed_fe and fixed_fe != react_files[fpath]:
                react_files[fpath] = fixed_fe
                fe_modified = True
                audit_report["frontend_healed_fixes"].append({"file": fpath, "fix": f"AI repaired runtime/asset/route issue: {issue_msgs[:120]}"})

        api_mismatches = [f for f in runtime_findings if f.get("category") == "api_mismatch"]
        be_modified = False
        if api_mismatches and backend_files:
            be_target = next(
                (p for p in backend_files if p.endswith(("app/main.py", "main.py", "routes.py", "server.js", "app.js", "index.js"))),
                next(iter(backend_files)),
            )
            missing_endpoints = "; ".join(sorted({f["message"] for f in api_mismatches}))
            be_fw = "javascript" if be_target.endswith((".js", ".mjs", ".cjs")) else "python"
            fixed_be = await ai_debugger.debug_code_with_ai(
                code=backend_files[be_target],
                filename=be_target,
                error_message=f"Add missing backend API routes required by frontend: {missing_endpoints}",
                framework=be_fw,
            )
            if fixed_be and fixed_be != backend_files[be_target]:
                backend_files[be_target] = fixed_be
                be_modified = True
                audit_report["backend_healed_fixes"].append({"file": be_target, "fix": f"AI added missing API routes: {missing_endpoints[:120]}"})

        if be_modified and backend_files:
            be_ok, be_log, backend_files = await self.verify_backend_build(backend_files, stack_key=stack_key, max_attempts=2)
            audit_report["backend_build_verified"] = be_ok
            audit_report["backend_build_log"] = be_log[:1000]

        if fe_modified and react_files:
            fe_fw = (
                "vue" if stack_key.lower().startswith("vue-")
                else "angular" if stack_key.lower().startswith("angular-")
                else "nextjs" if "next" in stack_key.lower()
                else "react"
            )
            success, build_log, react_files = await self.verify_frontend_build(react_files, max_attempts=2, framework=fe_fw, asset_files=asset_files)
            audit_report["build_verified"] = success
            audit_report["build_log"] = build_log[:1000]

        if fe_issue_files or api_mismatches:
            runtime_findings = self.audit_fullstack_runtime_and_assets(backend_files, react_files, stack_key, asset_paths=set(asset_files or {}))

        audit_report["runtime_findings"] = runtime_findings
        for finding in runtime_findings:
            agent_memory.record_validation(f"{finding.get('category', '')}: {finding.get('message', '')}", "framework_audit")
        has_critical = any(f.get("severity") == "critical" for f in runtime_findings)
        audit_report["passed"] = bool(
            (not backend_files or audit_report["backend_build_verified"])
            and (not react_files or audit_report["build_verified"])
            and not has_critical
        )

        return backend_files, react_files, audit_report

    def audit_fullstack_runtime_and_assets(
        self,
        backend_files: Dict[str, str],
        react_files: Dict[str, str],
        stack_key: str = "react-fastapi",
        asset_paths: Optional[set[str]] = None,
    ) -> List[Dict[str, str]]:
        """
        Deterministic multi-angle audit across frontend + backend:
        1. Broken/missing local image paths in JSX/TSX/CSS/HTML
        2. Dead internal <Link to> / navigate() routes vs declared <Route path>
        3. Frontend /api/... calls vs declared backend routes
        4. Live-preview compatibility (unbalanced braces/parens, missing App default export)
        """
        findings: List[Dict[str, str]] = []
        from app.services.generated_api_contract import (
            backend_dependency_issues, backend_security_issues, reconcile_model_imports,
        )
        _, import_fixes, import_issues = reconcile_model_imports(backend_files)
        findings.extend({"severity": "critical", "category": "backend_import", "file": f["file"],
                         "message": f.get("message") or f["fix"]} for f in [*import_fixes, *import_issues])
        findings.extend({"severity": "critical", "category": "backend_contract", **f}
                        for f in [*backend_dependency_issues(backend_files), *backend_security_issues(backend_files)]
                        if backend_files)
        if not react_files:
            return findings

        findings.extend(frontend_regression_findings(react_files))
        for finding in findings:
            agent_memory.record_validation(finding["message"], "frontend_contract_audit")

        norm_fe_paths = {p.replace("\\", "/").lstrip("./").lstrip("/"): p for p in react_files}
        norm_fe_paths.update({p: p for p in (asset_paths or set())})
        norm_fe_basenames = {os.path.basename(p).lower() for p in norm_fe_paths}

        declared_routes: set[str] = {"/"}
        linked_routes: List[Tuple[str, str]] = []
        called_api_paths: List[Tuple[str, str]] = []

        route_decl_re = re.compile(r"""<Route\b[^>]*\bpath\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
        link_to_re = re.compile(r"""<(?:Link|NavLink)\b[^>]*\bto\s*=\s*["'](/[^"'?#]*)["']""", re.IGNORECASE)
        img_local_re = re.compile(r"""<img\b[^>]*?\bsrc\s*=\s*["'](/[^"'\s>]+|\./[^"'\s>]+)["']""", re.IGNORECASE)
        api_call_re = re.compile(r"""(?:fetch|axios\.(?:get|post|put|patch|delete)|api\.(?:get|post|put|patch|delete))\(\s*["'`](/api/[^"'`?$\s]+)["'`]""", re.IGNORECASE)

        for fpath, code in react_files.items():
            ext = os.path.splitext(fpath)[1].lower()
            if ext not in (".tsx", ".jsx", ".ts", ".js", ".html", ".css"):
                continue

            for m in route_decl_re.finditer(code):
                declared_routes.add("/" + m.group(1).strip().lstrip("/").rstrip("/") or "/")

            for m in link_to_re.finditer(code):
                target = "/" + m.group(1).strip().lstrip("/").rstrip("/")
                linked_routes.append((fpath, target or "/"))

            for m in api_call_re.finditer(code):
                called_api_paths.append((fpath, m.group(1).strip()))

            for m in img_local_re.finditer(code):
                raw_src = m.group(1).strip()
                if raw_src.startswith("/api/"):
                    continue
                clean_src = raw_src.lstrip("./").lstrip("/")
                if not clean_src:
                    continue
                candidates = {
                    clean_src,
                    f"public/{clean_src}",
                    f"src/{clean_src}",
                    f"frontend/public/{clean_src}",
                    f"frontend/src/{clean_src}",
                }
                if not any(c in norm_fe_paths for c in candidates) and os.path.basename(clean_src).lower() not in norm_fe_basenames:
                    findings.append({
                        "severity": "warning",
                        "category": "missing_asset",
                        "file": fpath,
                        "message": f"Image reference '{raw_src}' has no matching local asset file in the project.",
                    })

            if ext in (".tsx", ".jsx"):
                if "</script>" in code.lower():
                    findings.append({
                        "severity": "critical",
                        "category": "preview_compat",
                        "file": fpath,
                        "message": "File contains literal '</script>' which can break inline preview compilation.",
                    })
                if os.path.basename(fpath).lower() in ("app.tsx", "app.jsx") and "export default" not in code and "export const App" not in code and "export function App" not in code:
                    findings.append({
                        "severity": "critical",
                        "category": "jsx_syntax",
                        "file": fpath,
                        "message": "Root App component is missing an App export (`export default` or `export const App`).",
                    })
                # Check basic bracket balance outside strings/comments is non-trivial, so flag severe mismatches
                if abs(code.count("{") - code.count("}")) > 2 or abs(code.count("(") - code.count(")")) > 2:
                    findings.append({
                        "severity": "critical",
                        "category": "jsx_syntax",
                        "file": fpath,
                        "message": f"Unbalanced braces or parentheses detected ({{={code.count('{')}/{code.count('}')}, (={code.count('(')}/{code.count(')')}).",
                    })

        # Check dead internal <Link to="/...">
        if len(declared_routes) > 1:
            for fpath, route_target in linked_routes:
                norm_target = route_target.rstrip("/") or "/"
                if norm_target not in declared_routes and not any(r.endswith("/*") and norm_target.startswith(r[:-1]) for r in declared_routes):
                    findings.append({
                        "severity": "warning",
                        "category": "dead_route",
                        "file": fpath,
                        "message": f"Navigation link '{route_target}' does not match any declared <Route path>.",
                    })

        # Check frontend /api/... calls against backend routes
        if backend_files and called_api_paths:
            from app.services.generated_api_contract import fastapi_routes
            contract_paths = {path for method, path in fastapi_routes(backend_files)}
            for fpath, api_path in called_api_paths:
                if api_path.rstrip("/") not in contract_paths:
                    findings.append({
                        "severity": "critical",
                        "category": "api_mismatch",
                        "file": fpath,
                        "message": f"Frontend calls '{api_path}' which was not found in generated backend routes.",
                    })

        # Check that React templates include motion/animations
        has_animations = any(
            ("@keyframes" in code or "motion." in code or "animate-" in code or "transition-" in code)
            for p, code in react_files.items()
            if p.endswith((".tsx", ".jsx", ".css", ".scss"))
        )
        if not has_animations:
            app_entry = next((p for p in react_files if os.path.basename(p).lower() in ("app.tsx", "app.jsx", "home.tsx", "home.jsx")), next(iter(react_files)))
            findings.append({
                "severity": "warning",
                "category": "missing_animations",
                "file": app_entry,
                "message": "Template lacks entrance/hover animations. Add smooth fade-up entrance animations and hover transitions.",
            })

        has_reduced_motion_support = any(
            "prefers-reduced-motion" in code.lower()
            for path, code in react_files.items()
            if path.endswith((".tsx", ".jsx", ".css", ".scss"))
        )
        if has_animations and not has_reduced_motion_support:
            style_entry = next(
                (path for path in react_files if path.endswith((".css", ".scss"))),
                next(
                    (path for path in react_files if path.endswith((".tsx", ".jsx"))),
                    next(iter(react_files)),
                ),
            )
            findings.append({
                "severity": "warning",
                "category": "missing_motion_accessibility",
                "file": style_entry,
                "message": "Animated template does not honor prefers-reduced-motion. Add a reduced-motion mode that disables nonessential motion and preserves immediate access to content.",
            })

        return findings


# Singleton instance
framework_auditor = FrameworkAuditor()
