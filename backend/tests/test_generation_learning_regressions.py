"""Offline regression coverage; never modify generated projects or the real memory store."""
import ast
import asyncio
import io
import json
from pathlib import Path
import tarfile
import tempfile
import types
import shutil
import os
import unittest
from unittest.mock import MagicMock, patch

from app.services.agent_memory import AgentMemoryRegistry
from app.services.generation_learning import frontend_regression_findings, merge_frontend_scaffold
from app.services.python_runtime_check import verify_python_health


class GenerationLearningTests(unittest.TestCase):
    def test_observed_failure_survives_restart_without_private_logs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.json"
            registry = AgentMemoryRegistry(path)
            registry.record_validation("error TS2322: private resume text is not assignable to type", "frontend_build")
            reloaded = AgentMemoryRegistry(path)
            prompt = reloaded.get_learned_constraints_prompt(feature_name="website_frontend_generation")
            self.assertIn("Shared component prop contracts".upper(), prompt)
            self.assertNotIn("private resume text", path.read_text())
            self.assertEqual(next(x for x in reloaded.get_all_lessons() if x["mistake_trigger"] == "component_prop_contract")["occurrence_count"], 1)
            backend_prompt = reloaded.get_learned_constraints_prompt(feature_name="website_backend_generation")
            self.assertNotIn("SHARED COMPONENT PROP CONTRACTS", backend_prompt)
            self.assertIn("BACKEND STARTUP IMPORTS", backend_prompt)

    def test_generated_tailwind_config_replaces_scaffold_variant(self):
        merged = merge_frontend_scaffold(
            {"frontend/tailwind.config.js": "brown", "frontend/src/App.tsx": "app"},
            {"frontend/tailwind.config.ts": "blue"},
        )
        self.assertNotIn("frontend/tailwind.config.js", merged)
        self.assertEqual(merged["frontend/tailwind.config.ts"], "blue")
        self.assertEqual(merged["frontend/src/App.tsx"], "app")

    def test_nav_contract_is_detected_and_valid_contract_is_accepted(self):
        files = {
            "frontend/src/components/Navbar.tsx": "interface Props { links: Array<{ name: string; path: string }>; }",
            "frontend/src/components/Layout.tsx": "const navLinks = [{ label: 'Home', href: '/' }]; return <Navbar links={navLinks} />;",
        }
        self.assertEqual(frontend_regression_findings(files)[0]["category"], "component_prop_contract")
        files["frontend/src/components/Layout.tsx"] = files["frontend/src/components/Layout.tsx"].replace("label:", "name:").replace("href:", "path:")
        self.assertEqual(frontend_regression_findings(files), [])

    def test_scaffold_menu_adapts_to_generated_navbar(self):
        layout = "const navLinks = [{ label: 'Home', href: '/' }]; return <Navbar links={navLinks} />;"
        navbar = "interface Props { links: Array<{ name: string; path: string }>; }"
        merged = merge_frontend_scaffold(
            {"frontend/src/components/Layout.tsx": layout},
            {"frontend/src/components/Navbar.tsx": navbar},
        )
        self.assertEqual(frontend_regression_findings(merged), [])
        self.assertIn("name: 'Home'", merged["frontend/src/components/Layout.tsx"])
        self.assertIn("path: '/'", merged["frontend/src/components/Layout.tsx"])

    def test_probe_does_not_mount_over_staged_source(self):
        docker = MagicMock()
        client = docker.from_env.return_value
        container = client.containers.create.return_value
        container.wait.return_value = {"StatusCode": 0}
        container.logs.return_value = b"HEALTH_OK"
        with patch.dict("sys.modules", {"docker": docker}):
            ok, _ = verify_python_health({"backend/app/main.py": "app = None"})
        self.assertTrue(ok)
        self.assertNotIn("/workspace", client.containers.create.call_args.kwargs["tmpfs"])
        payload = container.put_archive.call_args.args[1]
        with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
            self.assertEqual(archive.getmember(".").uid, 1000)
            self.assertEqual(archive.extractfile("app/main.py").read(), b"app = None")
        container.remove.assert_called_once_with(force=True)

    def test_final_build_cannot_verify_a_repaired_temporary_copy(self):
        # Execute the real method without importing the API/database stack.
        source = Path(__file__).resolve().parents[1] / "app/services/framework_auditor.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "FrameworkAuditor")
        method = next(node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "verify_frontend_build")
        module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), method], type_ignores=[])
        ast.fix_missing_locations(module)
        runtime = MagicMock()
        runtime.run_project_build_sync.return_value = types.SimpleNamespace(exit_code=1, logs="error TS2322")
        debugger = MagicMock()
        healer = MagicMock()
        env = dict(tempfile=tempfile, Path=Path, shutil=shutil, asyncio=asyncio, os=os,
                   logger=MagicMock(), settings=types.SimpleNamespace(STUDIO_BUILD_TIMEOUT_SECONDS=10),
                   agent_memory=MagicMock(), ai_debugger=debugger)
        exec(compile(module, str(source), "exec"), env)
        files = {"frontend/package.json": '{"scripts":{"build":"tsc"}}', "frontend/src/Layout.tsx": "broken props"}
        with patch.dict("sys.modules", {
            "app.services.studio_runtime": types.SimpleNamespace(studio_runtime=runtime),
            "app.services.deployment_readiness_auditor": types.SimpleNamespace(deployment_readiness_auditor=healer),
        }):
            ok, _, returned = asyncio.run(env["verify_frontend_build"](None, files, allow_repair=False))
        self.assertFalse(ok)
        self.assertEqual(returned, files)
        debugger.debug_project_build.assert_not_called()
        healer.heal_pre_build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
