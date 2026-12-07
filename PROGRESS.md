# Progress

## Current status
- Current milestone: M0 — Setup and provider checks
- Next step: M0.2 Backend skeleton

## Done
- M0.1 Repository hygiene, `.env.example`, and README title — c754ecf

## Deviations from the plan

## Blocked

## Needs the user
- `TOMTOM_API_KEY`, `VERCEL_TOKEN`, `CLOUDFLARE_API_TOKEN`, and `CLOUDFLARE_ACCOUNT_ID` are not present because `.env` does not exist. Provider checks, relay deployment, Vercel deployment, and GitHub publishing will remain pending until credentials and login are available.

## Milestone self-checks
- M0.2 Django skeleton and health API — e9fdc9f
- M0.3 React/Vite frontend skeleton, API status, and checks — 9bf45ee
- M0.4 provider smoke-check script and relay check support — 52d1db4

## Deviations from the plan
- Provider and domain implementation began in parallel to reduce idle time. The committed interfaces and verification remain aligned with the plan.
- Browser tests could not be completed locally because the Playwright Chromium binary download did not install in the available environment.

## Blocked
- M1 hosting and M0.4 live checks require credentials that are not present in `.env`.

## Needs the user
- `TOMTOM_API_KEY`, `VERCEL_TOKEN`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, and GitHub CLI authentication are required for live provider checks, relay/Vercel deployment, repository publishing, live browser checks, and final hosting verification.

## Milestone self-checks
- M0: Backend tests, Ruff, Django system check, frontend lint/typecheck/unit/build, relay syntax, deploy script syntax, and provider-check lint pass locally. Live provider and browser checks remain pending because credentials and a working Playwright browser binary are unavailable.
- M1.1 relay worker and deployment orchestration — 83e4cc1
- M1.3 Vercel ignore files — db76fe6

## Deviations from the plan
- M1.2 public GitHub creation and M1.3/M1.4 live deployment were skipped because GitHub CLI, Cloudflare and Vercel credentials are unavailable. Deployment scripts are implemented and syntax-checked.

## Blocked
- M1 live work cannot be executed without the user-provided account credentials listed below.

## Needs the user
- Add the provider, Cloudflare, Vercel credentials to `.env` and authenticate `gh` to enable M1.1 live relay deployment, public repository creation, API/frontend deployment, and live URL checks.

## Milestone self-checks
- M1: Relay JavaScript syntax, deployment shell syntax, backend lint/test/system check, and frontend production build pass locally. Cloudflare/Vercel/GitHub actions remain pending for missing credentials.
