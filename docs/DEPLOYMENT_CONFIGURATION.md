# Deployment configuration

WORLDCORE is local-first. The supported server launcher is worldcore-serve.
Do not use a direct Uvicorn command for remote binding because it bypasses the
launcher guard.

## Local development

The default server address is loopback-only:

```sh
worldcore-serve --host 127.0.0.1 --port 8000
```

No API token is required for a loopback-only local development instance unless
the operator chooses to enable authentication.

## Deliberate network exposure

Before binding to a non-loopback interface, set a strong administrator token
of at least 32 characters:

```sh
export WORLDCORE_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
worldcore-serve --host 0.0.0.0 --port 8000
```

Send it as a bearer token in the Authorization header. The API also supports an
optional read-only token through WORLDCORE_READ_TOKEN; write operations must
remain restricted to the administrator token. The health endpoint is exempt
from bearer authentication for availability checks.

Do not commit real tokens to Git, source files, screenshots, issue trackers or
client-side environment variables. Use the deployment platform's secret store
or a local untracked environment file with restrictive filesystem permissions.
Rotate tokens if they may have been exposed. Put a TLS-terminating reverse proxy
in front of any internet-facing deployment and apply network-level access rules.

## Optional Premium grant allowlist

WORLDCORE_PREMIUM_FEATURES accepts a comma-separated list of known feature
identifiers, for example:

```sh
WORLDCORE_PREMIUM_FEATURES=analytics.advanced,workspace.team_collaboration
```

This is an operator-only development switch, not checkout, subscription
validation, customer licensing or a signed licence system. Unknown identifiers
are ignored. A grant does not mean that a feature is implemented: the current
Premium catalogue explicitly reports implementation status as planned.

## Cost and data handling

The core stack does not require paid API services. Ollama is an optional local
provider. Do not configure external connectors or hosted execution without
reviewing data transfer, provider terms, user consent, rate limits and costs.
