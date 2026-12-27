"""PickWise Score ranking engine tests."""
from app.ranking.config import DEFAULT_WEIGHTS
from app.ranking.engine import assign_badges, bayesian_rating, rank_products, score_product


def _product(**overrides):
    base = {
        "id": 1, "name": "Test Earbuds", "brand": "TestBrand", "price": 1500.0, "total_cost": 1500.0, "mrp": 2500.0,
        "rating": 4.3, "rating_count": 2000, "features": ["strong bass", "long battery life"], "tags": [],
        "use_cases": ["calling"], "attributes": {"colour": "black"}, "specs": {}, "analysis": {
            "positive_ratio": 0.85, "reviews_analyzed": 40, "trust_level": "high_confidence",
            "pros": [{"text": "great battery", "mentions": 5}], "cons": [{"text": "average microphone", "mentions": 2}],
            "complaints": [{"text": "average microphone", "mentions": 2}], "aspects": {"battery": {"score": 8.5, "mentions": 6}},
        },
        "expert_score": None, "in_stock": True,
    }
    base.update(overrides)
    return base


def test_bayesian_rating_penalises_small_samples():
    five_star_small = bayesian_rating(5.0, 5, 4.2, 25)
    robust = bayesian_rating(4.6, 10000, 4.2, 25)
    assert robust > five_star_small
    assert five_star_small < 4.4  # pulled towards category average
    assert bayesian_rating(None, 0, 4.2) is None


def test_weights_sum_to_one():
    assert abs(sum(DEFAULT_WEIGHTS.values()) - 1.0) < 1e-9


def test_score_range_and_components():
    scored = score_product(_product(), {"features": ["strong bass"]}, {"category_average_rating": 4.2, "category_median_price": 1600})
    assert 0 <= scored["total_score"] <= 100
    assert set(scored["components"]) == set(DEFAULT_WEIGHTS)
    for key, comp in scored["components"].items():
        assert 0 <= comp["score"] <= 1
        assert comp["reason"]
        assert "weight_pct" in comp and "contribution" in comp
    assert scored["components"]["adjusted_rating"]["evidence"] is True
    assert scored["components"]["expert_assessment"]["evidence"] is False
    assert scored["evidence_confidence"] > 0.6
    assert scored["explanation"]["summary"]


def test_missing_evidence_is_not_treated_as_positive():
    no_data = _product(rating=None, rating_count=0, analysis=None, expert_score=None, features=[])
    scored = score_product(no_data, {}, {"category_average_rating": 4.2, "category_median_price": 1500})
    for comp in scored["components"].values():
        if not comp["evidence"]:
            assert comp["score"] == 0.5, "missing evidence must stay neutral"
    assert scored["evidence_confidence"] < 0.5


def test_requirements_increase_match_score():
    base = _product()
    matched = score_product(base, {"features": ["strong bass", "long battery life"]}, {"category_average_rating": 4.2, "category_median_price": 1500})
    unmatched = score_product(_product(features=["basic audio"], name="Plain Buds"), {"features": ["strong bass", "long battery life"]}, {"category_average_rating": 4.2, "category_median_price": 1500})
    assert matched["components"]["requirement_match"]["score"] > unmatched["components"]["requirement_match"]["score"]
    assert "strong bass" in matched["matched_requirements"]


def test_reliability_penalises_quality_complaints():
    good = _product()
    bad = _product(analysis={**good["analysis"], "complaints": [{"text": "it broke after one month, durability is poor", "mentions": 6}],
                             "cons": [{"text": "it broke after one month", "mentions": 6}]})
    scored_good = score_product(good, {}, {"category_average_rating": 4.2, "category_median_price": 1500})
    scored_bad = score_product(bad, {}, {"category_average_rating": 4.2, "category_median_price": 1500})
    assert scored_bad["components"]["reliability"]["score"] < scored_good["components"]["reliability"]["score"]


def test_low_trust_reviews_lower_reliability_and_confidence():
    limited = _product(analysis={"positive_ratio": 0.9, "reviews_analyzed": 10, "trust_level": "limited_confidence",
                                 "pros": [], "cons": [], "complaints": [], "aspects": {}})
    high = _product(analysis={"positive_ratio": 0.9, "reviews_analyzed": 10, "trust_level": "high_confidence",
                              "pros": [], "cons": [], "complaints": [], "aspects": {}})
    ctx = {"category_average_rating": 4.2, "category_median_price": 1500}
    scored_limited = score_product(limited, {}, ctx)
    scored_high = score_product(high, {}, ctx)
    assert scored_limited["components"]["reliability"]["score"] < scored_high["components"]["reliability"]["score"]
    assert scored_limited["components"]["reliability"]["reason"].startswith("Review trust: limited confidence")


def test_value_for_money_prefers_cheaper_quality():
    cheap = score_product(_product(price=1000, total_cost=1000), {}, {"category_average_rating": 4.2, "category_median_price": 2000})
    expensive = score_product(_product(price=2600, total_cost=2600), {}, {"category_average_rating": 4.2, "category_median_price": 2000})
    assert cheap["components"]["value_for_money"]["score"] > expensive["components"]["value_for_money"]["score"]


def test_ranking_order_and_badges():
    a = _product(id=1, name="A", price=4999, total_cost=4999, rating=4.6, rating_count=5000)
    b = _product(id=2, name="B", price=999, total_cost=999, rating=4.0, rating_count=500)
    c = _product(id=3, name="C", price=2499, total_cost=2499, rating=4.2, rating_count=1000)
    d = _product(id=4, name="D", price=2499, total_cost=2499, rating=4.1, rating_count=800)
    ranked = rank_products([c, b, a, d], {"use_case": "music"}, {"category_average_rating": 4.2, "category_median_price": 2499})
    scores = [r["score"]["total_score"] for r in ranked]
    assert scores == sorted(scores, reverse=True)
    badges = {r["name"]: r["badges"] for r in ranked}
    assert "Best Overall" in badges[ranked[0]["name"]]
    assert any("Best Budget" in b_ for b_ in badges.values())
    assert all(r["recommendation_reason"] for r in ranked)


def test_custom_weights_change_outcome():
    weak = _product(id=1, name="Weak", rating=3.0, rating_count=50, features=[])
    strong = _product(id=2, name="Strong", rating=4.8, rating_count=5000, features=["strong bass"])
    ctx = {"category_average_rating": 4.2, "category_median_price": 1500}
    base = rank_products([weak, strong], {"features": ["strong bass"]}, ctx)
    biased = rank_products(
        [_product(id=1, name="Weak", rating=3.0, rating_count=50, features=[]),
         _product(id=2, name="Strong", rating=4.8, rating_count=5000, features=["strong bass"])],
        {"features": ["strong bass"]}, ctx,
        weights={"adjusted_rating": 0.01, "review_quantity": 0.01, "review_sentiment": 0.01,
                 "value_for_money": 0.9, "requirement_match": 0.05, "reliability": 0.01, "expert_assessment": 0.01},
    )
    assert base[0]["name"] == "Strong"
    base_strong = next(r["score"]["total_score"] for r in base if r["name"] == "Strong")
    biased_strong = next(r["score"]["total_score"] for r in biased if r["name"] == "Strong")
    assert base_strong != biased_strong, "changing weights must change the score"


def test_badges_need_enough_results():
    single = [{"id": 1, "name": "Only", "price": 1000, "score": {"total_score": 80, "components": {"value_for_money": {"evidence": True, "score": 0.8}}}, "badges": []}]
    assign_badges(single, None)
    assert single[0]["badges"] == ["Best Overall"]
