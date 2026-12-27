"""Product matching and de-duplication tests."""
from app.services.matching import evaluate_match, extract_variant_attributes, variant_key


def test_same_product_different_titles_merges():
    decision = evaluate_match(
        brand_a="boAt", title_a="boAt Airdopes 141 True Wireless Earbuds", attrs_a={}, gtin_a=None, model_a="Airdopes 141",
        brand_b="boAt", title_b="boAt Airdopes 141 TWS Earbuds with 42H Playtime", attrs_b={}, gtin_b=None, model_b="Airdopes 141",
    )
    assert decision.decision == "merge"
    assert decision.confidence >= 0.92


def test_different_generations_do_not_merge():
    decision = evaluate_match(
        brand_a="Noise", title_a="Noise ColorFit Pro 4 Smartwatch", attrs_a={}, gtin_a=None, model_a="ColorFit Pro 4",
        brand_b="Noise", title_b="Noise ColorFit Pro 5 Smartwatch", attrs_b={}, gtin_b=None, model_b="ColorFit Pro 5",
    )
    assert decision.decision == "new"


def test_different_storage_capacity_not_merged():
    decision = evaluate_match(
        brand_a="Lenovo", title_a="Lenovo IdeaPad Slim 3 512GB SSD 16GB RAM", attrs_a={"storage": "512gb"}, gtin_a=None, model_a="IdeaPad Slim 3",
        brand_b="Lenovo", title_b="Lenovo IdeaPad Slim 3 256GB SSD 16GB RAM", attrs_b={"storage": "256gb"}, gtin_b=None, model_b="IdeaPad Slim 3",
    )
    assert decision.decision == "new"
    assert "storage" in decision.reason.lower()


def test_different_wattage_not_merged():
    decision = evaluate_match(
        brand_a="Samsung", title_a="Samsung 25W Fast Charger", attrs_a={}, gtin_a=None, model_a="EP-TA800",
        brand_b="Samsung", title_b="Samsung 45W Fast Charger", attrs_b={"wattage": "45w"}, gtin_b=None, model_b="EP-TA800",
    )
    assert decision.decision == "new"
    assert "wattage" in decision.reason.lower()


def test_different_clothing_size_not_merged():
    decision = evaluate_match(
        brand_a="H&M", title_a="H&M Oversized Cotton T-shirt", attrs_a={"size": "m", "colour": "black"}, gtin_a=None, model_a=None,
        brand_b="H&M", title_b="H&M Oversized Cotton T-shirt", attrs_b={"size": "l", "colour": "black"}, gtin_b=None, model_b=None,
    )
    assert decision.decision == "new"
    assert "size" in decision.reason.lower()


def test_refurbished_not_merged_with_new():
    attrs_new = extract_variant_attributes("boAt Airdopes 141 (Renewed)", {})
    attrs_plain = extract_variant_attributes("boAt Airdopes 141", {})
    assert attrs_new["condition"] == "refurbished"
    assert attrs_plain["condition"] == "new"
    decision = evaluate_match(
        brand_a="boAt", title_a="boAt Airdopes 141 Earbuds", attrs_a={}, gtin_a=None, model_a=None,
        brand_b="boAt", title_b="boAt Airdopes 141 Earbuds (Renewed)", attrs_b={}, gtin_b=None, model_b=None,
    )
    assert decision.decision == "new"


def test_pack_quantity_not_merged():
    v1 = extract_variant_attributes("Ambrane 33W Charger", {})
    v2 = extract_variant_attributes("Ambrane 33W Charger Pack of 2", {})
    assert v1.get("pack") == "1" and v2.get("pack") == "2"
    decision = evaluate_match(
        brand_a="Ambrane", title_a="Ambrane 33W Charger", attrs_a={}, gtin_a=None, model_a=None,
        brand_b="Ambrane", title_b="Ambrane 33W Charger Pack of 2", attrs_b={}, gtin_b=None, model_b=None,
    )
    assert decision.decision == "new"


def test_gtin_match_merges():
    decision = evaluate_match(
        brand_a="Sony", title_a="Sony WH-CH520 Wireless Headphones", attrs_a={}, gtin_a="4548736131931", model_a=None,
        brand_b="Sony", title_b="Sony WH-CH520 On-Ear Bluetooth Headset", attrs_b={}, gtin_b="4548736131931", model_b=None,
    )
    assert decision.decision == "merge" and decision.confidence >= 0.98


def test_different_brands_never_merge():
    decision = evaluate_match(
        brand_a="boAt", title_a="boAt Rockerz 550 Headphones", attrs_a={}, gtin_a=None, model_a=None,
        brand_b="Zebronics", title_b="Zebronics Rockerz 550 Headphones", attrs_b={}, gtin_b=None, model_b=None,
    )
    assert decision.decision == "new"


def test_uncertain_match_goes_to_review():
    decision = evaluate_match(
        brand_a="TestCo", title_a="TestCo Beta Bluetooth Speaker 20W Black", attrs_a={}, gtin_a=None, model_a=None,
        brand_b="TestCo", title_b="TestCo Beta Bluetooth Speaker 20W Blue", attrs_b={}, gtin_b=None, model_b=None,
    )
    assert decision.decision == "review"
    assert 0.78 <= decision.confidence < 0.95


def test_variant_key_is_stable():
    attrs = extract_variant_attributes("boAt Rockerz 550", {"colour": "black", "size": "free"})
    assert variant_key(attrs) == variant_key(dict(attrs))
    assert "colour=black" in variant_key(attrs)
