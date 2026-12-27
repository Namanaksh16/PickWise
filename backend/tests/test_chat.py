"""WiseBot assistant tests: follow-up questions, grounded recommendations, product Q&A."""
import re


def test_wisbot_asks_followup_then_recommends(client):
    first = client.post("/api/v1/chat", json={"message": "I need earbuds."})
    assert first.status_code == 200, first.text
    data = first.json()
    assert data["products"] == []
    assert "budget" in data["reply"].lower()
    conv_id = data["conversation_id"]

    second = client.post("/api/v1/chat", json={"message": "₹2,000, mainly music and calling.", "conversation_id": conv_id})
    assert second.status_code == 200
    data2 = second.json()
    assert data2["conversation_id"] == conv_id
    assert 1 <= len(data2["products"]) <= 5
    for card in data2["products"]:
        assert card["total_cost"] <= 2000
        assert card["category"] == "earbuds"
        assert card["pickwise_score"] is not None
    reply = data2["reply"]
    assert "PickWise Score" in reply
    assert "Sources searched" in reply
    assert "synthetic demo" in reply.lower()
    assert data2["suggestions"]


def test_wisbot_context_refinement(client):
    first = client.post("/api/v1/chat", json={"message": "Best headphones under ₹5,000"})
    conv_id = first.json()["conversation_id"]
    assert first.json()["products"]
    second = client.post("/api/v1/chat", json={"message": "Only wireless ones", "conversation_id": conv_id})
    data = second.json()
    assert data["parsed"]["category"] == "headphones"
    assert data["parsed"]["maximum_price"] == 5000
    assert "wireless" in data["parsed"]["features"]
    for card in data["products"]:
        assert card["category"] == "headphones"
    third = client.post("/api/v1/chat", json={"message": "Show only Sony and JBL", "conversation_id": conv_id})
    data3 = third.json()
    assert set(data3["parsed"]["brands"]) == {"Sony", "JBL"}
    for card in data3["products"]:
        assert card["brand"] in ("Sony", "JBL")


def test_wisbot_compare_intent(client):
    first = client.post("/api/v1/chat", json={"message": "Best wireless earbuds under ₹2,000"})
    conv_id = first.json()["conversation_id"]
    assert len(first.json()["products"]) >= 2
    second = client.post("/api/v1/chat", json={"message": "Compare top 2", "conversation_id": conv_id})
    reply = second.json()["reply"]
    assert "Best overall" in reply
    assert "Best budget" in reply


def test_product_qa_grounded_in_evidence(client):
    results = client.get("/api/v1/search", params={"q": "earbuds under 2000"}).json()["results"]
    pid = results[0]["id"]
    detail = client.get(f"/api/v1/products/{pid}").json()
    assert detail["review_analysis"]["reviews_analyzed"] > 0

    mic = client.post("/api/v1/chat", json={"message": "Is the microphone suitable for outdoor calls?", "product_id": pid})
    assert mic.status_code == 200
    reply = mic.json()["reply"]
    assert "Microphone" in reply or "microphone" in reply
    assert "analysed review" in reply.lower()
    assert "evidence confidence" in reply.lower()

    comp = client.post("/api/v1/chat", json={"message": "What are the most common complaints?", "product_id": pid})
    reply_c = comp.json()["reply"]
    assert "complaint" in reply_c.lower()
    first_con = detail["review_analysis"]["cons"][0]["text"]
    assert first_con.split()[0].lower() in reply_c.lower()

    alt = client.post("/api/v1/chat", json={"message": "Is there a better alternative under ₹2,000?", "product_id": pid})
    reply_alt = alt.json()["reply"]
    assert "alternative" in reply_alt.lower() or "alternatives" in reply_alt.lower()
    for card in alt.json()["products"]:
        assert card["total_cost"] <= 2000


def test_ai_does_not_invent_missing_specs(client, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "AI_PROVIDER", "none")
    # Product in the charger category has no review evidence about cameras/gaming
    charger = client.get("/api/v1/search", params={"q": "charger"}).json()["results"][0]
    resp = client.post("/api/v1/chat", json={"message": "Does it have a great camera for photography?", "product_id": charger["id"]})
    reply = resp.json()["reply"].lower()
    assert "no review or specification evidence" in reply or "will not guess" in reply or "camera" not in reply


def test_chat_history_and_delete(client):
    first = client.post("/api/v1/chat", json={"message": "Best power bank for travelling"})
    conv_id = first.json()["conversation_id"]
    history = client.get("/api/v1/chat/history").json()
    assert any(c["id"] == conv_id for c in history["conversations"])
    single = client.get("/api/v1/chat/history", params={"conversation_id": conv_id}).json()
    assert len(single["conversations"]) == 1
    assert len(single["conversations"][0]["messages"]) >= 2
    deleted = client.delete(f"/api/v1/chat/{conv_id}")
    assert deleted.status_code == 200
    assert all(c["id"] != conv_id for c in client.get("/api/v1/chat/history").json()["conversations"])
