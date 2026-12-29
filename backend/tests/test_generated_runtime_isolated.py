"""Opt-in integration tests: python -m unittest discover -s backend/tests -p test_generated_runtime_isolated.py.

Requires Docker and the image built from Dockerfile.generated-runtime. No saved projects are read or changed.
"""
import runpy
import ast
import subprocess
import tempfile
import unittest
from pathlib import Path

SERVICES = Path(__file__).resolve().parents[1] / "app" / "services"
Generator = runpy.run_path(str(SERVICES / "fullstack_scaffold.py"))["FullStackScaffoldGenerator"]
verify = runpy.run_path(str(SERVICES / "python_runtime_check.py"))["verify_python_health"]


class StaticMotionTests(unittest.TestCase):
    def test_motion_injection_and_javascript(self):
        tree = ast.parse((SERVICES / "site_compiler.py").read_text(encoding="utf-8-sig"))
        selected = [node for node in tree.body if
                    isinstance(node, ast.FunctionDef) and node.name == "inject_modern_motion_system"
                    or isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in {"MOTION_CSS", "MOTION_SCRIPT"} for t in node.targets)]
        namespace = {}
        exec(compile(ast.Module(body=selected, type_ignores=[]), "motion", "exec"), namespace)
        page = '<!doctype html><html><head></head><body><section><h1>Tea</h1></section></body></html>'
        rendered = namespace['inject_modern_motion_system'](page)
        self.assertEqual(rendered, namespace['inject_modern_motion_system'](rendered))
        self.assertIn('prefers-reduced-motion', rendered)
        self.assertIn('IntersectionObserver', rendered)
        script = namespace['MOTION_SCRIPT'].split('>', 1)[1].rsplit('</script>', 1)[0]
        with tempfile.TemporaryDirectory(prefix='studio-motion-') as directory:
            path = Path(directory) / 'motion.js'
            path.write_text(script, encoding='utf-8')
            result = subprocess.run(['node', '--check', str(path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


class GeneratedRuntimeTests(unittest.TestCase):
    def fullstack(self):
        return Generator().generate_fastapi_scaffold(
            stack_key="react-fastapi-postgresql", project_name="isolated-test",
            db_tables=[], api_routes=[], auth_required=True, stripe_needed=True,
            env_vars=[], page_names=[],
        )

    def test_fullstack_startup(self):
        passed, log = verify(self.fullstack())
        self.assertTrue(passed, log)

    def test_health_accepts_only_canonical_slash_redirect(self):
        files = {"backend/app/main.py": 'from fastapi import FastAPI\napp=FastAPI()\n@app.get("/api/health/")\ndef health(): return {"status":"ok"}\n'}
        passed, log = verify(files)
        self.assertTrue(passed, log)

    def test_unrelated_redirect_does_not_verify_health(self):
        files = {"backend/app/main.py": 'from fastapi import FastAPI\nfrom starlette.responses import RedirectResponse\napp=FastAPI()\n@app.get("/api/health")\ndef health(): return RedirectResponse("/login")\n@app.get("/login")\ndef login(): return {}\n'}
        passed, log = verify(files)
        self.assertFalse(passed)
        self.assertIn("Health returned 307", log)

    def test_auth_and_payment_validation(self):
        script = '''
import os, json
from fastapi.testclient import TestClient
from app.main import app
os.environ['CATALOG_JSON'] = json.dumps([{'id':'tea','name':'Tea','unit_amount':1200,'currency':'USD'}])
with TestClient(app) as c:
    r = c.post('/api/auth/register', json={'email':'tester@example.com','password':'Valid-test-123!','full_name':'Tester'})
    assert r.status_code == 200, r.text
    token = r.json()['access_token']
    assert c.get('/api/auth/me', headers={'Authorization':'Bearer '+token}).status_code == 200
    assert c.post('/api/auth/login', json={'email':'tester@example.com','password':'wrong'}).status_code == 401
    assert c.post('/api/auth/login', json={'email':'tester@example.com','password':'Valid-test-123!'}).status_code == 200
    assert c.get('/api/payment/catalog').json()['items'][0]['price'] == 12
    assert c.post('/api/payment/create-checkout-session', json={'amount':0.01,'items':[]}).status_code == 422
    assert c.post('/api/payment/create-checkout-session', json={'items':[{'product_id':'unknown','quantity':1}]}).status_code == 422
    assert c.post('/api/payment/webhook', json={'type':'checkout.session.completed'}).status_code != 200
    # Provider boundary is stubbed: no network or charge. Database/API behavior is real.
    import stripe
    from types import SimpleNamespace
    captured = {}
    def create_session(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(id='cs_test_one', url='https://checkout.stripe.com/test')
    stripe.checkout.Session.create = create_session
    os.environ['STRIPE_SECRET_KEY'] = 'sk_test_fixture'
    checkout = c.post('/api/payment/create-checkout-session', json={'amount':0.01,'items':[{'product_id':'tea','quantity':2,'unit_amount':0.01}]})
    assert checkout.status_code == 200, checkout.text
    assert checkout.json()['amount'] == 24
    assert captured['line_items'][0]['price_data']['unit_amount'] == 1200
    order_id = checkout.json()['order_id']
    stripe.checkout.Session.retrieve = lambda payment_id: SimpleNamespace(id='cs_test_one', payment_status='paid', metadata={'order_number':order_id}, amount_total=2400, currency='usd')
    verified = c.post('/api/payment/verify', json={'order_id':order_id,'payment_id':'cs_test_one','signature':'','provider':'stripe'})
    assert verified.status_code == 200 and verified.json()['valid'], verified.text
print('HEALTH_OK')
'''
        passed, log = verify(self.fullstack(), probe_script=script)
        self.assertTrue(passed, log)

    def test_hybrid_startup_and_unconfigured_newsletter(self):
        files = Generator().generate_hybrid_serverless(project_name="isolated-test", env_vars=[])
        passed, log = verify(files, probe_script='''
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as c:
    assert c.get('/api/health').status_code == 200
    response = c.post('/api/newsletter', json={'email':'tester@example.com'})
    assert response.status_code == 503, response.text
print('HEALTH_OK')
''')
        self.assertTrue(passed, log)

    def test_invalid_backend_is_rejected(self):
        passed, _ = verify({'backend/app/__init__.py':'', 'backend/app/main.py':'raise RuntimeError("bad generated app")'})
        self.assertFalse(passed)


if __name__ == '__main__':
    unittest.main()
