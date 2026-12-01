# SaaS Production-Readiness Testing Plan

> **Purpose:** A practical, end-to-end testing plan for a multi-agent SaaS product with user accounts, projects/workspaces, plans, subscriptions, payments, generated outputs, user deployments, and an admin area.
>
> **Example stack used in commands:** React + Vite frontend, FastAPI backend, PostgreSQL, background workers/queues, Vercel frontend hosting, Railway API/database hosting, and Razorpay for India-focused payments. Replace these with the services actually used by the project.
>
> **Important:** This document is a testing plan, not proof that the application has passed these tests. Record evidence for every test you execute. Never run destructive, high-volume, or intrusive security tests against production without an approved test window and safeguards.

---

## 1. What “production ready” means

A SaaS application is not production ready just because the homepage loads or a test payment succeeds. The complete customer journey and the operational systems behind it must work safely.

The system should prove that:

- A user can register, verify their account, sign in, recover access, and securely manage their profile.
- Each customer can access only their own workspaces, projects, files, deployment records, invoices, and payment information.
- Each plan grants exactly the intended features, limits, and usage allowances.
- Payments are verified by the backend, recorded once, reconciled, and reflected in subscription entitlements correctly.
- Duplicate, delayed, missing, and out-of-order payment events do not corrupt billing or grant incorrect access.
- Multi-agent jobs are observable, bounded, recoverable, secure, and produce valid outputs.
- User projects can be previewed and deployed without exposing the platform or other customers to unsafe generated code.
- Deployments, database migrations, backups, restores, and rollbacks are repeatable.
- Failures are visible through logs, metrics, alerts, and support workflows.
- The app is usable across supported browsers, devices, assistive technologies, and realistic network conditions.

## 2. Testing principles

1. **Test business rules, not just screens.** A green UI test does not prove a subscription or payment is correct.
2. **Test authorization on the server.** Hiding a button is not access control.
3. **Use a dedicated staging environment.** It should resemble production but use test payment credentials, synthetic users, and isolated data.
4. **Make tests repeatable.** Seed known data, reset it safely, and avoid depending on test execution order.
5. **Test failures deliberately.** Include timeouts, retries, queue crashes, database failures, provider outages, and deploy rollback.
6. **Test idempotency.** Retrying the same request or event must not charge, deploy, create, or fulfil something twice.
7. **Keep evidence.** Save test output, screenshots, traces, logs, request IDs, and the build/commit tested.
8. **Automate the repeatable checks.** Run fast tests on every pull request and broader suites before release.
9. **Do not confuse a provider sandbox with live-bank verification.** A sandbox validates your integration logic; it does not prove real settlement, mandates, or all live payment-method behaviours.
10. **Use risk-based priority.** Payment correctness, tenant isolation, authentication, data loss, and deployment isolation are release-blocking risks.

## 3. Test environments and test data

### 3.1 Required environments

| Environment | Purpose | Data and credentials |
|---|---|---|
| Local development | Fast unit and component testing | Local database, mocked external services, synthetic data |
| CI | Repeatable automated checks for each change | Ephemeral database/services; no production secrets |
| Staging | Full integration, payment sandbox, UAT, DAST, and performance testing | Production-like configuration; separate test-mode gateway credentials |
| Production | Real customer traffic | Live credentials; only safe smoke checks and monitored low-risk tests |

### 3.2 Environment separation checklist

- [ ] Production and staging use different database instances and credentials.
- [ ] Test and live payment keys, webhook secrets, and webhook endpoints are separate.
- [ ] Staging cannot send real emails, SMS, charges, or deployments to customer-owned destinations unless explicitly configured for testing.
- [ ] Production secrets are never copied into local machines, CI logs, issue trackers, or test fixtures.
- [ ] CORS, allowed hosts, callback URLs, cookie settings, and OAuth redirect URLs are correct per environment.
- [ ] Debug mode and verbose stack traces are disabled in production.
- [ ] Test data contains no real customer personal information or payment data.
- [ ] Staging data can be reset without touching production.
- [ ] Background workers and scheduled jobs cannot accidentally process production queues from staging.

### 3.3 Create a repeatable test dataset

Create seed fixtures for at least:

- `free_user`: free plan, no paid entitlement.
- `pro_user`: active paid plan.
- `extreme_user`: highest plan and configured limits.
- `past_due_user`: failed renewal or grace-period state.
- `cancelled_user`: cancelled subscription with a known end date.
- `expired_user`: expired entitlement.
- `admin_user`: restricted internal administrator.
- `tenant_a_user` and `tenant_b_user`: separate customer accounts used to test isolation.
- `large_project_user`: project with many generated files/assets to test limits.
- `blocked_user`: suspended account to test enforcement.

Use deterministic IDs and factories where possible. Keep test fixtures separate from production data.

---

## 4. Test levels and when to use them

| Test level | What it checks | When to run |
|---|---|---|
| Static analysis | Formatting, types, lint rules, unsafe patterns | Every pull request |
| Unit tests | One function, class, reducer, or service in isolation | Every pull request |
| Component tests | A UI component and its states/interactions | Every pull request |
| Integration tests | Multiple modules working together, including database and queues | Every pull request / nightly |
| API/contract tests | Request/response schemas, auth, status codes, compatibility | Every pull request |
| End-to-end (E2E) tests | Real user workflows through browser and backend | Every pull request for critical paths; full suite before release |
| Regression tests | Previously fixed defects stay fixed | Every pull request |
| Exploratory/manual tests | Unexpected UX and workflow issues | Each release candidate |
| Security tests | Auth, authorization, injection, secrets, dependencies, configuration | Every pull request + pre-release assessment |
| Performance tests | Latency, throughput, resource use, capacity | Before release and after major changes |
| Resilience/recovery tests | Behaviour during dependency, worker, and infrastructure failure | Before release; repeat periodically |
| Acceptance tests | Product requirements and real user expectations | Before release |

### 4.1 Test design methods

Use more than simple happy-path testing:

- **Equivalence partitioning:** Group inputs that should behave the same (valid email, invalid email, duplicate email).
- **Boundary-value analysis:** Test just below, at, and above plan limits, file-size limits, usage quotas, and text-length limits.
- **Decision-table testing:** Combine plan, subscription state, role, and resource ownership to verify permissions.
- **State-transition testing:** Test every valid and invalid subscription, payment, deployment, and agent-job transition.
- **Pairwise testing:** Cover combinations of browser, device, plan, role, and status without testing every possible combination.
- **Negative testing:** Deliberately send malformed, missing, expired, unauthorized, duplicated, or out-of-order inputs.
- **Property-based testing:** Generate many inputs to verify invariants such as “usage never exceeds the allowed balance without an explicit overage policy.”
- **Mutation testing:** Change code behaviour intentionally and confirm tests fail; this helps detect weak tests.
- **Fault injection:** Simulate slow services, dropped connections, process restarts, and queue/database failures.

---

## 5. Frontend and user-interface testing

### 5.1 Functional UI checks

