# Workspace — example-payments

> Example workspace shipped with contextd. It models a fictional payments
> platform ("Acme Pay") so you can see task → contract selection on realistic
> knowledge: REST APIs, Kafka events, idempotency, money handling, refunds.
> Everything here is invented; copy the structure, not the rules.

## Identity

- Company: Acme Pay (fictional)
- Role: backend engineering, payments team
- Stack: Java 21 / Spring Boot services, PostgreSQL, Kafka
- Period: example
- Repo(s): payments-service, refund-service (fictional)

## Packs

- pack-event-driven
- pack-web-api

## Entry Points

Read in this order when starting a task in this workspace:

- Contracts: [platform/contracts/](platform/contracts/)
- Patterns Index: [patterns-index.md](patterns-index.md)
- Architecture: [platform/architecture/payments-overview.md](platform/architecture/payments-overview.md)
- Refund domain workflow: [domains/refunds/workflow.md](domains/refunds/workflow.md)
- Active project: [projects/refunds-v2/knowledge-map.md](projects/refunds-v2/knowledge-map.md)
- Requirement: [requirements/partial-refunds.md](requirements/partial-refunds.md)
- Runbooks (incident): [runbooks/](runbooks/)
- Workspace ADRs: [decisions/](decisions/)

## Override Notes

- `agents/constraints.md` — none
- `agents/pipeline/validator-rules.md` — none

## Glossary

| Term | Meaning |
|------|---------|
| Capture | Moving authorized funds to the merchant; creates a `Payment` in `CAPTURED` state |
| Refund | Returning captured funds to the payer, fully or partially |
| Minor units | Integer amount in the currency's smallest unit (cents for USD) |
| Idempotency key | Client-supplied key that makes a retried write return the first result |
| PSP | Payment service provider that actually moves money |
