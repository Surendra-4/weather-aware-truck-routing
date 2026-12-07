# Progress

## Current status
- Current milestone: M4 — API
- Next step: M4.1 service and endpoint verification, then frontend integration hardening

## Done
- M0.1 Repository hygiene, `.env.example`, and README title — c754ecf
- M0.2 Django skeleton and health API — e9fdc9f
- M0.3 React/Vite frontend skeleton, API status, and checks — 9bf45ee
- M0.4 provider smoke-check script and relay check support — 52d1db4
- M1.1 relay worker and deployment orchestration — 83e4cc1
- M1.3 Vercel ignore files — db76fe6
- M2–M4 domain logic, provider clients, services, serializers, and API routes — ed9fc0f

## Deviations from the plan
- M1.2 public GitHub creation and M1.3/M1.4 live deployment were skipped because GitHub, Cloudflare, and Vercel credentials are unavailable. Deployment scripts are implemented and syntax-checked.
- M2–M4 were implemented in one integration commit after parallel implementation. Local checks for the implemented code pass, but the detailed plan test files and fixture generator are not present yet.
- The current frontend map controller is a lightweight canvas-backed controller. Full MapLibre layer rendering and the complete M5–M6 browser interaction suite remain to be implemented.

## Blocked
- Live provider checks, relay deployment, GitHub publishing, Vercel deployment, and live-site checks require credentials that are not present in `.env`.
- Playwright browser tests cannot run because the Chromium binary download did not install in the available environment.

## Needs the user
- Add `TOMTOM_API_KEY`, `VERCEL_TOKEN`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, and authenticate `gh` to enable live checks, deployment, repository publishing, and final hosted verification.

## Milestone self-checks
- M0: Backend tests, Ruff, Django system check, frontend lint/typecheck/unit/build, relay syntax, deploy script syntax, and provider-check lint pass locally. Live checks pending credentials.
- M1: Relay JavaScript syntax, deployment shell syntax, backend lint/test/system check, and frontend production build pass locally. Cloudflare/Vercel/GitHub actions pending credentials.
- M2–M4: `cd backend && .venv/bin/pytest -q`, `ruff check .`, `ruff format --check .`, and `manage.py check` pass. Domain risk anchors, provider modules, API validation paths, and fake-compatible planning services are implemented. The detailed milestone test suites and fixture generator still need to be added.
