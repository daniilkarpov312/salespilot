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
- [x] Create B2B company records
- [x] Search clients by name, phone or company
- [x] Archive and restore clients
- [x] Create and list deals linked to clients
- [x] Update deal stage and require lost reason
- [x] Create, list and complete tasks
- [x] Task deadlines, user timezone and scheduled Telegram reminders
- [x] Basic activity log entries for client/deal/task/membership events
- [x] CSV/XLSX import parsing, preview, confirmation and duplicate-phone skip
- [x] CSV client export with permission and row-level visibility checks
- [x] Alembic baseline migration
- [x] GitHub Actions compile and test workflow
- [x] Automated service, import parser, permission and organization tests

## Remaining for full SalesPilot 1.0
- [ ] Robust upgrade migrations for databases created by earlier app versions
- [ ] Client filters and advanced duplicate detection
- [ ] Rich B2B contact fields and B2C profile fields
- [ ] XLSX export and configurable import field mapping
- [ ] Configurable pipelines and stage management
- [ ] Task editing, recurring tasks and daily digest
- [ ] Client handoff and full audit history
- [ ] Sales analytics, team reports and sales targets
- [ ] Message templates and sales helper library
- [ ] Automated backups and restore procedure
- [ ] Production deployment guide, monitoring and end-to-end acceptance tests

## Later
- Telegram Mini App with light/dark theme switch
- Subscription billing and commercial plans
- Integrations and automation
