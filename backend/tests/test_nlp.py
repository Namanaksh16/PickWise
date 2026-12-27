"""Natural language query understanding tests (English, Hindi, Hinglish, refinements)."""
from app.services.nlp import merge_refinement, parse_query


def test_earbuds_query_extracts_budget_category_features():
    parsed = parse_query("I want wireless earbuds under 2000 rupees with good bass, long battery life and clear microphone for calling")
    assert parsed.category == "earbuds"
    assert parsed.maximum_price == 2000
    assert parsed.currency == "INR"
    assert "strong bass" in parsed.features
    assert "long battery life" in parsed.features
    assert "clear microphone" in parsed.features
    assert "wireless" in parsed.features
    assert parsed.use_case == "calling"
    assert parsed.country == "IN"


def test_tshirt_query_extracts_attributes():
    parsed = parse_query("Find me an oversized black cotton T-shirt for men under 700.")
    assert parsed.category == "tshirt"
    assert parsed.gender == "men"
    assert parsed.fit == "oversized"
    assert parsed.colour == "black"
    assert parsed.material == "cotton"
    assert parsed.maximum_price == 700


def test_budget_formats():
    assert parse_query("best headphones under ₹5,000").maximum_price == 5000
    assert parse_query("earbuds under 2k").maximum_price == 2000
    assert parse_query("charger below rs 1,500").maximum_price == 1500
    assert parse_query("laptop between 30000 and 60000").maximum_price == 60000


def test_hinglish_query():
    parsed = parse_query("mujhe 2000 ke andar accha earbuds chahiye bass ke liye")
    assert parsed.category == "earbuds"
    assert parsed.maximum_price == 2000
    assert parsed.language == "hinglish"
    assert "strong bass" in parsed.features


def test_hindi_script_detected():
    parsed = parse_query("मुझे अच्छे ईयरबड्स चाहिए")
    assert parsed.language == "hi"


def test_ecosystem_category_and_usecase():
    parsed = parse_query("Best laptop for coding under ₹60,000")
    assert parsed.category == "laptop"
    assert parsed.use_case == "coding"
    assert parsed.maximum_price == 60000


def test_brands_detected():
    parsed = parse_query("show only Sony and JBL wireless headphones under 3000")
    assert parsed.category == "headphones"
    assert set(parsed.brands) >= {"Sony", "JBL"}
    assert parsed.maximum_price == 3000


def test_conversational_refinement_keeps_context():
    first = parse_query("Best headphones under ₹5,000")
    assert first.category == "headphones" and first.maximum_price == 5000
    second = parse_query("Only wireless ones")
    merged = merge_refinement(first, second, "Only wireless ones")
    assert merged.category == "headphones"
    assert merged.maximum_price == 5000
    assert "wireless" in merged.features
    third = parse_query("With active noise cancellation")
    merged = merge_refinement(merged, third, "With active noise cancellation")
    assert "active noise cancellation" in merged.features
    fourth = parse_query("Show only Sony and JBL")
    merged = merge_refinement(merged, fourth, "Show only Sony and JBL")
    assert set(merged.brands) == {"Sony", "JBL"}
    assert merged.category == "headphones"
    fifth = parse_query("Which one is best for travelling?")
    merged = merge_refinement(merged, fifth, "Which one is best for travelling?")
    assert merged.use_case == "travelling"
    assert merged.category == "headphones"


def test_typo_suggestion():
    parsed = parse_query("best wirless earbuds under 2000")
    assert parsed.category == "earbuds"
    from app.services.nlp import suggest_correction

    fixed = suggest_correction("best earbudz under 2000", ["earbuds", "headphones", "charger"])
    assert fixed is not None and "earbuds" in fixed.lower()
