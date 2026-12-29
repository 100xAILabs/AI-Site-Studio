"""Prevent failed, skipped, or stale build results from releasing a project."""
import pytest
from app.services.build_verification import require_verified_framework_build


GOOD = dict(passed=True, final_frontend_build_verified=True,
            final_backend_build_verified=True, backend_runtime_verified=True)


@pytest.mark.parametrize("field", list(GOOD))
@pytest.mark.parametrize("value", [False, None, "true"])
def test_release_rejects_unverified_checks(field, value):
    audit = {**GOOD, field: value, "framework_audit": {"passed": True}}
    with pytest.raises(RuntimeError, match="No project was published"):
        require_verified_framework_build(audit, has_frontend=True, has_backend=True)


def test_release_accepts_verified_fullstack():
    require_verified_framework_build(GOOD, has_frontend=True, has_backend=True)


def test_release_rejects_absent_builds_even_if_old_audit_passed():
    with pytest.raises(RuntimeError, match="frontend"):
        require_verified_framework_build({"passed": True}, has_frontend=True, has_backend=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("stale", [False, True])
async def test_zero_exit_without_new_artifact_is_not_a_build(monkeypatch, stale):
    from types import SimpleNamespace
    from app.services.framework_auditor import framework_auditor
    from app.services.studio_runtime import studio_runtime
    monkeypatch.setattr(studio_runtime, "run_project_build_sync",
                        lambda *a, **kw: SimpleNamespace(exit_code=0, logs="ok"))
    files = {"frontend/package.json": '{"scripts":{"build":"vite build"}}'}
    if stale:
        files["frontend/dist/index.html"] = "<html>old build</html>"
    ok, log, _ = await framework_auditor.verify_frontend_build(files, allow_repair=False)
    assert not ok
    assert "without producing dist/index.html" in log


@pytest.mark.asyncio
async def test_custom_vite_output_is_retrieved_and_checked(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    from app.services.framework_auditor import framework_auditor
    from app.services.studio_runtime import studio_runtime
    def build(root, **kw):
        assert kw["output_dir"] == "site-build"
        output = Path(root) / kw["output_dir"]
        output.mkdir()
        (output / "index.html").write_text("<html>new build</html>")
        return SimpleNamespace(exit_code=0, logs="built")
    monkeypatch.setattr(studio_runtime, "run_project_build_sync", build)
    ok, _, _ = await framework_auditor.verify_frontend_build({
        "frontend/package.json": '{"scripts":{"build":"vite build --outDir site-build"}}',
    }, allow_repair=False)
    assert ok


@pytest.mark.asyncio
@pytest.mark.parametrize("repair_succeeds", [False, True])
async def test_backend_generation_retries_missing_schema_exports(monkeypatch, repair_succeeds):
    import importlib
    from unittest.mock import AsyncMock
    module = importlib.import_module("app.services.backend_generator")
    monkeypatch.setattr(module, "_HAS_SCAFFOLD", False)
    bad = [("backend/app/main.py", "from app.schemas import MissingResponse\n"),
           ("backend/app/schemas.py", "class Existing: pass\n"),
           ("backend/requirements.txt", "fastapi\n")]
    good = [("backend/app/schemas.py", "class Existing: pass\nclass MissingResponse: pass\n")]
    generate = AsyncMock(side_effect=[bad, good] if repair_succeeds else [bad, bad, bad])
    monkeypatch.setattr(module.backend_generator, "_generate_files_for_backend", generate)
    if repair_succeeds:
        files = await module.backend_generator.generate_all_files({}, "react-fastapi-postgresql", "Task app")
        assert "MissingResponse" in files["backend/app/schemas.py"]
        assert generate.await_count == 2
    else:
        with pytest.raises(RuntimeError, match="unresolved imports"):
            await module.backend_generator.generate_all_files({}, "react-fastapi-postgresql", "Task app")
        assert generate.await_count == 3
    assert "app.schemas does not export MissingResponse" in generate.await_args_list[1].args[2]


def test_dependency_healing_preserves_extra_runtime_packages():
    from app.services.framework_auditor import framework_auditor
    files, _ = framework_auditor.heal_fastapi_backend({
        "backend/requirements.txt": "aiosqlite>=0.20\nresend>=2\nPyJWT>=2\n",
        "backend/app/schemas.py": "from pydantic import BaseModel, EmailStr\n",
    })
    requirements = files["backend/requirements.txt"]
    assert "resend>=2" in requirements and "PyJWT>=2" in requirements
    assert "email-validator" in requirements and "aiosqlite" in requirements


def test_debugger_includes_package_json_on_dependency_errors(tmp_path):
    from app.services.debugger_service import ai_debugger

    (tmp_path / "package.json").write_text('{"dependencies":{"react":"^18.2.0"}}', encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "App.tsx").write_text("export default function App() { return null; }\n", encoding="utf-8")

    files = ai_debugger.extract_failing_files_from_error(
        str(tmp_path),
        "npm ERR! code ERESOLVE\nCannot find package 'lucide-react'",
        framework="react",
    )
    assert any(p.replace("\\", "/").endswith("/package.json") for p in files)


@pytest.mark.asyncio
async def test_debugger_refuses_exit_zero_without_artifact_and_reinstalls_on_pkg_change(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    import app.services.debugger_service as dbg_mod
    from app.services.studio_runtime import studio_runtime

    pkg = tmp_path / "package.json"
    pkg.write_text('{"scripts":{"build":"vite build"},"dependencies":{"react":"^18.2.0"}}', encoding="utf-8")
    src = tmp_path / "src"
    src.mkdir()
    app_file = src / "App.tsx"
    app_file.write_text("export default function App() { return null; }\n", encoding="utf-8")

    calls = []

    def fake_build(root, **kw):
        calls.append(kw.get("output_dir"))
        # Exit 0 WITHOUT producing dist/index.html -> must NOT be accepted as verified.
        return SimpleNamespace(exit_code=0, logs="done")

    monkeypatch.setattr(studio_runtime, "run_project_build_sync", fake_build)
    monkeypatch.setattr(
        dbg_mod.ai_debugger,
        "debug_code_with_ai",
        AsyncMock(return_value='{"scripts":{"build":"vite build"},"dependencies":{"react":"^18.2.0","lucide-react":"^0.330.0"}}'),
    )
    ok, log, _ = await dbg_mod.ai_debugger.debug_project_build(
        project_root=str(tmp_path),
        build_cmd=["npm", "run", "build"],
        initial_error_log="npm ERR! code ERESOLVE",
        max_attempts=1,
        framework="react",
        output_dir="dist",
        output_marker="index.html",
    )
    assert ok is False
    assert "without producing required artifact dist/index.html" in log
    assert calls == ["dist"]


def test_release_audit_pins_common_packages_and_aligns_react_types():
    import json
    from app.services.release_audit_agent import release_audit_agent

    r18_files = {
        "frontend/package.json": json.dumps({"dependencies": {"react": "^18.2.0"}, "scripts": {"build": "tsc --noEmit && vite build"}}),
        "frontend/src/App.tsx": "import { create } from 'zustand';\nimport { BarChart } from 'recharts';\nexport default function App() { return null; }\n",
    }
    release_audit_agent._audit_and_fix_package_json(r18_files)
    pkg18 = json.loads(r18_files["frontend/package.json"])
    assert pkg18["dependencies"]["zustand"] != "latest"
    assert pkg18["dependencies"]["recharts"] != "latest"
    assert pkg18["devDependencies"]["@types/react"].startswith("^18.")

    r19_files = {
        "frontend/package.json": json.dumps({"dependencies": {"react": "^19.0.0"}, "scripts": {"build": "tsc --noEmit && vite build"}}),
        "frontend/src/App.tsx": "export default function App() { return null; }\n",
    }
    release_audit_agent._audit_and_fix_package_json(r19_files)
    pkg19 = json.loads(r19_files["frontend/package.json"])
    assert pkg19["devDependencies"]["@types/react"].startswith("^19.")


def test_node_backend_can_pass_without_fake_runtime_flag_while_python_requires_probe():
    node_audit = {
        "passed": True,
        "final_frontend_build_verified": True,
        "final_backend_build_verified": True,
        "backend_runtime_verified": None,
    }
    require_verified_framework_build(node_audit, has_frontend=True, has_backend=True, require_runtime_probe=False)
    with pytest.raises(RuntimeError, match="backend startup and health probe"):
        require_verified_framework_build(node_audit, has_frontend=True, has_backend=True, require_runtime_probe=True)
    with pytest.raises(RuntimeError, match="final backend build"):
        require_verified_framework_build({**node_audit, "final_backend_build_verified": False}, has_frontend=True, has_backend=True, require_runtime_probe=False)
