"""Review analysis and review trust detection tests."""
from datetime import datetime, timedelta

from app.ai.review_analysis import analyze_reviews


def _review(text, rating=5, days_ago=30, source="Amazon (Demo)", verified=True, i=0):
    return {
        "text": text, "title": "Good", "rating": rating, "source": source,
        "review_date": (datetime.utcnow() - timedelta(days=days_ago)).isoformat(), "verified_purchase": verified,
        "external_id": f"r{i}",
    }


def test_sentiment_aspects_and_pros_cons():
    reviews = [
        _review("Battery life is excellent and easily lasts a full day. Microphone is weak and callers said I sound muffled.", 4, 10, i=1),
        _review("Bass is strong and punchy without overpowering vocals. Average microphone on outdoor calls.", 4, 40, i=2),
        _review("Battery backup is impressive and lasts all day with ease. Sound quality is excellent with rich audio.", 5, 65, i=3),
        _review("Battery life is poor and needs charging every few hours. Disappointing battery backup.", 2, 90, i=4),
        _review("Very comfortable for long hours with no ear pain. Battery life is excellent.", 5, 120, i=5),
    ]
    result = analyze_reviews(reviews, total_rating_count=1200, rating_average=4.2, sources=["Amazon (Demo)"])
    assert result["reviews_analyzed"] == 5
    assert result["total_rating_count"] == 1200
    assert result["positive_ratio"] is not None and 0.5 < result["positive_ratio"] < 1.0
    assert "battery" in result["aspects"]
    battery = result["aspects"]["battery"]
    assert battery["mentions"] >= 4
    assert battery["positive"] > battery["negative"]
    assert "microphone" in result["aspects"]
    assert result["aspects"]["microphone"]["score"] < 6.5
    assert any("battery" in p["text"].lower() for p in result["pros"])
    assert any("microphone" in c["text"].lower() for c in result["cons"])
    assert result["who_should_buy"] and result["who_should_avoid"]
    assert result["summary_text"] and "5 review" in result["summary_text"]
    assert result["sources"] == ["Amazon (Demo)"]
    assert result["trust_level"] in ("high_confidence", "moderate_confidence")


def test_insufficient_reviews_gives_insufficient_data():
    result = analyze_reviews([_review("Good sound quality", 5, i=1)], total_rating_count=3, rating_average=5.0)
    assert result["trust_level"] == "insufficient_data"
    assert result["evidence_confidence"] <= 0.2
    assert any(ind["code"] == "insufficient_data" and ind["affected"] for ind in result["trust_indicators"])


def test_duplicate_and_burst_reviews_are_flagged():
    same = "Battery life is excellent and easily lasts a full day. Best product ever, highly recommend."
    reviews = [_review(same, 5, days_ago=(3 - i % 3), i=i) for i in range(12)]
    result = analyze_reviews(reviews, total_rating_count=500, rating_average=4.9)
    codes = {ind["code"]: ind for ind in result["trust_indicators"]}
    assert codes["duplicate_text"]["affected"] is True
    assert codes["timing_burst"]["affected"] is True
    assert result["trust_level"] in ("limited_confidence", "moderate_confidence")
    # must not claim reviews are fake
    assert "fake" not in result["summary_text"].lower()


def test_empty_reviews():
    result = analyze_reviews([], total_rating_count=0, rating_average=None)
    assert result["reviews_analyzed"] == 0
    assert result["trust_level"] == "insufficient_data"
    assert result["positive_ratio"] is None
    assert "No review text" in result["summary_text"]


def test_limitations_and_coverage_reported():
    reviews = [_review("Battery life is excellent and easily lasts a full day", 5, i=i) for i in range(4)]
    result = analyze_reviews(reviews, total_rating_count=2500, rating_average=4.4)
    assert result["coverage_notes"]
    assert any("2,500" in note for note in result["coverage_notes"])
    assert result["analysis_timestamp"] if "analysis_timestamp" in result else True
