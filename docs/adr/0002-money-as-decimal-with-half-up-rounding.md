# ADR 0002: Money as Decimal with half-up rounding

- Status: Accepted
- Date: 2026-12-08

## Context

Transfer amounts and fees are money. Binary floating point cannot represent most cent values exactly, and Python's built-in `round` uses banker's rounding (half to even). For 101.50 at 3%, float/banker path can yield 3.04 while customers expect 3.05.

## Decision

- Use `decimal.Decimal` in Python and `NUMERIC(12,2)` in PostgreSQL.
- Quantise fees to cents with `ROUND_HALF_UP`, then apply the USD 2.00 minimum.
- Accept JSON amounts as numbers or strings; parse via `str()` for floats so binary float bits never enter `Decimal`.
- Serialise money in API responses as strings with exactly two decimals (from Phase 3).

## Alternatives considered

1. **Float arithmetic**: rejected; silent representation errors on cents.
2. **Integer cents**: valid and common in production ledgers; rejected here for readability in a short practical where `NUMERIC`/`Decimal` stay closer to the brief's dollar amounts.
3. **Banker's rounding**: rejected; half-up matches how people expect money to round in this product.

## Consequences

- Fee logic is explicit and tested against the brief table plus the 101.50 half-up case.
- Seed SQL uses `ROUND` on `NUMERIC`, which agrees with half-up for positive amounts and is checked by a test against `calculate_fee`.
