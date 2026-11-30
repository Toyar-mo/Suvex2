# Suvex 2 Agent Guidelines

## UI & Frontend Design
- Avoid unnecessary secondary labels and descriptions. Let the layout do the explaining.
- Always use shared UI primitives from `@/components/ui/primitives` (especially Portal-backed `<Select>`, smooth sliding `<OptionSwitcher>`, `<Button>`, `<Badge>`, `<Card>`, `<Input>`); never use raw OS-native `<select>` or ad-hoc mismatched segmented buttons.
- Keep badges, tabs, and segmented controls single-line (`shrink-0 whitespace-nowrap`) without cramped colliding text.
- Preserve the 7-zone primary navigation (`总览` / `战役工作台` / `漏洞与交付` / `资产与攻击面` / `专项竞技场` / `持续自动化` / `治理与系统`) and collapsible secondary drawer; keep all routes and `⌘K` search intact.

## Architecture & Security Principles
- **Zero Heavy Middleware**: Keep Suvex 2 self-contained on PostgreSQL 16 + Docker. Do not introduce Neo4j, Temporal, ClickHouse, Kafka, or Redis.
- **Deterministic Security & Truth**: Enforce Scope Guard, IPI nonce isolation, L2 `ProofBundle` attestation, and Attack Graph core writes in deterministic code—never rely on LLM self-discipline alone.
- **No Plaintext Secret Leakage**: Credentials, API keys, MCP env/headers, and sanitized playbooks must never expose raw secrets in responses, logs, or persisted knowledge cards.
- **Deployment Safety**: Never touch Suvex v1 (`/root/suvex`, `:8000`, `:55432`, `:8080`). Never restart `suvex2-api.service` while `ctf2-*` containers or active `chat_turn_runs` are running. Always run Alembic migrations and verify live health after deployment.
