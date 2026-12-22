# SalesPilot roadmap

## Implemented in the repository
- [x] Repository and application skeleton
- [x] Environment-based configuration
- [x] Async SQLAlchemy database foundation (SQLite default, PostgreSQL URL supported)
- [x] Telegram onboarding and automatic personal workspace
- [x] Create and list B2C client records
- [x] Create B2B company records
- [x] Search clients by name, phone or company
- [x] Create and list deals linked to clients
- [x] Create, list and complete tasks
- [x] Basic activity log entries for client/deal/task events
- [x] Role defaults and JSON per-member permission overrides in service layer
- [x] CSV/XLSX import parsing, preview, confirmation and duplicate-phone skip
- [x] CSV client export with permission check
- [x] GitHub Actions compile and test workflow
- [x] Automated service, import parser and permission tests

## Remaining for full SalesPilot 1.0
- [ ] Organization creation, invitations, membership switching
- [ ] User-facing role and permission administration
- [ ] Complete flexible permission matrix and admin controls
- [ ] Rich B2B contact fields and B2C profile fields
- [ ] Client filters, archive and restore
- [ ] XLSX export and more robust import mapping/deduplication
- [ ] Deal stages, configurable pipelines and lost reasons
- [ ] Task due dates, reminders and daily digest
- [ ] Client handoff and full audit history
- [ ] Analytics, team reports and sales targets
- [ ] Message templates and sales helper library
- [ ] Alembic migrations and automated backups
- [ ] Production deployment guide and end-to-end acceptance tests

## Later
- Telegram Mini App with light/dark theme switch
- Subscription billing and commercial plans
- Integrations and automation
