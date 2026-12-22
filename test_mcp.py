import asyncio, httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def test():
    url = "http://127.0.0.1:8765"

    def headers():
        return {
            "Authorization": "Bearer "
            + httpx.post(
                url + "/api/eval/token", json={"diet": "veg", "allergens": ["peanut"]}
            ).json()["token"]
        }

    async with streamablehttp_client(url + "/mcp", headers=headers()) as (r, w, _):
        async with ClientSession(r, w) as c:
            await c.initialize()
            assert len((await c.list_tools()).tools) == 8

            async def call(name, **kw):
                res = await c.call_tool(name, kw)
                assert not res.isError, res.content
                return res.structuredContent

            found = await call("search_restaurants", max_price=200)
            d = found["restaurants"][0]["dishes"][0]
            assert "items" in await call("add_to_cart", dish_id=d["id"])
            p = await call("preview_order")
            args = {"confirmation_id": p["confirmation_id"]}
            assert (
                "error"
                in httpx.post(
                    url + "/tools/place_order", headers=headers(), params=args
                ).json()
            )
            o = await call("place_order", **args)
            assert o["status"] == "PLACED"
            assert "error" in await call("place_order", **args)
            assert (await call("cancel_order", order_id=o["order_id"]))[
                "status"
            ] == "CANCELLED"
            print("MCP passed")


asyncio.run(test())
