# Generation verification — 11 December 2026

Existing generated websites were not edited. New fixtures were generated in memory and executed in disposable containers without network access or platform credentials.

## Results

- 25 existing scaffold assertions passed using direct loading of the scaffold module, bypassing unrelated platform import/DB fixtures. This is not a pass of the whole backend suite.
- Five isolated regression tests passed: static motion injection/idempotence/JavaScript syntax; FastAPI startup and health; registration/login/profile plus payment validation; hybrid startup and newsletter configuration failure; rejection of a broken backend.
- The checkout test submits a fake client price, checks the server catalog price, creates an order, and verifies payment against a stubbed Stripe response. API and SQLite operations are real; provider responses are simulated. No money is moved.
- A fresh React scaffold containing Home, Contact, and Checkout passed `tsc && vite build` in an offline Docker container. Dependency installation occurred separately with only the deterministic package manifest.
- Source syntax checks and `git diff --check` passed.

## Release behavior

Required backend failures stop generation. Final repaired source is rechecked before packaging. Missing pages/assets/anchors, backend startup failures, frontend build failures, and critical framework findings prevent publication. The backend probe invokes the generated application's lifespan and `/api/health` in an isolated container; it does not replace full business-flow testing.

Build the runtime image on each Docker host used by the application:

```powershell
docker build -f backend/Dockerfile.generated-runtime -t site-studio-python-runtime:latest backend
```

`STUDIO_PYTHON_RUNTIME_IMAGE` can select a separately provisioned dependency-only image. Additional generated dependencies must be provisioned in that image; missing dependencies fail validation rather than silently passing. Do not put application source, secrets, or Docker access inside this image.

Generated stores require a server-owned `CATALOG_JSON` array (id, name, integer unit_amount in minor currency units, currency). Payment and email provider keys must be configured by the owner. Hybrid newsletter subscription uses BREVO_API_KEY and BREVO_NEWSLETTER_LIST_ID. Unconfigured delivery/subscription returns an error rather than a fake success.

## Still awaiting live verification

The user will supply names of newly generated static and full-stack projects. The authenticated prompt-to-generation-to-preview flow, browser interaction/animation checks, external provider sandbox checkout, and deployment remain unverified. Passing scaffold tests does not guarantee arbitrary AI output or every supported framework works.

Run isolated regressions with Docker SDK installed and the runtime image available:

```powershell
python -m unittest discover -s backend/tests -p test_generated_runtime_isolated.py
```
