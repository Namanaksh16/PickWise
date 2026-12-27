"""PickWise Score configuration. Weights are configurable through the admin API."""

ALGORITHM_VERSION = "pickwise-score/1.0"

DEFAULT_WEIGHTS: dict[str, float] = {
    "adjusted_rating": 0.20,
    "review_quantity": 0.10,
    "review_sentiment": 0.15,
    "value_for_money": 0.20,
    "requirement_match": 0.20,
    "reliability": 0.10,
    "expert_assessment": 0.05,
}

DEFAULT_PARAMS: dict[str, float | int | str] = {
    "version": ALGORITHM_VERSION,
    "min_confidence_m": 25,       # Bayesian prior weight (number of pseudo-reviews)
    "review_count_scale": 2000,    # review count at which quantity score reaches 1.0
    "price_ratio_cap": 1.8,        # value-for-money ratio that maps to a full score
    "trust_weights": {"high_confidence": 1.0, "moderate_confidence": 0.7, "limited_confidence": 0.4, "insufficient_data": 0.0},
    "neutral_missing": 0.5,        # missing evidence is neutral, never treated as positive
    "complaint_penalty": 0.6,
    "badge_min_results": 3,
    "badge_score_gap": 15.0,
}

COMPONENT_LABELS: dict[str, str] = {
    "adjusted_rating": "Adjusted customer rating",
    "review_quantity": "Review quantity and confidence",
    "review_sentiment": "Review sentiment",
    "value_for_money": "Value for money",
    "requirement_match": "Match with your requirements",
    "reliability": "Product reliability",
    "expert_assessment": "Evidence-backed expert assessment",
}