- [ ] Every route loads directly, including refresh on nested routes.
- [ ] Navigation links, buttons, dialogs, dropdowns, tabs, forms, search, filters, and pagination work.
- [ ] Loading, empty, success, validation-error, server-error, and offline states are present.
- [ ] Forms prevent accidental duplicate submission.
- [ ] Validation messages explain how to correct invalid input.
- [ ] Destructive actions require an intentional confirmation and clearly describe the impact.
- [ ] Data refreshes correctly after create, update, delete, payment, and deployment actions.
- [ ] Browser back/forward navigation does not show stale or incorrect state.
- [ ] A user cannot see an optimistic “success” state before the server confirms a critical operation.
- [ ] Session expiry and permission changes are handled without exposing private data.

### 5.2 Visual and responsive testing

Test at minimum:

- Desktop: 1920×1080, 1440×900, and 1280×720.
- Tablet: around 768×1024.
- Mobile: around 390×844 and 360×800.
- Portrait and landscape where relevant.
- Light and dark themes, if both are supported.
- Long names, long email addresses, large numbers, empty lists, and large project names.
- Browser zoom at 200% and narrow viewport reflow.

Check for clipped content, horizontal overflow, overlapping dialogs, unreadable text, broken charts, inaccessible menus, and layout shifts.

### 5.3 Accessibility testing

Target **WCAG 2.2 AA** as the practical baseline unless a different legal or contractual requirement applies.

- [ ] All actions work using keyboard only.
- [ ] Focus is visible and follows a logical order.
- [ ] Dialogs trap focus appropriately and return focus when closed.
- [ ] Inputs have programmatic labels and understandable error associations.
- [ ] Images have meaningful alternative text or are correctly decorative.
- [ ] Colour is not the only way meaning is conveyed.
- [ ] Text contrast and non-text contrast are sufficient.
- [ ] Headings and landmarks form a logical page structure.
- [ ] Screen readers announce status changes, validation errors, and loading results.
- [ ] Motion can be reduced where applicable.
- [ ] Touch targets are usable on small screens.

**Methods/tools:** axe-core or axe DevTools, Lighthouse accessibility checks, browser accessibility tree, keyboard-only manual testing, and at least one screen-reader pass for critical workflows. Automated scanners do not prove full accessibility.

### 5.4 Frontend component and state tests

Test each reusable component in all relevant states: default, loading, disabled, invalid, empty, success, permission denied, and responsive layout. Use mocked API responses for isolated component tests, then confirm the same behaviour in E2E tests against staging.

---

## 6. Authentication, accounts, and session testing

### 6.1 Registration and verification

- [ ] Valid registration creates exactly one account.
- [ ] Duplicate email/username handling is correct and does not leak private account details.
- [ ] Invalid email, weak password, oversized input, and malformed input are rejected.
- [ ] Verification tokens are random, expire, and cannot be reused after success.
- [ ] Expired, invalid, and already-used verification links show safe messages.
- [ ] Resending verification is rate limited.
- [ ] Email links use the correct environment and trusted domain.

### 6.2 Sign-in and session

- [ ] Correct credentials succeed; incorrect credentials fail.
- [ ] Brute-force attempts are rate limited and monitored.
- [ ] Passwords are never stored or logged in plaintext.
- [ ] Cookies use appropriate `Secure`, `HttpOnly`, and `SameSite` attributes when cookie sessions are used.
- [ ] Session identifiers rotate after authentication and privilege changes.
- [ ] Logout invalidates the session server-side where applicable.
- [ ] Expired, revoked, malformed, and tampered tokens are rejected.
- [ ] Refresh-token rotation and reuse detection are tested if refresh tokens are used.
- [ ] Password changes and account recovery invalidate affected sessions according to policy.
- [ ] Multiple-device sessions behave according to the product's documented policy.

### 6.3 Password reset and account recovery

Test valid, expired, reused, malformed, and brute-forced reset tokens. Verify that a reset request does not reveal whether an email exists. Confirm that reset links cannot be redirected to an attacker-controlled domain.

### 6.4 OAuth/social login (if implemented)

Test state and nonce validation, redirect URI allowlists, cancelled consent, revoked access, account-linking conflicts, provider downtime, and attempts to sign in with a different provider identity using the same email.

---

## 7. Authorization, roles, and multi-tenant isolation

This is a **P0 release blocker** for a multi-user SaaS product.

### 7.1 Create an authorization matrix

Write down exactly which roles may perform which actions. Example:

| Resource/action | Anonymous | User/owner | Workspace member | Admin |
|---|---:|---:|---:|---:|
| View public marketing pages | Yes | Yes | Yes | Yes |
| View own projects | No | Yes | As granted | Support policy only |
| View another tenant's private project | No | No | No, unless explicitly shared | Audited support access only |
| Change own plan | No | Yes | Usually no | Controlled support action |
| Change another user's plan | No | No | No | Restricted and audited |
| View platform-wide customer records | No | No | No | Only with least privilege |
| Trigger deployment for own project | No | If entitled | If granted | Controlled support action |

Replace the example with the real product rules. Test both allowed and denied actions.

### 7.2 Tenant-isolation tests

Create Tenant A and Tenant B with separate users, projects, files, payment records, subscriptions, deployment IDs, and API tokens.

- [ ] Tenant A cannot read Tenant B's resources by changing an ID in the URL, query, request body, or GraphQL variables.
- [ ] Tenant A cannot update or delete Tenant B's data.
- [ ] Tenant A cannot download Tenant B's files through guessed or leaked storage URLs.
- [ ] Tenant A cannot access Tenant B's logs, generated outputs, prompts, deployment environment variables, or invoices.
- [ ] Search, exports, analytics, and background jobs are tenant-scoped.
- [ ] WebSocket events and notifications are sent only to authorized tenants.
- [ ] Cache keys include the correct tenant/user scope.
- [ ] Object storage paths and signed URLs enforce ownership and expiry.
- [ ] Database queries and worker messages retain tenant context.
- [ ] Admin/support access is limited, justified, time-bounded where possible, and audited.

Test with direct API requests, not just the UI. Include IDOR/BOLA attempts using valid IDs from the other test tenant.

### 7.3 Role and privilege tests

Try every privileged endpoint as anonymous, free user, paid user, workspace member, and admin. A frontend-only role check is insufficient. Test privilege escalation through modified role fields, mass assignment, stale JWT claims, and direct API calls.

---

## 8. API and backend testing

### 8.1 API contract and validation

For every endpoint, define method, path, authentication requirement, permission rule, request schema, response schema, error schema, pagination, and rate limit.

- [ ] Valid request returns the documented response and status code.
- [ ] Missing, invalid, extra, oversized, and wrong-type fields are handled safely.
- [ ] Unknown fields cannot set protected fields such as `user_id`, `tenant_id`, `role`, `price`, `plan`, `is_admin`, or payment status.
- [ ] Pagination handles empty pages, maximum page sizes, and invalid cursors.
- [ ] Sorting and filtering cannot inject SQL or leak cross-tenant records.
- [ ] API errors do not expose stack traces, SQL, secrets, or internal paths.
- [ ] Request IDs and correlation IDs are propagated into logs.
- [ ] API version changes are backward compatible or intentionally versioned.

### 8.2 Business-logic invariants

Write tests for rules that must always remain true. Examples:

