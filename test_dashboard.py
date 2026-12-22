"""Check the browser dashboard against two independent sessions."""
import os
import tempfile

from fastapi.testclient import TestClient


def test_dashboard():
    with tempfile.TemporaryDirectory() as folder:
        os.environ["DB"] = folder + "/dashboard.db"
        from genie import app

        with TestClient(app) as client:
            path = "/tools/dashboard"
            assert client.get(path).status_code == 401
            assert client.get("/static/app.js").status_code == 200

            def guest():
                token = client.post("/api/eval/token", json={}).json()["token"]
                return {"Authorization": "Bearer " + token}

            first, second = guest(), guest()
            client.post("/chat", headers=first, json={"text": "spicy under 300"})
            assert client.get(path, headers=first).json()["cart"]["items"]
            assert not client.get(path, headers=second).json()["cart"]["items"]
            client.post("/chat", headers=first, json={"text": "yes"})
            state = client.get(path, headers=first).json()
            assert not state["cart"]["items"]
            assert state["orders"][0]["status"] == "PLACED"
            assert not client.get(path, headers=second).json()["orders"]


if __name__ == "__main__":
    test_dashboard()
    print("Dashboard passed")
