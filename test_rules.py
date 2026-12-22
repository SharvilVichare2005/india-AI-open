import tempfile, os, time
from unittest.mock import patch

with tempfile.TemporaryDirectory() as temp:
    os.environ["DB"] = temp + "/checks.db"
    from app import *

    uid.set("tester")
    create(Profile(budget=10000, allergens=["peanut"]), "tester", None)

    def run(fn, *a, **kw):
        return transaction(fn)(*a, **kw)

    for d in D.values():
        r = R[d["restaurant_id"]]
        if r["city"] == "Bengaluru" and (
            d["veg_type"] != "veg" or "peanut" in d["allergens"] or not r["is_open"]
        ):
            assert "error" in run(add_to_cart, d["id"])
    item = run(search_restaurants, max_price=300)["restaurants"][0]["dishes"][0]
    run(add_to_cart, item["id"])
    p = run(preview_order)["confirmation_id"]
    with patch("time.time", return_value=time.time() + 305):
        assert "error" in run(place_order, p)
    run(add_to_cart, item["id"], 2000 // item["price"] + 1, True)
    assert "error" in run(place_order, p)
    p = run(preview_order)["confirmation_id"]
    next_id = run(place_order, p)["confirmation_id"]
    assert "error" in run(place_order, p)
    assert run(place_order, next_id)["status"] == "PLACED"
    print("Guardrails passed")