- A payment cannot grant more than one entitlement for the same billing period.
- A user cannot exceed a plan limit unless an explicit upgrade/overage rule permits it.
- A deployment cannot be associated with another tenant's project.
- A cancelled or expired subscription cannot silently regain paid access.
- A webhook retry cannot create another invoice or another deployment.
- A failed agent job cannot be reported as completed.
- A project marked deleted cannot be deployed by a stale queued job.

### 8.3 Database testing

- [ ] Unique constraints prevent duplicate users, payment IDs, webhook event IDs, and idempotency records.
- [ ] Foreign keys and transaction boundaries protect related records.
- [ ] Concurrent updates cannot overspend credits or exceed quotas.
- [ ] Transactions roll back fully when one step fails.
- [ ] Database migrations work from the previous production schema.
- [ ] Migrations do not destroy or silently rewrite customer data.
- [ ] Indexes exist for high-volume lookups and tenant-scoped access paths.
- [ ] Connection pool exhaustion and database unavailability are handled cleanly.
- [ ] Time zones and billing-period boundaries are consistent.
- [ ] Soft delete, hard delete, and retention policies behave as documented.

### 8.4 Concurrency and race conditions

Run two or more simultaneous requests for the same resource:

- Two checkout requests for the same plan.
- Two requests spending the last available credit.
- Two jobs deploying the same project.
- Two users editing the same workspace settings.
- Duplicate webhook events arriving simultaneously.
- A cancellation and renewal event arriving close together.

Expected result: database constraints, locks, transactions, or idempotency logic preserve one valid final state.

---

## 9. Multi-agent and AI workflow testing

Treat the agent system as a production subsystem. Test the planner, specialist agents, tools, queues, state store, generated artifacts, and final output independently and together.

### 9.1 Agent orchestration and handoffs

- [ ] The planner creates a valid, bounded task plan.
- [ ] Every task has a clear input, output schema, owner agent, timeout, and completion condition.
- [ ] Agents receive only the context and files they are allowed to access.
- [ ] Handoffs preserve required context and do not accidentally include another user's data.
- [ ] The orchestrator rejects unknown agents, invalid tool names, malformed outputs, and unauthorized actions.
- [ ] A failed agent can be retried without duplicating side effects.
- [ ] Retry count, total duration, token/cost budget, and maximum steps are enforced.
- [ ] Cycles, endless delegation, and repeated tool calls are detected and stopped.
- [ ] Cancellation stops queued and running work where technically possible.
- [ ] A worker restart can resume or safely fail an interrupted workflow.
- [ ] Partial results are clearly labelled and are not presented as a complete build.
- [ ] Every run has a traceable run ID and per-agent status history.

### 9.2 Agent output and schema testing

For each agent, validate:

- Correct output schema and required fields.
- Correct file paths and allowed file types.
- No missing files, malformed JSON, invalid configuration, or broken references.
- No accidental overwrite of protected files.
- No unsafe shell commands or unapproved external network requests.
- No secrets, API keys, environment values, or private user information in generated output.
- No fabricated test result, deployment success, or payment status.
- Generated code passes formatting, type checking, build, and security checks before being marked ready.

Use schema validation at every agent boundary. Treat agent text as untrusted input until validated.

### 9.3 AI quality and evaluation tests

Build a fixed evaluation dataset of real product tasks, including:

- Simple valid request.
- Ambiguous request that should trigger clarification or safe assumptions.
- Complex multi-page or multi-step request.
- Contradictory requirements.
- Unsupported feature request.
- Very long input and context-window pressure.
- Invalid or incomplete reference files.
- Requests designed to confuse agents into ignoring project constraints.

Score outputs on correctness, completeness, consistency, build success, requirement coverage, latency, and cost. Compare new model prompts/versions against a known baseline before rollout. Keep a human review step for high-impact or customer-facing output until quality is demonstrated.

### 9.4 Prompt injection and tool security

Test prompt injection through user prompts, uploaded documents, web pages, code comments, package metadata, and generated files.

- [ ] Untrusted content cannot override system/developer policy or project security rules.
- [ ] An agent cannot reveal system prompts, secrets, environment variables, other tenants' content, or hidden internal data.
- [ ] Tools are allowlisted and have least-privilege credentials.
- [ ] Read-only agents cannot write, deploy, charge, refund, or delete resources.
- [ ] Destructive tools require explicit authorization and server-side permission checks.
- [ ] External URL fetching is protected against SSRF and private/internal IP access.
- [ ] Tool arguments are validated before execution.
- [ ] Agent-generated shell commands cannot escape the job sandbox.
- [ ] Logs redact secrets and personal data.

### 9.5 Cost, quota, and abuse controls

- [ ] Set a maximum agent-step count and wall-clock time per job.
- [ ] Enforce per-user and per-plan concurrency limits.
- [ ] Enforce token/model/API spend ceilings.
- [ ] Prevent repeated free-tier account creation from bypassing quotas as far as reasonably possible.
- [ ] Charge credits atomically and only according to documented product policy.
- [ ] Failed jobs refund or retain credits consistently with the published policy.
- [ ] Provider 429, timeout, and 5xx responses use bounded retry/backoff.
- [ ] A fallback model/provider does not silently change data handling or exceed the customer's budget.
- [ ] Alerts fire for unusual cost spikes and repeated failed jobs.

### 9.6 Generated website and code execution tests

If users generate, preview, edit, or deploy code:

- [ ] Preview runs in an isolated environment/container/site origin.
- [ ] One user's preview cannot read another user's files or environment variables.
- [ ] Generated code cannot access platform secrets or host filesystem paths.
- [ ] Server-side rendering/build steps have time, memory, CPU, disk, and network limits.
- [ ] Package install scripts and dependencies are controlled and scanned.
- [ ] Archive extraction blocks path traversal and oversized archive bombs.
- [ ] User-provided URLs and webhooks are checked for SSRF.
- [ ] Build output is checked for exposed `.env` files, secrets, source maps policy, and private files.
- [ ] Failed builds clean up temporary resources.
- [ ] Preview expiry and cleanup work.
- [ ] Deployment logs are tenant-scoped and do not reveal environment values.

---

## 10. Payments testing

Payment correctness is a **P0 release blocker**. The backend—not the browser—must determine whether a payment is valid and what entitlement it grants.

### 10.1 Payment architecture checks

- [ ] The backend creates the payment/order/session using the trusted plan and amount stored server-side.
- [ ] The frontend cannot alter the amount, currency, plan ID, user ID, or entitlement by editing request fields.
- [ ] Payment success is verified server-side using the provider's documented method.
- [ ] A browser redirect or success screen alone never grants paid access.
- [ ] Payment provider IDs are stored with unique constraints and linked to the correct user, tenant, order, and subscription.
- [ ] Secrets exist only in server-side secret storage/environment variables.
- [ ] Card data is handled by the payment provider's hosted/tokenized flow; do not store raw card numbers or CVV.
- [ ] Logs and analytics do not store full payment credentials or sensitive authentication data.

### 10.2 Checkout scenarios

Test each payment method actually enabled for the product, in the provider's test mode:

