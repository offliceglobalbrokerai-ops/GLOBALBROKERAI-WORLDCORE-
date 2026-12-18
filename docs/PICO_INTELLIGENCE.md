# PICO Intelligence — first analytics layer

PICO provides deterministic descriptive analysis for numeric series. It
preserves the metric identifier and source label, then computes sample count,
first/latest value, minimum, maximum, arithmetic mean, median, population
standard deviation, direction and absolute/percentage change.

The explanation is based only on supplied observations. PICO does not forecast
future values, infer causation, assign unsupported confidence scores, or make
trading decisions. Percentage change is omitted when the first observation is
zero. Non-finite values and missing provenance are rejected.

## API

`GET /pico/metrics` lists every stored metric with its observation count,
first and latest observation timestamps, and number of distinct sources. An
empty database returns an empty `metrics` array.

`POST /pico/analyze` validates, summarizes and appends the submitted numeric
observations to the local SQLite database. The response includes
`persisted_observations`.

`GET /pico/metrics/{metric_id}/summary` computes a fresh descriptive summary
from the persisted observations and returns 404 when the metric has no history.
The WORLDCORE IDE metric explorer consumes the catalogue, history and summary
endpoints to display a local sparkline and descriptive statistics.

`GET /pico/metrics/{metric_id}?limit=100` returns the stored observations in
chronological order. The limit is bounded from 1 to 10,000.

`DELETE /pico/metrics/{metric_id}` deletes all stored observations for that
metric and returns the number of deleted rows. Repeating the request is safe
and returns zero after the first successful deletion. All personal PICO endpoints require an authenticated account bearer session.
Personal observations are stored under a user-specific scope; one account cannot
list, summarize or delete another account's observations. Organization PICO
routes use a separate organization scope and require membership (viewer for
reads, member for analysis, admin for deletion). Legacy unassigned observations
are not exposed through authenticated personal or organization scopes.

Example request:

```json
{
  "metric_id": "cpu.load",
  "source": "local-agent",
  "values": [0.2, 0.4, 0.3]
}
```

Storage is local SQLite and shares the configured WORLDCORE database file.
Streaming ingestion, retention policies, alert rules, fine-grained access scopes
and visualization remain future work. Do not expose an unauthenticated remote API
to sensitive datasets.
