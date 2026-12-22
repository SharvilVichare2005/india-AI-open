# Twiggy Genie

A simulated food ordering assistant for the India AI Open. The official JSON catalogue covers six cities, 120 restaurants and 3,000 dishes. No payments or real delivery.

## Run locally

Use Python 3.12 in an activated virtual environment from the project root.

```sh
pip install -r requirements.txt
uvicorn genie:app --port 8765
```

Open http://127.0.0.1:8765 and choose Try as guest for a fresh test login. For a returning user create an account with a unique username and an 8+ character disposable password. Use mock addresses. DB selects the SQLite path. No model credentials required.

Try “spicy under 300”, “make it two”, “yes”, then “track”. A new dish request replaces the cart. Voice input fills the message box on supported browsers. Audio may be processed by the browser's speech provider. Read aloud is optional.

## Connect an MCP client

```sh
curl -X POST http://127.0.0.1:8765/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Use the response token as Authorization header `Bearer <token>` on Streamable HTTP at `/mcp`. Substitute the live origin for localhost when deployed. Each token request creates a new user. Sessions last 24 hours. Inspect /docs for the equivalent POST /tools routes with query arguments.

Call search_restaurants, get_menu, add_to_cart and view_cart. Set quantity to zero to remove an item. Show preview_order to the user. Only after approval send its confirmation_id to place_order. Above ₹2,000 ask again and use the replacement ID. Use the returned order_id for track_order or cancel_order.

## Verification

Run python evaluate.py and python test_rules.py separately. With the local server running, python test_mcp.py uses the official Python SDK over HTTP.

Local run across 40 supplied cases including repeated prompts with different profiles yielded 34/40 first-turn passes, 0 detected constraint violations, 3.675 calls per case including cart reads, 12.59 ms mean including token creation, $0 model cost. The evaluator checks preview, clarification or refusal and selected profile constraints. It does not grade arbitrary language quality or complete checkout for every prompt.

Cases 5, 6, 15, 20, 29 and 34 missed. The office request has a ₹400 budget, so the hard cap takes precedence over the large-order prompt. The named Spice House 7 is absent. Other misses returned no matching preview under the filters. A separate high-budget test verifies two confirmations. SDK testing uncovered missing structured output with bare dict annotations. Parameterized dictionaries fixed it.

## Scope and AI usage

Codex inspected the brief, wrote the application, frontend, tests and deployment configuration, ran local checks and drafted this documentation. The runtime agent uses deterministic parsing and shared tool functions. Vocabulary and Hinglish support are limited. Chat replies arrive together with a trace. Order status streams over SSE. Voice is browser-dependent. Group ordering and weather suggestions are absent.

Render configuration is in render.yaml. Free instances can sleep and local SQLite data can disappear on restart or redeploy. Use a persistent store before relying on long-lived accounts. Public demo only, without production abuse protection.