| Scenario | Expected result |
|---|---|
| Successful payment | One verified payment record and correct entitlement |
| Payment declined/failed | No paid entitlement; clear retry path |
| User closes checkout | No false success; pending state eventually reconciled |
| User refreshes success page | No duplicate payment or entitlement |
| Browser returns before webhook | UI shows pending/verifying, backend verifies status |
| Webhook arrives before browser redirect | Final state remains correct |
| Browser redirect arrives before webhook | Backend verification handles it safely |
| Amount/currency mismatch | Reject; alert; no entitlement |
| Wrong user/order mapping | Reject; no cross-account entitlement |
| Provider API timeout | Safe pending/retry/reconciliation flow; no blind duplicate charge |
| Repeated checkout click | Idempotency prevents unintended duplicate order/charge |
| Payment succeeds but DB write fails | Recover via webhook/reconciliation; do not lose the payment silently |
| Refund | Refund state and entitlement policy are applied correctly |

### 10.3 Webhook security and reliability

For Razorpay or another provider, follow that provider's current official webhook requirements.

- [ ] Accept HTTPS requests only.
- [ ] Verify the signature using the exact raw request body and the configured webhook secret.
- [ ] Reject invalid signatures before changing business records.
- [ ] Keep webhook secret separate from API key/secret.
- [ ] Persist the verified event durably before acknowledging it.
- [ ] Store provider event IDs and enforce deduplication with a unique constraint.
- [ ] Process events asynchronously when appropriate; keep the HTTP handler fast.
- [ ] Handle duplicate and concurrent deliveries.
- [ ] Handle out-of-order events without regressing a newer valid state.
- [ ] Record processing status, attempt count, error, and timestamps.
- [ ] Retry transient internal failures with bounded backoff.
- [ ] Provide a safe replay/reconciliation process for missed events.
- [ ] Alert on repeated failures, disabled endpoints, or a growing event backlog.
- [ ] Never trust an event's user ID or amount without matching it to the stored order/subscription.

**Webhook test cases:** valid signature; wrong secret; altered body; missing signature; malformed body; replayed event ID; two simultaneous copies; delayed event; out-of-order event; worker crash after persistence; database unavailable before persistence; database failure after persistence; unknown event type; oversized payload; secret rotation; replay after recovery.

### 10.4 Refunds, disputes, and reconciliation

- [ ] Full refund updates the payment record and customer history.
- [ ] Partial refund calculates the remaining paid amount correctly.
- [ ] Duplicate refund event does not refund twice.
- [ ] Refund failure remains visible and retryable under the provider's rules.
- [ ] Dispute/chargeback events update internal state and trigger the appropriate review/entitlement policy.
- [ ] Daily reconciliation compares provider transactions with internal orders, payments, refunds, and subscription records.
- [ ] Mismatches are placed in an exception queue and investigated; they are not silently ignored.

Do not assume a refund automatically cancels a subscription. Define and test the exact business policy.

---

## 11. Subscription, plans, entitlements, and usage testing

A subscription is a lifecycle, not a boolean `is_paid` field. Define the state machine used by the application and map provider events to it.

### 11.1 Subscription lifecycle test matrix

Test the states that apply to the chosen billing provider and product:

- New checkout / incomplete / pending.
- Trialing, if offered.
- Active.
- Renewal due.
- Renewal succeeded.
- Renewal failed / past due.
- Grace period, if offered.
- Paused, if offered.
- Cancellation scheduled for period end.
- Cancelled immediately.
- Halted or payment retries exhausted.
- Expired.
- Resumed/reactivated.
- Upgraded and downgraded.

For every transition, verify database state, user-visible status, next billing date, access rights, usage limits, email/notification, and audit log.

### 11.2 Plan and entitlement matrix

Create a single source of truth for plan features and limits. Test every plan against every protected feature.

| Feature/limit | Free | Pro | Extreme/Business |
|---|---|---|---|
| Project/site count | Defined limit | Defined limit | Defined limit |
| Agent runs/concurrency | Defined limit | Defined limit | Defined limit |
| Build/deployment count | Defined limit | Defined limit | Defined limit |
| Custom domain | Defined policy | Defined policy | Defined policy |
| Storage/bandwidth | Defined limit | Defined limit | Defined limit |
| Team members | Defined limit | Defined limit | Defined limit |
| Support level | Defined policy | Defined policy | Defined policy |

For each cell, test one below the limit, exactly at the limit, and one above the limit. Confirm the backend enforces the same rule as the UI.

### 11.3 Critical subscription scenarios

- [ ] User upgrades from Free to Pro and receives only Pro entitlements after verified payment/activation.
- [ ] User upgrades from Pro to a higher tier; price and timing follow the documented proration policy.
- [ ] User downgrades; current-period access and future limits follow the documented policy.
- [ ] User cancels; access ends at the correct time and renewal is stopped.
- [ ] User cancels and then resumes before the period ends, if supported.
- [ ] Renewal succeeds; the next billing period and invoice are recorded once.
- [ ] Renewal fails; retry/grace/past-due policy is applied correctly.
- [ ] Retry exhaustion blocks or limits paid access according to policy.
- [ ] Duplicate subscription webhooks do not extend the period twice.
- [ ] A late failure event cannot overwrite a later successful payment.
- [ ] A user cannot select a paid plan by modifying client-side state or API payloads.
- [ ] Concurrent plan changes do not leave contradictory subscriptions.
- [ ] Trial abuse and repeated trial eligibility are handled according to policy.

### 11.4 Usage metering and credits

- [ ] Usage increments only after the defined billable event.
- [ ] Retries do not double-charge usage.
- [ ] Failed/cancelled jobs follow the documented refund policy.
- [ ] Concurrent requests cannot spend the same credit twice.
- [ ] Usage resets at the correct billing boundary and time zone.
- [ ] Usage history and invoice totals reconcile.
- [ ] Limits cannot be bypassed through API, multiple tabs, parallel jobs, or stale client state.

### 11.5 Billing communications and records

Test invoices/receipts, tax fields where applicable, plan names, currency, period, billing address, payment status, refund status, downloadable invoice access, and email delivery. Verify customers can access only their own invoices. Obtain appropriate professional advice for applicable Indian tax, consumer, privacy, and payment requirements; technical tests do not establish legal compliance.

---

## 12. Deployment and hosting tests

If the SaaS deploys customer-generated websites, test both the platform deployment and each customer's deployment workflow.

### 12.1 Platform deployment tests

- [ ] A clean checkout of the release commit builds successfully.
- [ ] Required environment variables are documented and validated at startup.
- [ ] Missing/invalid secrets cause a clear startup failure, not insecure defaults.
- [ ] Frontend and backend point to the correct environment URLs.
- [ ] Health/readiness checks report the real service state.
- [ ] Database migration is compatible with the release and rollback plan.
- [ ] Static assets, API routes, CORS, cookies, and redirects work on the deployed domains.
- [ ] Background workers start and consume the intended queue.
- [ ] Scheduled jobs use the correct time zone and do not overlap unexpectedly.
- [ ] Logs and metrics are available after deployment.
- [ ] Previous known-good release can be restored.

### 12.2 Customer deployment workflow

Test a complete lifecycle:

