# SalesPilot roadmap

## Implemented in the repository
- [x] Repository and application skeleton
- [x] Environment-based configuration
- [x] Async SQLAlchemy database foundation (SQLite default, PostgreSQL URL supported)
- [x] Telegram onboarding and automatic personal workspace
- [x] Organization creation and active workspace switching
- [x] One-time employee invitations via Telegram deep links
- [x] Owner/admin/manager/observer roles and JSON permission overrides
- [x] Team member list, role changes and permission administration
- [x] Create and list B2C client records
- [x] Create B2B company records with contact person, tax ID, address and industry
- [x] Search, filter and open client cards
- [x] Edit client profile fields
- [x] Client notes and note history
- [x] Archive and restore clients
- [x] Transfer clients with active deals and open tasks while preserving closed-deal ownership
- [x] Create and list deals linked to clients
- [x] Multiple independent pipelines per workspace, each with its own configurable stages, safe stage reordering, linked deals and pipeline-scoped analytics
- [x] Update deal stage and require lost reason
- [x] Track successful deal close timestamps
- [x] Create, list, edit and complete tasks with editable deadlines and bounded daily/weekly/monthly recurrence
- [x] Task deadlines, user timezone and scheduled Telegram reminders
- [x] Configurable daily digest per user
- [x] Personal/team-scoped dashboard analytics with permission-scoped stage funnel
- [x] Individual and team monthly sales targets, role-checked assignment and actual close progress
- [x] Organization message templates with role checks
- [x] Basic activity log entries for organization/invitation/client/deal/task/membership/template/pipeline events
- [x] Permission-protected organization audit log with client/deal/task and team-target record-level visibility
- [x] Offline sales objection playbook for common objections
- [x] Separate dentistry knowledge section migrated from DentalHelper (services, symptoms, glossary, patient-friendly explanations, comparisons, objections, message templates and manager training)
- [x] Offline typo-tolerant universal search across dentistry, sales techniques, objections, permission-scoped organization templates and permission-scoped clients, deals and open tasks
- [x] SQLite online backup utility with integrity check
- [x] CSV/XLSX import parsing, preview, confirmation, manual field mapping and duplicate detection by normalized phone and tax ID
- [x] CSV and XLSX client export with permission and row-level visibility checks
- [x] Alembic baseline and backward-compatible upgrade migrations (including legacy database verification)
- [x] GitHub Actions compile, Ruff, app import smoke test, pytest, startup migration, fresh database and legacy upgrade validation
- [x] Automated service, import/export, permission, organization, pipeline, audit and backup tests

## Initial pilot release gate
- [x] Full GitHub Actions quality workflow: Python compile, Ruff, application smoke test, automated tests and production Docker build
- [x] Fresh SQLite and PostgreSQL migrations, startup migrations, legacy SQLite upgrade, and audit migration rollback/reapply
- [x] SQLite backup integrity and restore verification in automated tests
- [ ] Configure production BOT_TOKEN and durable database storage in the hosting panel
- [ ] Configure provider backups or a daily SQLite backup command and retain an off-host copy
- [ ] Run live acceptance checks in a private test organization: onboarding, invitations, roles, B2C/B2B clients, import/export, deals, tasks, reminders, targets and audit visibility

## Post-pilot enhancements (not blockers for an initial pilot)
- [x] Import mapping presets and saved column profiles with organization scoping, role-checked management and safe handling of ambiguous matches
- [x] Per-pipeline required fields before stage transitions, with owner/admin button-based configuration, manager-friendly deal detail editing, client-card phone/email checks and audit events
- [x] Audit coverage for client/deal/task changes, follow-ups, transfers, team membership and permission changes, invitations, imports, templates, targets and pipeline configuration, with record-level visibility checks
- [x] Owner-controlled organization security settings for employee exports and administrator-issued invitations, enforced in services and rechecked when invitations are accepted
- [x] Monthly conversion trend based on won/lost closures, permission-scoped team sales reports, close timestamps for lost deals and historical backfill from audit events
- [x] Expanded offline objection library with button-driven scenarios for real estate, B2B supply, services and retail/e-commerce, indexed by typo-tolerant universal search
- [x] Automatic daily file-backed SQLite backups in production with online backup API, integrity checks, rotation and freshness monitoring
- [ ] Off-host/provider-managed backup integration and a restore drill on the actual FadeHost deployment
- [x] One-tap personal My Day dashboard with overdue/today tasks, client follow-ups, timezone-aware grouping and inline quick actions
- [x] Create tasks directly from client and deal cards with organization/ownership checks; show linked open tasks in client cards and linked-client context in task lists
- [x] Interactive deal list and deal cards with permission-scoped quick actions for stage changes, editing, opening the linked client and creating client-linked tasks
- [x] Runtime database/migration/backup healthcheck, Docker health status, CI healthcheck verification and end-to-end team workflow acceptance test

## Later
- Telegram Mini App with light/dark theme switch
- Subscription billing and commercial plans
- Integrations and automation
