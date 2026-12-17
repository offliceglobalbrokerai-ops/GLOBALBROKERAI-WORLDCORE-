# PICO Intelligence — first analytics layer

PICO currently provides deterministic descriptive analysis for numeric series.
It preserves the metric identifier and source label, then computes sample count,
first/latest value, minimum, maximum, arithmetic mean, median, population
standard deviation, direction and absolute/percentage change.

The explanation is based only on the supplied observations. This module does
not forecast future values, infer causation, assign unsupported confidence
scores, or make trading decisions. Percentage change is omitted when the first
observation is zero. Non-finite values and missing provenance are rejected.

API:

```http
POST /pico/analyze
Content-Type: application/json
```

```json
{
  "metric_id": "cpu.load",
  "source": "local-agent",
  "values": [0.2, 0.4, 0.3]
}
```

This first increment is synchronous and in-memory. Durable metric storage,
streaming ingestion, access control, alert rules and visualization are future
work. Do not send sensitive datasets to an unauthenticated remote API.
