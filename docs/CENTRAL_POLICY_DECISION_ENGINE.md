# Central Policy Decision Engine X — Part 4

## Purpose

The policy decision point evaluates a structured request across principal, action,
resource type and ID, module, tenant and scalar attributes. It uses exact scope
matching and a data-only condition model; it never executes policy expressions.

## Decision contract

- Default deny when no enabled allow rule matches.
- Any matching explicit deny overrides matching allow rules.
- An allow rule is insufficient when the configured capability service has no
  matching principal/module/action/tenant grant.
- Expired or revoked capability grants are ignored by the capability service.
- Obligations from matching allow rules are returned to the enforcement point.
- Invalid request or policy data is denied.
- A failure to persist the decision audit record converts the result to deny.

## Persistence

Rules and decision records are stored in SQLite. Rules can be disabled without
deleting their history. Decision records retain scope, outcome, reason, matched
rule IDs and obligations. This is an application audit journal, not a tamper-proof
external ledger.

## Integration boundary

The policy service is initialized independently and is not yet a universal
middleware. Every sensitive API, worker and plugin execution boundary must call
`require(PolicyRequest(...))` before the side effect, then enforce returned
obligations. Rule administration must be protected by the next governance and
audit layer; this module deliberately exposes no unauthenticated HTTP endpoints.


## Execution integration

The kernel execution gateway now consults this decision point whenever at least
one enabled central policy rule exists. It supplies the authenticated principal,
tenant, module, requested capability, plugin resource type and exact plugin ID.
Once activated, a missing matching allow rule, a missing durable capability
grant, an explicit deny, or an audit persistence failure blocks the execution.
When no central rules have yet been configured, the pre-existing tenant-scoped
kernel capability and plugin membership gates remain mandatory; central policy
has not been made an implicit replacement for those gates.
