# FreeLLMAPI + Claude Code (Android / Termux)

## Purpose

This is an optional developer-tool connection. It does not become a required WORLDCORE dependency and does not change the Free Core. No GitHub Actions, hosted inference dependency, automatic paid fallback, or automatic plugin execution is introduced.

Upstream project: https://github.com/tashfeenahmed/freellmapi

The upstream README currently advertises an estimated aggregate capacity of about 10.1 billion tokens per month across its listed free provider tiers and endpoints. This is an upstream estimate of combined provider capacity, **not a personal token grant, guaranteed quota, or guaranteed monthly allocation**. Actual access depends on provider accounts, API keys, each provider's current free-tier limits, model availability, rate limits, geography, and terms. The upstream project labels the service for personal experimentation.

## Android / Termux installation

The upstream Android guide describes this path as experimental/community-supported. It requires Android 7+, about 1 GB free storage, Termux from F-Droid, and Node.js 22.13+.

In Termux:

```bash
pkg update
pkg upgrade -y
pkg install -y nodejs-lts git
node --version
```

Confirm Node is at least 22.13. Then install and start FreeLLMAPI:

```bash
git clone https://github.com/tashfeenahmed/freellmapi.git
cd freellmapi
npm install --no-audit --no-fund
npm run dev
```

Open the dashboard on the same device at `http://localhost:5173`. The API listens at `http://localhost:3001`.

Keep Termux awake while using it:

```bash
pkg install -y termux-api
termux-wake-lock
```

When finished, stop the server with Ctrl+C and release the wake lock:

```bash
termux-wake-unlock
```

## Provider setup and actual free quotas

1. Open the FreeLLMAPI dashboard.
2. On its Keys page, add only provider API keys you personally obtained from the providers' official consoles.
3. Check each provider's current free-tier terms and quotas before enabling it.
4. Review the fallback chain and disable any provider/model that is paid-only or requires billing.
5. Copy the unified FreeLLMAPI key from the dashboard. Do not paste it into GitHub, issue reports, screenshots, or committed configuration files.

FreeLLMAPI aggregates provider tiers; it does not create or grant provider quotas. Do not assume the advertised aggregate is available to one account or can be used commercially.

## Connect Claude Code

Install Claude Code separately and confirm `claude --version` works in the same Termux environment. Claude Code's native Android/Termux support may vary; if the official CLI cannot run in this environment, run Claude Code on a supported Linux/macOS/Windows host and connect it to a reachable FreeLLMAPI instance on a trusted private network.

After FreeLLMAPI is running and a unified key exists, first preview the configuration:

```bash
export FREELLMAPI_API_KEY='PASTE_UNIFIED_KEY_ONLY_IN_THIS_LOCAL_SHELL'
npx freellmapi setup-claude --url http://localhost:3001 --dry-run
```

If the preview is correct, apply the configuration:

```bash
npx freellmapi setup-claude --url http://localhost:3001
```

Then launch Claude Code:

```bash
claude
```

The setup generator is documented to merge into the existing Claude Code configuration and create a timestamped backup. Claude Code requests are sent using the Anthropic Messages-compatible gateway. A model name such as a Claude alias can be a routing alias to a third-party free model; it does **not** mean Anthropic's Claude model is being provided for free.

## Security and WORLDCORE boundary

- Keep FreeLLMAPI bound to loopback unless remote access is deliberately configured on a trusted private network.
- Never expose the dashboard/API directly to the public internet.
- Never commit provider keys, the unified key, `.env`, or FreeLLMAPI database files.
- Do not send confidential, personal, customer, legal, or proprietary repository data to external models without explicit review and consent.
- Use this connector only for interactive development. It is not a production inference SLA or a multi-tenant WORLDCORE service.
- WORLDCORE Free Core must continue to work if FreeLLMAPI, the network, or every external provider is unavailable.
- No ZIP plugin or external model response is executed as code without the separate WORLDCORE authorization and sandbox controls.

## Verification checklist

- [ ] Termux Node version is >= 22.13.
- [ ] FreeLLMAPI dashboard opens at localhost:5173.
- [ ] At least one provider key is added and the provider's free quota is visible/current.
- [ ] Unified key is stored only locally.
- [ ] `npx freellmapi setup-claude --dry-run` shows the expected local configuration.
- [ ] Claude Code starts and a small non-sensitive prompt returns a response.
- [ ] The dashboard shows the selected provider/model and token usage.
- [ ] No GitHub Actions workflow was added or enabled.

## Upstream references

- FreeLLMAPI project and current aggregate-capacity claim: https://github.com/tashfeenahmed/freellmapi
- Android / Termux installation: https://github.com/tashfeenahmed/freellmapi/blob/main/docs/en/install/02-android-termux.md
- Claude Code and coding-agent setup: https://github.com/tashfeenahmed/freellmapi/blob/main/docs/en/clients/01-agent-clients.md