1. User chooses an authorized project.
2. Backend validates ownership, plan entitlement, usage, and deployment configuration.
3. Build job is created exactly once.
4. Build runs with resource and time limits.
5. Build output is validated and stored safely.
6. Hosting provider receives the deployment request.
7. Deployment status is updated from trusted provider data.
8. User receives the correct preview/live URL.
9. Logs and deployment history are visible only to authorized users.
10. Redeploy, rollback, delete, and cleanup behave correctly.

Test success, invalid project, quota exceeded, missing environment variable, build error, provider API timeout, provider outage, deploy cancellation, duplicate deploy click, deploy worker crash, and rollback.

### 12.3 Domains and DNS (if supported)

- [ ] Domain ownership verification works.
- [ ] Invalid or already-used domains are rejected.
- [ ] One domain cannot be attached to two tenants without an explicit sharing rule.
- [ ] DNS instructions are correct for supported record types.
- [ ] Pending, verified, invalid, and removed states display correctly.
- [ ] TLS certificate provisioning and renewal are monitored.
- [ ] Expired, removed, or misconfigured domains fail safely.
- [ ] Domain takeover and dangling DNS scenarios are considered.
- [ ] Redirects, HTTPS enforcement, canonical host, and subdomain routing work.

### 12.4 Deployment security and isolation

- [ ] Deployment credentials are scoped to the intended project/account.
- [ ] A customer cannot deploy to another customer's hosting project.
- [ ] Build logs redact secrets.
- [ ] Environment variables are encrypted at rest and shown only when policy permits.
- [ ] User-controlled build input cannot execute on the platform host with unrestricted privileges.
- [ ] Network egress is restricted where needed.
- [ ] Deployment deletion revokes or removes associated resources and credentials.
- [ ] Temporary build files and containers are cleaned up after success and failure.

---

## 13. Security testing

Use a risk-based security program. A useful baseline is OWASP ASVS for web application verification and the OWASP API Security Top 10 for API-specific risks.

### 13.1 Common web/API vulnerability tests

- [ ] SQL/NoSQL injection.
- [ ] Cross-site scripting (stored, reflected, and DOM-based XSS).
- [ ] Cross-site request forgery where cookie-based authentication is used.
- [ ] Broken access control, IDOR/BOLA, and function-level authorization failures.
- [ ] Server-side request forgery (SSRF), especially URL fetch, preview, webhook, and import features.
- [ ] Server-side template injection and unsafe deserialization.
- [ ] Command injection and path traversal.
- [ ] Open redirects.
- [ ] CORS misconfiguration.
- [ ] Clickjacking and missing security headers.
- [ ] Weak password reset and account enumeration.
- [ ] Rate-limit bypass and resource exhaustion.
- [ ] Sensitive data exposure through errors, logs, URLs, analytics, caches, and exports.
- [ ] File upload type confusion, malware risk, oversized uploads, and archive bombs.
- [ ] Cache poisoning and cross-tenant cache leakage.
- [ ] Insecure direct object references in storage and deployment URLs.

### 13.2 Security configuration

- [ ] HTTPS enforced; HTTP redirects safely.
- [ ] HSTS configured after confirming all required subdomains support HTTPS.
- [ ] Appropriate Content Security Policy (CSP) is defined and tested.
- [ ] `X-Content-Type-Options`, frame protections, and referrer policy are set appropriately.
- [ ] Cookies have secure attributes.
- [ ] Production debug endpoints and API docs are restricted as intended.
- [ ] Admin routes require stronger access control and ideally MFA.
- [ ] CORS uses explicit trusted origins; no wildcard with credentials.
- [ ] Rate limits exist for sign-in, password reset, checkout, AI jobs, uploads, and sensitive operations.
- [ ] Sensitive operations are audited.

### 13.3 Dependency, code, and secret scanning

Run:

- SAST: Semgrep or an equivalent static analyzer.
- Dependency/SCA: npm audit or equivalent, `pip-audit`, Dependabot/Renovate, or equivalent.
- Secret scanning: Gitleaks or GitHub secret scanning.
- Container/IaC scanning: Trivy or the platform's security scanner.
- License review: identify dependencies with incompatible or disallowed licenses.

Check direct and transitive dependencies, lockfile changes, vulnerable versions, abandoned packages, and untrusted install scripts. Do not suppress a finding without recording the reason, owner, and expiry/review date.

### 13.4 Dynamic security testing

Run an OWASP ZAP baseline or equivalent DAST scan against staging. Follow up manually on significant findings. DAST cannot find every authorization or business-logic flaw, so test those directly with separate users and API requests.

**Never scan or exploit a third-party system or production service without explicit authorization.**

### 13.5 Security response tests

Test how the team responds to a leaked API key, compromised admin account, suspicious login burst, malicious upload, exposed deployment secret, and payment webhook outage. Verify the ability to revoke credentials, disable sessions, quarantine jobs, rotate secrets, and preserve useful audit evidence.

---

## 14. File upload, storage, and data lifecycle testing

- [ ] Enforce maximum file size, request size, and allowed content types on the server.
- [ ] Do not trust file extension or browser-provided MIME type alone.
- [ ] Generate safe object names; do not use untrusted paths directly.
- [ ] Test zero-byte, oversized, corrupt, duplicate, and maliciously named files.
- [ ] Test access to private files while signed out and as another tenant.
- [ ] Signed URLs expire and cannot be used outside the intended permission window.
- [ ] Upload interruption and retry do not create incorrect metadata or duplicate billing.
- [ ] Storage provider outage produces a recoverable failure.
- [ ] Deleted files are removed according to retention policy, including temporary copies where required.
- [ ] Backups do not unintentionally expose publicly accessible file links.
- [ ] Export and account deletion cover all relevant records and storage objects.

---

## 15. Email, notifications, and background jobs

### Email/notification tests

- [ ] Verification, password reset, payment confirmation, invoice, renewal failure, cancellation, deployment, and security emails are correct.
- [ ] Links use the correct domain and expire when applicable.
- [ ] Email templates escape user-provided values.
- [ ] A transient email provider failure is retried safely.
- [ ] Replayed events do not send duplicate critical emails unless intentionally designed.
- [ ] Users can manage optional notifications according to policy.
- [ ] Sensitive information is not included unnecessarily.

### Queue/worker tests

- [ ] Jobs are acknowledged only after durable handling.
- [ ] Retries are bounded and use backoff/jitter.
- [ ] Poison messages are quarantined/dead-lettered and visible.
- [ ] Worker crash/restart does not lose a job or duplicate a side effect.
- [ ] Job state accurately reports queued, running, succeeded, failed, cancelled, and timed out.
- [ ] Per-tenant fairness and concurrency limits are respected.
- [ ] Queue backlog, oldest-job age, and repeated failure rates are monitored.
- [ ] Scheduled jobs are idempotent and safe around daylight-saving/time-zone changes if relevant.

---

## 16. Performance, load, and scalability testing

Do performance tests in staging with production-like data shape and infrastructure. Do not send uncontrolled traffic to payment gateways, AI providers, or hosting providers.

### 16.1 Test types

