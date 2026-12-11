# 0003. Anonymous ticket tokens

Date: 2026-12-11
Status: Accepted

## Context

Customers must get a ticket without creating an account, but only the person who took a ticket may leave the queue or ask for more time. The ticket must survive a page refresh.

## Decision

On join, the server creates a random 32-byte token (`secrets.token_urlsafe`), returns it once and stores only its SHA-256 hash. The browser keeps the token in `localStorage` and sends it in the `X-Ticket-Token` header (or the `token` query parameter for WebSockets). The same hash identifies the device for the "one active ticket per branch" rule.

## Consequences

- No personal data is collected.
- A leaked database does not reveal usable tokens.
- Clearing browser storage loses access to the ticket. The ticket code is still shown so staff can help in person.
- A determined user can clear storage to get a second ticket. The per-IP rate limit on the join endpoint limits this abuse.
