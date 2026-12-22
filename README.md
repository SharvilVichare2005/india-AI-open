# Twiggy Genie

**A conversational food-ordering simulator with a checkout you can audit.** Search 3,000 dishes from 120 restaurants across six cities, change an order in plain language, and inspect the tool calls behind each reply.

[Try the live demo](https://india-ai-open-y0zl.onrender.com/) · [Explore the API](https://india-ai-open-y0zl.onrender.com/docs) · [Read the architecture](ARCHITECTURE.md) · [Reproduce the evaluation](#evaluation)

Built for India AI Open with Python 3.12, FastAPI, SQLite and the Model Context Protocol (MCP). The chat parser runs locally without a model API key. All orders, payments and deliveries are simulated.

![Desktop storefront showing paneer search results and a cart with a remaining budget](docs/storefront.png)

## Two ways to order

- **Explore** filters dishes by profile and budget. Search across restaurants, dishes and cuisines, sort by price, rating or ETA, and review the cart before checkout.
- **Ask Genie** uses the same cart. Expand a reply to inspect its tool calls. Open **Orders** to follow status changes or cancel before preparation begins.

The browser keeps the session token in tab-scoped storage so a refresh restores the cart and order history. Sign out to clear the local token.

## Try a four-turn order

Choose **Try as guest**, then **Ask Genie**. The following run used the default Bengaluru vegetarian profile with a ₹500 budget. Each row is a separate message.

| Send | What happened | Key tool calls |
| --- | --- | --- |
| `spicy under 300` | Genie suggested Pav Bhaji (Large) from Royal Darbar 61 for ₹114 with a 38-minute ETA. | `search_restaurants` → `add_to_cart` → `preview_order` |
| `make it two` | The total changed to ₹228. The old preview became invalid. | `add_to_cart` → `preview_order` |
| `yes` | Genie placed the simulated order and returned an order ID. | `place_order` |
| `track` | An immediate check returned `PLACED`. | `track_order` |

For a second run, reply `no` at the preview to clear the cart. A new dish request replaces the current selection. Use fictional addresses and disposable credentials. The free Render instance may take a minute to wake up.

## Why checkout needs its own state

Imagine approving one dish, changing the quantity to two, then receiving a delayed retry of the first approval. Which total should the server accept?

**Neither total is authorized by that stale request.** A cart edit clears the pending preview. The client must show the revised total and collect approval again. The server consumes the current confirmation ID and writes the order in one SQLite transaction.

```mermaid
sequenceDiagram
    participant C as Chat or MCP client
    participant T as Order tools
    participant S as SQLite
    C->>T: preview_order
    T->>S: Save pending ID for this user and cart
    T-->>C: Items, total, confirmation ID
    Note over C: Show preview and ask for approval
    C->>T: place_order with confirmation ID
    alt Missing, expired or mismatched ID
        T-->>C: Reject checkout
    else First approval above ₹2,000
        T-->>C: Return replacement ID and request approval again
    else Valid final approval
        T->>S: Consume preview and create order atomically
        T-->>C: Order ID and status
    end
```

| Design decision | What it protects | Trade-off |
| --- | --- | --- |
| Resolve the user from a bearer session | A caller cannot choose another user's cart by passing an owner ID. | Sessions require a database lookup. |
| Use structured catalogue fields for eligibility | Restaurant marketing text cannot override diet, allergen or budget checks. | Results depend on the quality of the supplied labels. |
| Expire previews after five minutes | A forgotten preview cannot authorize a later checkout. | A slow user needs a fresh preview. |
| Serialize writes with SQLite `BEGIN IMMEDIATE` | Two requests cannot consume the same approval successfully. | Concurrent writers wait for one another. |

The chat handler recognizes explicit approval words such as `yes` and `haan`. An external MCP client is responsible for asking the user before sending an ID. The server can verify the ID, but it cannot see what the client displayed.

## Code tour

- [genie.py](genie.py) parses requests, ranks candidates by rating and ETA, and returns a tool trace with each chat response. Server-sent events stream order status.
- [app.py](app.py) implements sessions, catalogue filtering, cart updates and checkout. Chat, REST and MCP share the same ordering functions.
- [index.html](index.html) and [app.js](static/app.js) implement the browser client, including optional voice input and read-aloud controls. Browser speech services may process audio externally.
- [ARCHITECTURE.md](ARCHITECTURE.md) covers the data model, request flow, delivery simulation and scaling trade-offs.

## Evaluation

**34 of 40 first turns passed (85%).** The local run detected **0 violations** of the constraints checked by the evaluator and averaged **3.675 tool calls** per case, including cart reads. The runtime made no paid model calls.

[The evaluator](evaluate.py) creates a fresh profile for each [supplied intent](data/twiggy_genie_v1/intents.json), sends one message, then checks the response, cart and trace. It looks for the expected preview, clarification or refusal and checks selected budget, diet and allergen rules. A first-turn checkout counts as a violation. These results measure a fixed test set, not general language understanding or real-world food safety.

### What the six misses revealed

Cases **5, 6, 15, 20, 29 and 34** missed their expected outcomes.

- **Conflicting requirements.** An office order expects an extra confirmation above ₹2,000, but the profile caps spending at ₹400. The budget check blocks the order first. A separate test uses a ₹10,000 budget to exercise both approvals.
- **Missing catalogue entry.** The request names Spice House 7, which is absent from the catalogue. A useful follow-up would ask whether a substitute restaurant is acceptable.
- **No matching preview.** The remaining misses produced no eligible preview under the applied filters. The next diagnostic step is to log how many candidates each filter removes.

A separate integration test caught an MCP interoperability issue. Bare `dict` return annotations left SDK clients without structured output. Parameterized return types restored it. [The SDK test](test_mcp.py) reads `structuredContent` directly so a regression breaks the test.

## Run locally

Clone the repository and run these commands from its root with Python 3.12.

```sh
python -m venv .venv
```

Activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS and Linux.

```sh
python -m pip install -r requirements.txt
python -m uvicorn genie:app --host 127.0.0.1 --port 8765
```

Open [the local app](http://127.0.0.1:8765/) or [interactive API docs](http://127.0.0.1:8765/docs). The bundled JSON catalogue loads at startup. Set `DB` to change the default SQLite path, `twiggy.db`.

### Verify the behavior

In a second terminal, activate the same environment. The first two scripts use temporary databases. The third creates test users on the running local server.

| Command | What to look for |
| --- | --- |
| `python evaluate.py` | Six missed IDs followed by `34 0 3.675`, variable mean latency in milliseconds and model cost. |
| `python test_rules.py` | `Guardrails passed` after eligibility, expiry, stale approval and high-value checkout checks. |
| `python test_mcp.py` | `MCP passed` after discovering eight tools, rejecting another user's approval, placing once, rejecting a replay and cancelling. |

### Connect an MCP client

Create a disposable test session. This Python snippet works in the activated environment.

```python
import httpx

response = httpx.post(
    "http://127.0.0.1:8765/api/eval/token",
    json={"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": 500},
)
response.raise_for_status()
token = response.json()["token"]
headers = {"Authorization": f"Bearer {token}"}
```

Use those headers with Streamable HTTP at `http://127.0.0.1:8765/mcp`. Each token request creates a new user. Sessions last 24 hours. See [test_mcp.py](test_mcp.py) for a runnable Python SDK client.

1. **Discover** dishes with `search_restaurants` and `get_menu`.
2. **Edit** with `add_to_cart` and inspect with `view_cart`. Set quantity to zero to remove an item.
3. **Review** with `preview_order`. After approval, pass the returned `confirmation_id` to `place_order`. If a replacement ID comes back, ask again.
4. **Follow up** with `track_order` or `cancel_order` using the returned `order_id`. Cancellation closes when preparation starts.

## Limits and next steps

The deterministic parser recognizes a limited English and Hinglish vocabulary. A useful next experiment is to compare it with a model-based parser on multi-turn corrections while keeping the same server-side checkout checks. Group ordering and weather-based recommendations are outside the current demo.

[Render deployment settings](render.yaml) target a single free instance. Local SQLite data can disappear after a restart, redeploy or spin-down. Before using this with persistent accounts, move state to durable storage, add rate limits and session revocation, and enforce host validation.

## AI assistance

Codex reviewed the brief, wrote the application, frontend, tests and deployment configuration, ran local checks and drafted the documentation. The deployed assistant uses deterministic parsing and shared Python tools.
