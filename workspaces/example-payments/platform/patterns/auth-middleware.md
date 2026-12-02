---
type: Pattern
title: "Pattern: auth-middleware"
description: "Authenticate merchant API keys before any business logic, resolve merchant_id once per request, and scope every query to it."
status: stable
---

# Pattern: auth-middleware

## When to use

Every payments HTTP endpoint. Authentication runs as middleware before
validation, idempotency and business logic (step 1 of
[rest-api](rest-api.md)).

## Flow

```text
Authorization: Bearer sk_live_...   (or sk_test_...)
  -> look up key hash in api_keys (SHA-256, never the raw key)
  -> key revoked or unknown        -> 401 authentication_failed
  -> key mode != environment mode  -> 401 authentication_failed
  -> set request context: merchant_id, key_id, mode
  -> handler runs with merchant_id from context only
```

## Rules

- Store only `SHA-256(key)`; compare in constant time.
- `merchant_id` comes from the authenticated key, never from the body, path or
  a header the client controls.
- Repository methods take `merchant_id` as a required argument; a lookup of
  another merchant's resource returns `404`, not `403`, so IDs cannot be probed.
- Log `key_id`, never the key. Error bodies follow
  [api-error-shape](../contracts/api-error-shape.md).
- Test-mode keys (`sk_test_`) never reach the live PSP.

## Pitfalls

- Reading `merchant_id` from the request body for "admin convenience".
- Caching key lookups without invalidating on revocation (revocation must take
  effect within 60 seconds).
