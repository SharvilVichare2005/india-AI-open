# How an order moves through Genie

```mermaid
flowchart LR
    Browser -->|POST /chat| Parser
    Client -->|Bearer /mcp| FastMCP
    Parser --> Tools
    FastMCP --> Tools
    REST --> Tools
    Tools --> Catalogue[JSON catalogue]
    Tools --> SQLite
    SQLite -->|SSE /events| Browser
```

## Data and identity

The users table stores a username or random guest ID, a scrypt password digest for registered accounts, and a JSON aggregate holding profile, quantities by dish ID, pending preview and orders by random ID. Sessions map hashed bearer tokens to user IDs and expiry. The middleware derives identity from the session. Tools never accept an owner argument.

## Decisions

* app.py serializes each mutation under SQLite BEGIN IMMEDIATE. Preview consumption and order creation share a transaction. This avoids a double checkout race but limits concurrent writes.
* A cart edit invalidates the preview. A five-minute random ID binds approval to the current user and cart. The parser only invokes checkout on an affirmative turn. External assistants must collect user approval themselves.
* Restaurant descriptions never enter the decision path. Diet, catalogue allergen labels, city, availability and budget are checked in code. Labels are simulated data. The estimator adds three minutes per approximate kilometre to preparation time, using optional profile coordinates or the city catalogue centroid.
* genie.py parses a limited vocabulary, filters candidates and ranks by rating then ETA. It can reuse the first item in the latest order. A missing match produces a refusal. A language model could improve parsing while keeping checkout rules deterministic.
* The simulator derives progress from creation time in 30-second steps. Cancellation is allowed before preparation. SSE polls the latest order every two seconds. This avoids a queue but adds database reads.
* A single process shares the catalogue across HTTP and MCP. For scale, normalize orders and sessions in Postgres and add rate limiting, session revocation, strict host validation and cleanup of test accounts.
