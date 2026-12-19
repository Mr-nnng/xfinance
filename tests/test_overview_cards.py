from __future__ import annotations

from uuid import uuid4


def test_overview_custom_card_matches_chart(client) -> None:
    name = f"卡片对比{uuid4().hex[:8]}"
    created = client.post(
        "/api/custom-indices",
        json={"name": name, "expression": "XAUUSD / WTIUSD"},
    )
    assert created.status_code == 201
    index_id = created.json()["data"]["id"]
    try:
        overview = client.get("/api/overview").json()["data"]
        card = next(
            item for item in overview["custom_indices"] if item["id"] == index_id
        )
        chart = client.get(
            f"/api/custom-indices/{index_id}/chart",
            params={"range": "1y", "window": 60},
        ).json()["data"]
        assert card["last"] == chart["stats"]["last"]
        assert card["change_pct"] == chart["stats"]["change_pct"]
        assert card["percentile"] == chart["stats"]["percentile"]
        assert card["spark"] == [bar["close"] for bar in chart["bars"]]
    finally:
        client.delete(f"/api/custom-indices/{index_id}")
