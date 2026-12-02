---
type: Decision
title: "ADR-001: Use a transactional outbox for payment events"
description: "Payment and refund events are written to an outbox table in the business transaction and relayed to Kafka, instead of publishing from request handlers."
status: stable
---

# ADR-001: Use a transactional outbox for payment events

## Status

Accepted (example).

## Context

In 2025 the payments-service published `payment.captured` directly to Kafka
after committing. During a broker outage, 312 captures committed without an
event, so the ledger missed them for two days. Publishing before commit had the
opposite problem: events for rolled-back captures.

## Decision

Every service that emits payment or refund events writes them to its own
`outbox` table in the same transaction as the state change. A relay process
publishes outbox rows to Kafka with an idempotent producer. See
[transactional-outbox](../platform/patterns/transactional-outbox.md).

## Consequences

- Events are never lost or invented relative to database state.
- Events can be delivered more than once, so every consumer deduplicates by
  `event_id` ([kafka-event-processing](../platform/patterns/kafka-event-processing.md)).
- End-to-end latency grows by the relay interval (about 200 ms).

## Alternatives considered

- Change data capture with Debezium: rejected for now; adds an operational
  component the team cannot yet run.
- Kafka transactions spanning DB and broker: not possible with PostgreSQL.