| Test type | Goal | Method |
|---|---|---|
| Smoke load | Confirm scripts and service work under tiny load | A few virtual users or requests for a short duration |
| Baseline/load | Measure normal expected traffic | Ramp to expected concurrent users and hold steady |
| Stress | Find the point where latency/errors/resource use become unacceptable | Increase load gradually beyond expected peak |
| Spike | Check sudden traffic burst and recovery | Jump rapidly from low to high traffic, then reduce |
| Soak/endurance | Find leaks, resource drift, stuck jobs, and queue growth | Maintain realistic load for an extended period |
| Capacity/breakpoint | Estimate maximum safe throughput | Increase arrival rate until a defined limit is reached |
| Browser performance | Measure real user experience | Browser automation with realistic page interactions |

### 16.2 Prioritize these user journeys

- Landing page and pricing page.
- Sign-in and dashboard load.
- Project list and project editor load/save.
- Agent job creation and status polling/streaming.
- Build/preview/deployment creation.
- Subscription page and checkout initiation (use provider sandbox or a mock; avoid hammering live checkout).
- Invoice and billing history.
- Admin operations used by support.

### 16.3 Metrics to collect

- Request rate and throughput.
- p50, p95, and p99 latency by endpoint.
- 4xx/5xx and timeout rate.
- CPU, memory, disk, database connections, and network usage.
- Database query latency and lock wait time.
- Queue depth, oldest-job age, job duration, and retry rate.
- Agent tokens/cost per task, provider latency, and provider error rate.
- Deployment build duration and failure rate.
- Frontend Core Web Vitals and JavaScript errors.

Set service-specific thresholds before running tests. A test report without expected traffic, thresholds, environment details, and raw results is not a useful capacity assessment.

### 16.4 Performance acceptance examples

Choose targets based on the actual product and infrastructure. As a starting point, define:

- p95 latency targets separately for ordinary API reads, writes, and long-running jobs.
- A maximum acceptable error rate at expected peak load.
- A maximum queue wait time for each job class.
- A maximum agent cost and runtime per plan.
- A maximum build duration and resource budget.
- A recovery time after a traffic spike.

Do not use one latency target for every endpoint. AI generation and deployment operations are long-running jobs and should usually return a job ID rather than holding an HTTP request open.

---

## 17. Reliability, resilience, and disaster recovery

Run controlled failure exercises in staging.

### 17.1 Dependency-failure scenarios

- Database temporarily unavailable.
- Redis/queue unavailable.
- Payment gateway timeout or 5xx.
- AI provider rate limit, timeout, or outage.
- Hosting provider deployment API unavailable.
- Object storage unavailable.
- Email provider unavailable.
- DNS or certificate renewal issue.
- Worker process killed during a job.
- Network connection interrupted during an upload or build.

Expected behaviour: fail safely, preserve durable state, show a truthful status, retry only safe operations, avoid duplicate side effects, and alert the operator.

### 17.2 Backup and restore

- [ ] Automated database backups are enabled and retention is documented.
- [ ] File/object storage backup or versioning policy is documented.
- [ ] Backup credentials are separate from application credentials.
- [ ] A restore has been performed into an isolated environment.
- [ ] Restored data passes integrity checks and the app can start.
- [ ] Point-in-time recovery is tested if supported and required.
- [ ] Restore procedure, owner, RPO, and RTO are documented.

A backup that has never been restored is not a verified recovery plan.

### 17.3 Recovery objectives

Define:

- **RPO (Recovery Point Objective):** maximum acceptable data loss measured in time.
- **RTO (Recovery Time Objective):** maximum acceptable time to restore service.

Choose values appropriate to the business, then test whether the actual backup and restore process can meet them.

### 17.4 Rollback testing

- [ ] Roll back the frontend to the previous known-good deployment.
- [ ] Roll back or forward-fix the backend safely.
- [ ] Verify database migrations are backward-compatible or have a documented recovery procedure.
- [ ] Verify queued jobs created by the new version are handled safely by the rollback version.
- [ ] Verify payment/webhook processing continues and no events are lost.
- [ ] Verify the restored service passes smoke tests.

---

## 18. Browser, device, and network compatibility

Test the browsers your customer base officially supports. A sensible starting matrix is current stable Chrome, Edge, Firefox, and Safari, plus mobile Chrome and Safari where applicable.

- [ ] Sign-in and checkout redirects work in supported browsers.
- [ ] Cookie/session behaviour works with the supported browser privacy settings.
- [ ] File uploads work on supported devices.
- [ ] Editor and preview functionality works on target screen sizes.
- [ ] No critical errors appear in the browser console.
- [ ] Slow 3G/4G, high latency, intermittent network, and offline transitions are handled.
- [ ] Refresh during a long-running operation does not lose the job or falsely mark it complete.
- [ ] Browser storage is not treated as the source of truth for permissions or paid access.

---

## 19. SEO, content, and public-page testing

For public marketing and customer-published sites:

- [ ] Page titles, meta descriptions, canonical URLs, and social preview metadata are correct.
- [ ] Robots and sitemap rules match the intended indexing policy.
- [ ] Private dashboards, previews, staging pages, and customer data are not indexed unintentionally.
- [ ] Public pages have correct status codes and no broken internal links.
- [ ] Structured data is valid where used.
- [ ] Images have suitable dimensions, formats, and alternative text.
- [ ] Public customer sites use the correct domain, HTTPS, and canonical host.
- [ ] Generated content does not accidentally publish private prompts, files, or environment values.

---

## 20. Privacy, retention, and compliance checks

Technical testing should support—not replace—legal and compliance review.

- [ ] Privacy notice and terms match actual product behaviour.
- [ ] Data collection is limited to what the product needs.
- [ ] Users can access, correct, export, and delete data as promised and legally required.
- [ ] Retention and deletion cover application database, object storage, logs, analytics, and backups according to policy.
- [ ] Consent and marketing preferences are respected.
- [ ] Support/admin access to personal data is controlled and audited.
- [ ] Sensitive personal data and payment details are not unnecessarily logged.
- [ ] Data processing and third-party provider disclosures are documented.
- [ ] Applicable India and other jurisdictional requirements have been reviewed by qualified counsel.
- [ ] Payment-card handling scope has been reviewed with the payment provider/acquirer or a qualified compliance professional.

Do not claim PCI DSS compliance or legal compliance merely because the application uses a hosted checkout page. Confirm the exact obligations for the actual integration and business model.

---

## 21. Observability and operational testing

A production application must tell the operator what is failing and which customers/jobs are affected.

### 21.1 Logs

- [ ] Structured logs include timestamp, severity, service, environment, request ID, and job/run ID.
- [ ] Logs contain enough context to diagnose failures without exposing secrets or unnecessary personal data.
- [ ] Payment, webhook, subscription, and deployment events can be traced across services.
- [ ] Agent runs can be inspected by run ID, agent, step, duration, status, and safe error summary.
- [ ] Log retention and access permissions are defined.

### 21.2 Metrics and alerts

Create alerts for:

- API error-rate or latency increase.
- Authentication failures or unusual login volume.
- Payment verification errors and reconciliation mismatches.
- Webhook failure rate and oldest unprocessed event.
- Subscription renewal failures or unexpected entitlement changes.
- Queue backlog, worker failure, and stuck jobs.
- Agent cost spikes, provider failures, or runaway retries.
- Deployment failure rate and build queue delays.
- Database connection saturation, storage usage, and backup failure.
- Certificate expiry and domain verification problems.

