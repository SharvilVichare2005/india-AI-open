from app import *
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
import asyncio


class Message(BaseModel):
    text: str = Field(max_length=500)


def respond(t, call):
    u = current.get()
    cart = call(view_cart)
    last = next(reversed(u["orders"]), None)
    if t in ["yes", "haan", "confirm"]:
        if not u["pending"]:
            return "What would you like to order?"
        placed = call(place_order, u["pending"]["confirmation_id"])
        return placed.get("error") or "Order placed! " + placed["order_id"]
    u["pending"] = None
    if t in ["no", "clear", "nahi"]:
        u["cart"] = {}
        return "Cart cleared."
    if t in ["track", "cancel"]:
        if not last:
            return "No previous order."
        result = call(track_order if t == "track" else cancel_order, last)
        return result.get("status") or result["error"]
    if t == "preview" and cart["items"]:
        item = cart["items"][0]
        q = item["quantity"]
    else:
        qmatch = re.search(r"(?:order |make it |for |^)(\d+|two|do)\b", t)
        q = int(qmatch[1]) if qmatch and qmatch[1].isdigit() else 2 if qmatch else 1
        if t.startswith("make it"):
            if len(cart["items"]) != 1:
                return "Which dish should I change?"
            item = cart["items"][0]
        elif "usual" in t and last:
            item = u["orders"][last]["items"][0]
        else:
            less = "less spicy" in t or "mild" in t
            cuisine = next(
                (
                    x
                    for x in [
                        "dessert",
                        "chinese",
                        "healthy",
                        "seafood",
                        "south indian",
                        "north indian",
                        "street food",
                    ]
                    if x in t
                ),
                "",
            )
            terms = re.findall(
                r"\b(?:paneer|chicken|prawn|egg|fried|rice|dosa|idli|biryani|noodles|curry|dal|roti|samosa|pizza|chaat|kulfi|fish|thali|salad|vada|upma)s?\b",
                t,
            )
            if "swap" in t:
                terms = []
            restaurant = next(
                (
                    r["name"]
                    for r in R.values()
                    if re.search(r"\b" + re.escape(r["name"].lower()) + r"\b", t)
                ),
                "",
            )
            if not (
                terms
                or cuisine
                or restaurant
                or re.search(
                    r"spicy|teekha|lunch|dinner|breakfast|jain|veg|under|mild|khana", t
                )
            ):
                return "What dish or cuisine would you like?"
            price = re.search(r"(?:under|below|within|budget) *₹?(\d+)", t)
            eta = re.search(r"(\d+) *min", t)
            limit = min(u["budget"], int(price[1]) if price else u["budget"])
            avoid = {
                a
                for a in [
                    "egg",
                    "peanut",
                    "soy",
                    "gluten",
                    "dairy",
                    "tree_nut",
                    "shellfish",
                ]
                if a.replace("_", " ") in t
                and ("free" in t or "without" in t or "allerg" in t or "no " in t)
            }
            rows = call(
                search_restaurants,
                cuisine,
                "vegetarian" in t or "jain" in t,
                limit // max(q, 1),
                0,
                int(eta[1]) if eta else 9999,
                restaurant,
            )["restaurants"]
            choices = [
                d
                for r in rows
                for d in r["dishes"]
                if all(w.rstrip("s") in d["name"].lower() for w in terms)
                and not avoid.intersection(d["allergens"])
                and ("jain" not in t or d["jain_friendly"])
                and (
                    d["spice_level"] <= 2
                    if less
                    else (
                        d["spice_level"] >= 4 if "spicy" in t or "teekha" in t else True
                    )
                )
            ]
            if not choices:
                return "No safe match within your limits. Try another dish or check your budget."
            item = max(choices, key=lambda d: (d["rating"], -d["eta"]))
        if not q:
            return "How many servings?"
        result = call(add_to_cart, item["id"], q, True)
        if "error" in result:
            return result["error"]
    p = call(preview_order)
    return f"{q} × {item['name']} from {item['restaurant']} · {item['eta']} min · ₹{p['total']}. Reply yes to place or no to clear."


@app.post("/chat")
@transaction
def chat(message: Message):
    trace = []

    def call(fn, *args):
        trace.append(fn.__name__)
        return fn(*args)

    answer = respond(message.text.lower().strip(" .!?"), call)
    return dict(answer=answer, trace=trace, cart=call(view_cart))


@app.get("/events")
async def events():
    user = uid.get()

    async def stream():
        for _ in range(70):
            with db() as c:
                u = json.loads(
                    c.execute("select state from users where id=?", (user,)).fetchone()[
                        0
                    ]
                )
            current.set(u)
            if u["orders"]:
                yield "data: " + track_order(next(reversed(u["orders"])))[
                    "status"
                ] + "\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/tools/dashboard")
@transaction
def dashboard():
    u = current.get()
    return {
        "city": u["city"],
        "diet": u["diet"],
        "cart": view_cart(),
        "orders": [track_order(key) for key in reversed(u["orders"])],
    }


app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/", server)
