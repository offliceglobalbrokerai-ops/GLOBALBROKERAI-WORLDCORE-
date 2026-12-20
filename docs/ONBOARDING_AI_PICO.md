# WORLDCORE onboarding -> WORLD AI -> PICO

## Status
Prototype added at `frontend/public/onboarding.html` on the development branch. It is **not** authenticated customer onboarding, not production-ready and not yet linked from the main IDE screen. No payments or tracking are activated.

## Local flow
1. Run the existing FastAPI backend on loopback using the supported `worldcore-serve` launcher.
2. Run the frontend Vite dev server locally and visit `/onboarding.html`.
3. Click **Check available providers**. The page calls `GET /ai/providers` and populates the provider selector from actual backend data.
4. Enter the model that is actually installed and a prompt. **Run AI task** calls `POST /tasks`, then `POST /tasks/{task_id}/run`. It displays a returned result only if the task reports `succeeded`; errors remain visible.
5. Enter a metric name and numerical series. **Analyze and save in PICO** calls `POST /pico/analyze` with source `onboarding-user-input` and shows the returned descriptive result. This writes observations to the configured local SQLite database. Use non-sensitive demo values.
6. Continue to the existing WORLDCORE IDE for task history and PICO reports.

## Safety boundaries
- No automatic selection of paid providers, no marketing messages, no payments, no third-party analytics.
- The page currently uses existing local legacy API endpoints and does not implement end-user account authentication or tenant scoping. **Never deploy it as a public multi-tenant onboarding flow in this state.**
- If backend bearer-token protection is configured, requests without the token fail. Do not place a shared API secret in browser code to bypass this.
- PICO observations persist; repeated clicks append new observations. This is not a dry-run or deduplicated demo.
- Do not run GitHub Actions. Do not merge the `remove-free-tier` branch until entitlement compatibility is resolved.

## Verification checklist (not yet executed)
- [ ] Frontend build passes locally (`cd frontend && npm run build`).
- [ ] AI provider list loads from the running backend.
- [ ] Task success displays the actual result, and unavailable provider/model displays an error.
- [ ] PICO result matches submitted observations; metric is visible in IDE.
- [ ] Offline/backend failure is handled without fabricated output.
- [ ] Complete authenticated, tenant-scoped onboarding before public deployment.