### 21.3 Operational runbooks

Write a short procedure for each critical incident:

- Payment charged but entitlement missing.
- Duplicate charge or duplicate invoice suspected.
- Webhook endpoint failing or disabled.
- Subscription state mismatch.
- Agent jobs stuck or cost spike.
- Deployment outage or broken rollback.
- Suspected tenant data exposure.
- Secret/API key compromise.
- Database outage or data corruption.

Each runbook should name the owner, safe containment steps, evidence to capture, recovery steps, customer communication path, and escalation path.

---

## 22. Admin panel and support-tool testing

- [ ] Admin access requires the intended authentication strength and least-privilege role.
- [ ] Admin actions are authorized server-side.
- [ ] Support staff cannot silently impersonate a user without an approved and audited flow.
- [ ] User impersonation, if supported, is clearly visible and time-bounded.
- [ ] Refund, plan override, suspension, deletion, and manual entitlement actions require confirmation and create audit logs.
- [ ] Admin search and exports do not leak data to non-admin roles.
- [ ] Admin actions cannot bypass financial reconciliation or provider verification.
- [ ] Audit history is tamper-resistant enough for the product's risk level.

---

## 23. User acceptance testing (UAT)

Ask someone who did not build the feature to complete realistic tasks using staging. Provide expected outcomes, not implementation instructions.

Suggested UAT journeys:

1. New user registers, verifies email, signs in, and completes onboarding.
2. Free user creates a project and reaches a free-plan limit.
3. User selects a paid plan, completes a sandbox payment, and receives the right entitlements.
4. User checks invoice/payment history and changes or cancels a subscription.
5. User launches a multi-agent task, follows progress, receives output, and recovers from a failed run.
6. User previews, edits, and deploys their own project.
7. User connects a domain, completes verification, and opens the deployed site.
8. User encounters a failed renewal and follows the recovery path.
9. User downloads an invoice and deletes an eligible project/account according to policy.
10. A second tenant attempts to access the first tenant's project and is denied.

Record actual user feedback, task success, time to complete, confusing wording, and defects.

---

## 24. Suggested tools

Choose tools that fit the stack; do not install every tool just to make the checklist longer.

| Area | Example tools | Use |
|---|---|---|
| Frontend unit/component | Vitest, Testing Library | Components, hooks, utility functions |
| Backend unit/integration | pytest, HTTPX | FastAPI services, endpoints, DB integration |
| Browser E2E | Playwright | Real user workflows across browsers |
| API exploration | Bruno, Postman, Insomnia, pytest | API contracts and negative cases |
| Performance | k6 | Load, stress, spike, soak, API/browser performance |
| Accessibility | axe, Lighthouse | Automated accessibility checks plus manual review |
| SAST | Semgrep, CodeQL | Source-code security analysis |
| Dependency audit | npm audit, pip-audit, Dependabot/Renovate | Vulnerable dependencies |
| Secret scanning | Gitleaks, GitHub secret scanning | Accidental credential leaks |
| Container scanning | Trivy | Container and filesystem vulnerabilities |
| DAST | OWASP ZAP | Staging web vulnerability scan |
| Coverage | coverage.py, Vitest coverage | Identify untested code paths |
| Observability | OpenTelemetry + hosted metrics/logging | Traces, metrics, and logs |
| Fault injection | Controlled test doubles, Toxiproxy, provider mocks | Timeouts and dependency failures |

### 24.1 Example local commands

Run only the commands supported by the project's configured scripts and installed dependencies.

**Frontend (React/Vite examples):**

```bash
npm ci
npm run lint
npm run typecheck
npm run test -- --run
npm run build
npx playwright test
```

If `typecheck` or `test` scripts do not exist yet, add them to `package.json` and configure the relevant tools before relying on the commands.

**Backend (FastAPI examples):**

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -m compileall .
```

If configured, also run:

```bash
ruff check .
ruff format --check .
mypy .
pip-audit
```

**Performance (after writing a project-specific script):**

```bash
k6 run tests/performance/smoke.js
```

**Security scanning (configure paths and policies first):**

```bash
gitleaks detect --source .
trivy fs .
```

Do not interpret a successful command as proof of complete security or quality. Review the reports and resolve or formally accept findings.

---

## 25. Recommended automated test suite structure

A possible structure; adapt it to the repository:

```text
project-root/
├── frontend/
│   ├── src/
│   └── tests/
│       ├── unit/
│       ├── components/
│       └── e2e/
├── backend/
│   ├── app/
│   └── tests/
│       ├── unit/
│       ├── integration/
│       ├── api/
│       ├── payments/
│       ├── subscriptions/
│       ├── agents/
│       ├── deployments/
│       └── security/
├── tests/
│   ├── performance/
│   ├── security/
│   ├── contracts/
│   └── fixtures/
├── docs/
│   ├── TESTING_PLAN.md
│   ├── TEST_CASES.md
│   └── RUNBOOKS/
└── .github/workflows/
    └── ci.yml
```

Keep test data and provider mocks reusable. Separate tests that require real staging credentials from tests that can run entirely offline.

---

## 26. CI/CD testing pipeline

### On every pull request

1. Install locked dependencies.
2. Run formatting and lint checks.
3. Run type checks.
4. Run frontend and backend unit tests.
5. Run integration tests against an ephemeral database.
6. Run API contract and authorization tests.
7. Run critical payment/subscription logic tests with provider mocks.
8. Run agent orchestration and output-schema tests with deterministic mocks.
9. Run secret and dependency scanning.
10. Build frontend and backend artifacts.

### On merge to the staging branch

1. Deploy to staging.
2. Run database migration checks.
3. Run health checks and smoke E2E tests.
4. Run the complete critical user journeys.
5. Run payment provider sandbox and webhook tests.
6. Run deployment workflow tests with a safe test project.
7. Run accessibility checks and a DAST baseline scan.
8. Run scheduled or release-candidate performance tests.

### Before production release

1. Confirm the release commit and artifact versions.
2. Confirm no open release-blocking defects.
3. Confirm database backup and restore readiness.
4. Confirm migration/rollback plan.
5. Confirm live credentials and webhook configuration are reviewed by an authorized person.
6. Confirm alerting, dashboards, and incident runbooks are ready.
7. Run final staging regression and smoke tests.
8. Deploy progressively where the hosting platform supports it.
9. Run production-safe smoke checks.
10. Monitor errors, payments, queue health, and deployments after release.

---

## 27. Priority and release-blocking rules

Use this severity model:

| Priority | Meaning | Examples | Release decision |
|---|---|---|---|
| P0 Critical | Data exposure, unauthorized access, financial corruption, major outage, irreversible data loss | Cross-tenant access, duplicate charges, forged payment success, secret exposure | **Do not release** |
| P1 High | Core feature broken or significant security/reliability issue | Checkout unavailable, subscription entitlements wrong, deployment credentials exposed | **Do not release** unless formally risk-accepted by accountable owner |
| P2 Medium | Important defect with a limited workaround | One browser layout issue, non-critical notification failure | Fix or document an approved workaround and owner |
| P3 Low | Cosmetic or minor inconvenience | Spacing, wording, low-impact visual inconsistency | May be scheduled after release |

### Minimum release gates

- [ ] All P0 and P1 defects are closed; any exception has documented approval and mitigation.
- [ ] Tenant-isolation and server-side authorization tests pass.
- [ ] Payment verification, webhook signature, deduplication, and reconciliation tests pass.
- [ ] Subscription lifecycle and entitlement tests pass.
- [ ] Critical multi-agent workflows pass with bounded cost/time and safe failure behaviour.
- [ ] User deployment isolation, permissions, and cleanup tests pass.
- [ ] No unresolved critical/high security finding remains without formal acceptance.
- [ ] Backup restore and rollback have been rehearsed.
- [ ] Critical E2E journeys pass in staging.
- [ ] Monitoring and incident runbooks are ready.
- [ ] Product/legal review has confirmed the public billing, cancellation, refund, privacy, and terms language.

---

## 28. Test case template

Use this format for every important manual or automated test:

```text
Test ID:
Title:
Feature/Module:
Priority: P0 / P1 / P2 / P3
Test type: Unit / Integration / API / E2E / Security / Performance / Manual
Requirement or risk:
Preconditions:
Test data:
Steps:
Expected result:
Actual result:
Status: Not Run / Pass / Fail / Blocked
Environment:
Build/commit:
Evidence: screenshot, report, trace, request ID, log reference
Defect ID:
Tester:
Date:
Notes:
```

### Example: cross-tenant project access

```text
Test ID: SEC-TENANT-001
Title: User A cannot read User B's private project
Priority: P0
Test type: API / Security
Preconditions: Tenant A and Tenant B exist; each owns a private project.
Steps:
  1. Sign in as Tenant A.
  2. Send a GET request using Tenant B's project ID.
