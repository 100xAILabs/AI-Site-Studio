# Company website generation

The generator distinguishes a saved project from verified source. It does not certify a production deployment from a successful model response.

## Architecture

Approved brief and pages → capability analysis → frontend/backend generation → source repair → isolated framework build and backend health checks → normalized ZIP and local-reference checks → saved project and verification report.

- The approved brief reaches frontend and backend generation without the old fixed-prefix truncation. Planned sections remain part of the frontend request.
- Contact forms retain a delivery backend after planning. Selecting a frontend framework does not discard payment requirements.
- A failed Vue or Angular response without an application stops generation instead of exporting a Dockerfile-only website. A deterministic fallback for these frameworks is not provided.
- Frontend and backend checkout instructions use `/api/payment/create-checkout-session`. Literal FastAPI router mounts are inspected without executing generated code; a matching route suffix alone is insufficient.
- Uploaded framework images are staged and exported under `frontend/public/`. The isolated build receives the same binary assets.
- CSS extraction rebases local URLs and preserves stylesheet order and media attributes. Classic scripts remain separate; module scripts stay inline to preserve their relative import base and execution mode.
- ZIP creation rejects unsafe paths and conflicting duplicate entries. Identical duplicate files are written once. Frontend-owned files supersede compose scaffold defaults before verification.

## Verification state

`test_audit.release_status` is `verified` only when source checks pass with no blocking validation warnings. Otherwise it is `needs_attention`. Its scope is source and available build checks, not deployment acceptance.

The downloadable `studio-plan.json`, completion event, saved template changelog, Launch Hub, and floating build widget expose this distinction. The saved changelog also contains the final archive's SHA-256 fingerprint. Legacy projects without a report display as unverified. A build with recoverable output can be saved with `needs_attention` and iterated again.

Failed or unverified generation reservations are refunded through the existing credit ledger. Refunds with the same build ID are idempotent within the account transaction. PostgreSQL row locking serializes concurrent refund attempts; regression coverage exercises sequential retries using SQLite.

Raw/edited classification and selling eligibility remain separate from source verification. This change does not impose a new review gate on selling generated projects.

## Generated company forms

The default FastAPI scaffold stores contact/lead submissions and newsletter subscribers in its configured SQLAlchemy database. `/api/contact` and `/api/leads` share the same ingestion handler. Newsletter addresses are normalized and deduplicated with a database uniqueness constraint.

Storage completes before optional email delivery. Unavailable email delivery does not discard a saved inquiry, and the response says that the inquiry was saved rather than falsely promising that email was delivered. Caller-provided forwarded headers are not used as the rate-limit identity. Email HTML escapes visitor-controlled content.

These guarantees apply to the deterministic scaffold. Model-generated replacements still require the final tests. Hybrid email-only sites require a configured delivery provider and do not acquire the full-stack database merely by being classified as hybrid.

## Company deployment acceptance

Before a specific website is launched:

1. Confirm all approved pages, copy, assets, mobile navigation, forms, and accessibility behavior in a real browser at desktop and mobile widths.
2. Configure its production database and durable storage/backups, mail provider and notification recipient, CORS origins, and applicable payment credentials.
3. Verify real form delivery and any payment sandbox flow on the deployed origin. Configure trusted proxy handling and deployment-level abuse protection; the scaffold's in-memory limiter is per worker.
4. Supply the real website origin for sitemap generation. Without it, the generator omits the sitemap and its robots reference instead of inventing `example.com` URLs.
5. Rerun verification after editing or changing deployment configuration. Do not treat an older report as certification of changed files.

## Validation performed

Offline regression coverage includes auditor repairs, incomplete framework responses, company-form classification, payment capability preservation, mounted API paths, ZIP collisions/traversal, CSS references and cascade, script separation, environment separation, readable colors, binary asset staging, credit-refund retries, and contact/subscriber persistence across a database restart with email unavailable. Existing generation, payment scaffold, retail, architecture, and token tests are included in the broader suite.

The frontend production build was also run. No live model generation, real mail dispatch, payment capture, company-domain deployment, or full browser acceptance of a newly generated site was performed during this change.
