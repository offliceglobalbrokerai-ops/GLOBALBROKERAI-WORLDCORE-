# OMNIOGEN Recovery Snapshot Encryption

## Algorithm and envelope

`KernelAeadSnapshotCodec` uses AES-256-GCM from the project's required
`cryptography` dependency. The binary envelope contains a version marker
(`OGSNAP1`), key-ID length, key ID, 96-bit random nonce, and authenticated
ciphertext with its GCM tag. The authenticated associated data binds the
envelope header to the repair plan ID, operation name and finding identifier.
Changing any of those values invalidates authentication.

The codec accepts finite UTF-8 JSON snapshots only. Plaintext is limited to
15 MiB and the SQLite ciphertext storage layer independently limits the full
envelope to 16 MiB. Ciphertext is authenticated before JSON parsing. Invalid
headers, unknown key IDs, modified ciphertext, wrong context and invalid
payloads fail closed.

## Key configuration

Keys are supplied outside the database using:

- `OMNIOGEN_RECOVERY_KEYS` — JSON object mapping key IDs to base64url-encoded
  32-byte AES keys (one to eight keys);
- `OMNIOGEN_RECOVERY_ACTIVE_KEY_ID` — key ID used for new snapshots.

If neither variable is set, encrypted snapshot persistence is not enabled and
Repair Planner retains its conservative process-local fallback. If only one
variable is set, or the keyring is malformed, Kernel startup fails rather than
silently disabling encryption.

Example shape (use newly generated random key material; never reuse this
illustrative placeholder):

```text
OMNIOGEN_RECOVERY_KEYS={"recovery-2026":"<base64url-encoded-32-byte-key>"}
OMNIOGEN_RECOVERY_ACTIVE_KEY_ID=recovery-2026
```

The keyring supports rotation: retain old key IDs for decryption, select the
new key ID as active for sealing, and remove an old key only after all
snapshots encrypted under it have been retired or re-encrypted. The codec
does not generate, persist, export, or rotate secret keys. Production
deployment should source the variables from an OS-protected secret manager
or equivalent operator-controlled secret storage and restrict process access.

## Limits

- SQLite stores ciphertext and a SHA-256 corruption-detection digest only.
- SHA-256 is not a substitute for AES-GCM authentication.
- The database does not contain key material.
- The test suite uses real AES-GCM with ephemeral test keys; tests do not
  validate a production secret manager or hardware-backed key custody.
- No automatic key rotation, backup-key escrow, or disaster-recovery key
  ceremony is provided by this component.

## Tests

`tests/test_kernel_snapshot_codec.py` covers round trips, context binding,
ciphertext tampering, unknown key IDs, old-key decryption during rotation,
environment configuration, None snapshots and invalid payload rejection.
Tests are source additions and must be run locally before release.