Expected result:
  Access is denied without returning Tenant B's project data.
  The attempt is logged safely and does not expose internal details.
Status: Not Run
```

### Example: duplicate payment webhook

```text
Test ID: PAY-WEBHOOK-003
Title: Duplicate payment event grants entitlement only once
Priority: P0
Test type: Integration
Preconditions: A valid test payment and matching order exist.
Steps:
  1. Send a correctly signed webhook event.
  2. Send the exact same event ID again.
  3. Send both copies concurrently in a separate run.
Expected result:
  One event is processed as the business operation.
  One payment/entitlement/invoice result exists.
  Duplicate delivery is recorded as a duplicate and causes no repeated side effect.
Status: Not Run
```

---

## 29. Test execution tracker

Copy this table into your project tracker and update it with real results.

| Area | Minimum evidence | Status |
|---|---|---|
| Frontend/UI | Component tests + responsive manual review + E2E report | Not Run |
| Authentication | Registration, verification, login, reset, session tests | Not Run |
| Authorization/tenancy | Cross-user API tests and role matrix | Not Run |
| Backend/API | Unit, integration, schema, and negative tests | Not Run |
| Database | Migration, constraints, concurrency, restore tests | Not Run |
| Multi-agent system | Handoff, retry, cancellation, schema, prompt injection, cost tests | Not Run |
| Generated code/preview | Sandbox isolation, resource limits, secret scan, malicious input tests | Not Run |
| Payments | Success/failure, verification, webhook, idempotency, refund tests | Not Run |
| Subscriptions | Upgrade, downgrade, renewal, failure, cancellation, entitlements | Not Run |
| Deployments/domains | Build, deploy, failure, rollback, DNS/TLS, isolation | Not Run |
| Security | SAST, SCA, secret scan, DAST, manual authorization checks | Not Run |
| Performance | Smoke, baseline, stress, spike, soak reports | Not Run |
| Resilience | Dependency failure, worker recovery, backup restore, rollback | Not Run |
| Accessibility | Automated scan + keyboard/screen-reader manual review | Not Run |
| Privacy/compliance | Data lifecycle review and qualified compliance review | Not Run |
| Observability | Alerts, dashboards, correlation IDs, runbooks | Not Run |
| UAT | Signed-off realistic customer journeys | Not Run |

**Status definitions:** `Not Run`, `In Progress`, `Pass`, `Fail`, `Blocked`, `Accepted Risk`. Never mark a test as Pass without evidence.

---

## 30. Suggested execution order

Use this order to avoid spending time on expensive tests while fundamental defects remain:

### Phase 1 — Foundation

1. Map features, roles, plans, entitlements, and state machines.
2. Separate local, CI, staging, and production environments.
3. Build test fixtures for multiple tenants and subscription states.
4. Add unit, API, integration, and E2E test infrastructure.
5. Add structured logs, request IDs, and job IDs.

### Phase 2 — Critical business correctness

1. Authentication and authorization.
2. Tenant isolation.
3. Database constraints and concurrent operations.
4. Payments and webhook handling.
5. Subscription lifecycle and entitlement enforcement.
6. Agent orchestration, job recovery, and usage metering.
7. Customer deployment and isolation.

### Phase 3 — Security and reliability

1. SAST, dependency, and secret scanning.
2. API/web security checks and DAST on staging.
3. File upload and generated-code sandbox tests.
4. Dependency failure and worker crash tests.
5. Backup restore and deployment rollback rehearsal.

### Phase 4 — Experience and scale

1. Responsive UI, browser compatibility, and accessibility.
2. UAT on full customer journeys.
3. Performance baseline, stress, spike, and soak tests.
4. Fix bottlenecks and rerun tests.

### Phase 5 — Release

1. Review all P0/P1 defects and release gates.
2. Verify live payment configuration with an authorized owner.
3. Confirm operational dashboards, alerts, support process, and runbooks.
4. Deploy progressively and perform production-safe smoke checks.
5. Monitor and record the release outcome.

---

## 31. Official reference material

Use the current official documentation when configuring tools and interpreting requirements. Standards and provider procedures can change, so re-check them before a production launch.

- [OWASP Application Security Verification Standard (ASVS)](https://asvs.owasp.org/) — web application security verification baseline; the site currently lists stable ASVS 5.0.0.
- [OWASP API Security Top 10](https://owasp.org/www-project-api-security/) — API-specific risks such as broken object-level authorization, broken authentication, resource consumption, and SSRF.
- [W3C WCAG 2.2](https://www.w3.org/TR/wcag/) — accessibility success criteria.
- [Razorpay: Validate and Test Webhooks](https://razorpay.com/docs/webhooks/validate-test/) — provider-specific signature, duplicate-event, and event-order testing guidance. Verify the current page and product-specific instructions for your account.
- [Razorpay Security Checklist](https://razorpay.com/security/checklist) — payment integration security guidance.
- [Playwright documentation](https://playwright.dev/docs/intro) — browser E2E testing.
- [Vitest documentation](https://vitest.dev/guide/) — frontend unit/component testing.
- [pytest documentation](https://docs.pytest.org/en/stable/) — Python backend testing.
- [Grafana k6 testing guides](https://grafana.com/docs/k6/latest/testing-guides/) — load, stress, spike, and soak testing.

---

## Final rule

**Do not declare the SaaS production ready because the checklist exists. Declare it ready only after the critical tests have been executed in the correct environment, the evidence has been reviewed, release blockers have been fixed or formally accepted, and rollback/recovery has been rehearsed.**
