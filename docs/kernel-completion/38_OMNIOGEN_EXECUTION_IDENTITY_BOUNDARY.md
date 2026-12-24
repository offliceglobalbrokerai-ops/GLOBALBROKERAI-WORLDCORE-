# OMNIOGEN execution identity input boundary

## Implemented

The execution gateway validates tenant and optional principal identifiers before
filesystem resolution, policy evaluation, audit writes, quota reservations, or
sandbox launch. Identifiers use bounded ASCII grammars and reject path
separators, whitespace, control characters, Unicode lookalikes, and oversized
values.

## Security boundary

This is input canonicalization, not authentication. A syntactically valid
`principal_id` supplied in an `ExecutionRequest` is not proof of identity,
and a `tenant_id` is not proof of tenant membership. The host service must
derive the principal from its authenticated session/token and independently
authorize that principal's membership in the selected tenant before creating
the request. Central policy enforcement continues to require a principal when
policy rules are active.

## Verification status

Unit tests are added in `tests/test_kernel_execution_identity_validation.py`.
They have not been executed in this GitHub editing session. This change does
not claim OS-level isolation or authenticate callers.
