import unittest
import importlib.util
from pathlib import Path

# Keep these pure validator tests runnable without the services package's eager
# database/provider imports (also useful when diagnosing a broken AI runtime).
spec = importlib.util.spec_from_file_location(
    "editor_planning", Path(__file__).parents[1] / "app/services/editor_planning.py"
)
planning = importlib.util.module_from_spec(spec)
spec.loader.exec_module(planning)
editor_source_dependencies = planning.editor_source_dependencies
validate_editor_plan = planning.validate_editor_plan


class EditorPlanningTests(unittest.TestCase):
    def setUp(self):
        self.files = {
            "site/index.html": '<link href="style.css"><script src="main.js"></script>',
            "other/index.html": "<h1>Other</h1>",
            "site/style.css": "h1 {color:red}",
            "site/main.js": "document.querySelector('h1')",
        }

    def validate(self, steps, **fields):
        return validate_editor_plan(
            {"summary": "Update the heading", "steps": steps, **fields},
            self.files, ["site/index.html"], ["site/style.css"],
            "current_page", "Update the heading",
        )

    def step(self, file="site/index.html", **fields):
        return {"file": file, "action": "edit", "description": "Update heading copy", **fields}

    def test_exact_paths_prevent_sibling_basename_edits(self):
        plan = self.validate([self.step(), self.step("other/index.html")], summary="Update both site/index.html and other/index.html")
        self.assertEqual([s["file"] for s in plan["steps"]], ["site/index.html"])
        self.assertNotIn("other/index.html", plan["summary"])

    def test_rejects_nonexistent_and_unsafe_paths(self):
        for name in ("missing.html", "../site/index.html", "/site/index.html", "C:/index.html"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.validate([self.step(name)])

    def test_rejects_malformed_steps_and_lists(self):
        for steps in (None, "edit heading", [], ["index.html"], [self.step(action="delete")], [self.step(description="")], [self.step(selectors="h1")]):
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                self.validate(steps)
        with self.assertRaises(ValueError):
            self.validate([self.step()], design_audit="Looks broken")

    def test_metadata_matches_actions_and_empty_audit_stays_empty(self):
        plan = self.validate([self.step()], target_pages=["missing.html"], shared_files=["made-up.css"], design_audit=[])
        self.assertEqual(plan["target_pages"], ["site/index.html"])
        self.assertEqual(plan["shared_files"], [])
        self.assertEqual(plan["design_audit"], [])

    def test_linked_script_is_valid_current_page_dependency(self):
        plan = self.validate([self.step("site/main.js")])
        self.assertEqual(plan["shared_files"], ["site/main.js"])

    def test_spa_import_graph_handles_cycles_and_excludes_navigation(self):
        files = {
            "frontend/index.html": '<script src="/src/main.jsx"></script><a href="other.html">Other</a>',
            "frontend/other.html": "Other",
            "frontend/src/main.jsx": "import App from './App';",
            "frontend/src/App.jsx": "import './main.jsx'; import './app.css';",
            "frontend/src/app.css": "h1 {color:red}",
        }
        deps = editor_source_dependencies(files, ["frontend/index.html"])
        self.assertEqual(deps, set(files) - {"frontend/other.html"})
        plan = validate_editor_plan(
            {"summary": "Update heading", "steps": [self.step("frontend/src/App.jsx")]},
            files, ["frontend/index.html"], [], "current_page", "Update heading",
        )
        self.assertEqual(plan["steps"][0]["file"], "frontend/src/App.jsx")

    def test_creation_requires_addition_request(self):
        with self.assertRaises(ValueError):
            self.validate([self.step("new.html", action="create")])
        plan = validate_editor_plan(
            {"summary": "Add FAQ", "steps": [self.step("faq.html", action="create")]},
            self.files, [], [], "all_pages", "Add an FAQ page",
        )
        self.assertEqual(plan["target_pages"], ["faq.html"])


if __name__ == "__main__":
    unittest.main()
