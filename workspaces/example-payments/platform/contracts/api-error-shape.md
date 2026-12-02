---
type: Contract
title: "Contract: api-error-shape"
description: "All HTTP errors use one JSON envelope with a stable machine code, safe message, and request_id; no stack traces or PSP internals leak to clients."
status: stable
---

# Contract: api-error-shape

## Rule

Every non-2xx HTTP response from a payments service has this body:

```json
{
  "error": {
    "code": "refund_exceeds_captured_amount",
    "message": "Refund amount is larger than the remaining captured amount.",
    "request_id": "req_01J9Z6V4Q8"
  }
}
```

- `code`: stable `snake_case` identifier. Clients branch on it; never rename one.
- `message`: human-readable and safe to show to a merchant. No SQL, stack
  traces, hostnames, or raw PSP responses.
- `request_id`: the value of the incoming `X-Request-Id` header, or a generated
  one, also written to logs.

## Status mapping

| Status | When |
|--------|------|
| `400` | Validation failed (`invalid_request`, `idempotency_key_required`) |
| `401` / `403` | Authentication or merchant scope failure |
| `404` | Resource does not exist for this merchant |
| `409` | State conflict (`idempotency_key_reused`, `request_in_progress`, `payment_not_refundable`) |
| `422` | Business rule failed (`refund_exceeds_captured_amount`, `currency_mismatch`) |
| `502` | PSP returned an error; code `psp_error`, PSP detail only in logs |

## Validator behaviour

| Violation | Action |
|-----------|--------|
| Error body without `error.code` | Reject in review |
| Exception message or stack trace in the response | Reject in review |
| New error code not added to the API reference | Reject in review |
