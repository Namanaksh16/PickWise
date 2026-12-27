"""DEMO MODE seed catalog — clearly labelled synthetic data.

All products, prices, ratings and reviews below are synthetic examples for
development and interface testing. They are not real listings or real reviews.
Live mode never uses this module.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any

DEMO_RETAILERS: list[dict[str, Any]] = [
    {"name": "Amazon (Demo)", "slug": "amazon-demo", "website_url": "https://www.amazon.in/"},
    {"name": "Flipkart (Demo)", "slug": "flipkart-demo", "website_url": "https://www.flipkart.com/"},
    {"name": "Croma (Demo)", "slug": "croma-demo", "website_url": "https://www.croma.com/"},
    {"name": "Reliance Digital (Demo)", "slug": "reliance-digital-demo", "website_url": "https://www.reliancedigital.in/"},
    {"name": "Myntra (Demo)", "slug": "myntra-demo", "website_url": "https://www.myntra.com/"},
    {"name": "Ajio (Demo)", "slug": "ajio-demo", "website_url": "https://www.ajio.com/"},
]

CATEGORY_DEFS: list[dict[str, Any]] = [
    {
        "slug": "earbuds", "name": "Earbuds", "icon": "earbuds", "image": "/images/earbuds.svg",
        "description": "True wireless earbuds for music, calls and gaming.",
        "search_keywords": ["earbuds", "tws", "earphone", "buds", "true wireless"],
        "scoring_criteria": ["sound", "bass", "microphone", "battery", "connectivity", "latency", "noise_cancellation", "comfort", "durability", "value"],
        "average_rating": 4.15, "retailers": ["amazon-demo", "flipkart-demo", "croma-demo", "reliance-digital-demo"],
    },
    {
        "slug": "headphones", "name": "Headphones", "icon": "headphones", "image": "/images/headphones.svg",
        "description": "Over-ear and on-ear wireless headphones.",
        "search_keywords": ["headphones", "headset", "over ear", "wireless headphones"],
        "scoring_criteria": ["sound", "bass", "comfort", "noise_cancellation", "latency", "battery", "build", "microphone", "value"],
        "average_rating": 4.2, "retailers": ["amazon-demo", "flipkart-demo", "croma-demo", "reliance-digital-demo"],
    },
    {
        "slug": "charger", "name": "Chargers", "icon": "zap", "image": "/images/charger.svg",
        "description": "Fast chargers for phones, tablets and laptops.",
        "search_keywords": ["charger", "fast charger", "adapter", "gan", "65w"],
        "scoring_criteria": ["charging", "compatibility", "heating", "build", "compatibility", "durability", "value"],
        "average_rating": 4.3, "retailers": ["amazon-demo", "flipkart-demo", "croma-demo", "reliance-digital-demo"],
    },
    {
        "slug": "tshirt", "name": "T-Shirts", "icon": "shirt", "image": "/images/tshirt.svg",
        "description": "Cotton and oversized T-shirts for everyday wear.",
        "search_keywords": ["t-shirt", "tshirt", "tee", "cotton t shirt", "oversized t shirt"],
        "scoring_criteria": ["fabric", "comfort", "fit_accuracy", "stitching", "colour_accuracy", "shrinkage", "durability", "value"],
        "average_rating": 4.15, "retailers": ["amazon-demo", "flipkart-demo", "myntra-demo", "ajio-demo"],
    },
    {
        "slug": "shirt", "name": "Shirts", "icon": "shirt", "image": "/images/shirt.svg",
        "description": "Cotton and linen shirts for office and summer.",
        "search_keywords": ["shirt", "cotton shirt", "formal shirt", "casual shirt", "linen shirt"],
        "scoring_criteria": ["fabric", "comfort", "fit_accuracy", "stitching", "colour_accuracy", "shrinkage", "durability", "value"],
        "average_rating": 4.2, "retailers": ["amazon-demo", "flipkart-demo", "myntra-demo", "ajio-demo"],
    },
    {
        "slug": "jeans", "name": "Jeans", "icon": "shirt", "image": "/images/jeans.svg",
        "description": "Slim, straight and regular fit denim jeans.",
        "search_keywords": ["jeans", "denim", "slim jeans", "straight fit jeans"],
        "scoring_criteria": ["fabric", "comfort", "fit_accuracy", "stitching", "colour_accuracy", "shrinkage", "durability", "value"],
        "average_rating": 4.15, "retailers": ["amazon-demo", "flipkart-demo", "myntra-demo", "ajio-demo"],
    },
    {
        "slug": "sneakers", "name": "Sneakers", "icon": "footprints", "image": "/images/sneakers.svg",
        "description": "Casual sneakers and running shoes.",
        "search_keywords": ["sneakers", "shoes", "running shoes", "sports shoes"],
        "scoring_criteria": ["comfort", "durability", "design", "fit_accuracy", "fabric", "value"],
        "average_rating": 4.2, "retailers": ["amazon-demo", "flipkart-demo", "myntra-demo", "ajio-demo"],
    },
    {
        "slug": "smartwatch", "name": "Smartwatches", "icon": "watch", "image": "/images/smartwatch.svg",
        "description": "Smartwatches and fitness watches.",
        "search_keywords": ["smartwatch", "smart watch", "fitness watch", "fitness band"],
        "scoring_criteria": ["battery", "design", "compatibility", "comfort", "durability", "fit_accuracy", "value"],
        "average_rating": 4.15, "retailers": ["amazon-demo", "flipkart-demo", "croma-demo", "reliance-digital-demo"],
    },
    {
        "slug": "powerbank", "name": "Power Banks", "icon": "battery-charging", "image": "/images/powerbank.svg",
        "description": "Portable chargers for travel and emergencies.",
        "search_keywords": ["power bank", "powerbank", "portable charger", "battery pack"],
        "scoring_criteria": ["charging", "battery", "durability", "heating", "compatibility", "value"],
        "average_rating": 4.2, "retailers": ["amazon-demo", "flipkart-demo", "croma-demo", "reliance-digital-demo"],
    },
    {
        "slug": "laptop", "name": "Laptops", "icon": "laptop", "image": "/images/laptop.svg",
        "description": "Laptops for coding, study and everyday work.",
        "search_keywords": ["laptop", "notebook", "coding laptop", "student laptop"],
        "scoring_criteria": ["battery", "durability", "compatibility", "comfort", "heating", "value"],
        "average_rating": 4.25, "retailers": ["amazon-demo", "flipkart-demo", "croma-demo"],
    },
    {
        "slug": "speaker", "name": "Speakers", "icon": "speaker", "image": "/images/speaker.svg",
        "description": "Portable and waterproof Bluetooth speakers.",
        "search_keywords": ["speaker", "bluetooth speaker", "portable speaker", "waterproof speaker"],
        "scoring_criteria": ["sound", "bass", "battery", "waterproof", "design", "connectivity", "value"],
        "average_rating": 4.25, "retailers": ["amazon-demo", "flipkart-demo", "croma-demo", "reliance-digital-demo"],
    },
]

# Review phrase pools. `pos` phrases contain positive cues, `neg` phrases contain negative cues.
REVIEW_PHRASES: dict[str, dict[str, list[str]]] = {
    "sound": {
        "pos": ["Sound quality is excellent with rich audio and clear vocals", "Sound quality is great for the price and the tuning is balanced", "Audio sounds clear with good detail in songs"],
        "neg": ["Sound quality is average and some songs sound muffled", "Sound quality is poor with muddy audio at high volume"],
    },
    "bass": {
        "pos": ["Bass is strong and punchy without overpowering the vocals", "Deep bass gives a great thump for party songs", "Strong bass output is impressive at this price"],
        "neg": ["Bass is weak and there is almost no low end", "Bass is average and distorts at high volume"],
    },
    "microphone": {
        "pos": ["Microphone is clear on calls even in a noisy room", "Clear calls on both sides with good microphone quality", "Mic picks up voice clearly during office calls"],
        "neg": ["Microphone is weak and callers said my voice sounds muffled", "Mic quality is poor and outdoor calls are not clear", "Call quality is average because the microphone picks up background noise"],
    },
    "battery": {
        "pos": ["Battery life is excellent and easily lasts a full day", "Battery backup is impressive and lasts all day with ease", "Long battery life means I charge it only twice a week"],
        "neg": ["Battery backup is weak and drops quickly", "Battery life is poor and needs charging every few hours"],
    },
    "connectivity": {
        "pos": ["Bluetooth pairing is quick and the connection is stable", "Connectivity is solid with no disconnects in ten days of use"],
        "neg": ["Connectivity is an issue and bluetooth disconnects randomly", "Bluetooth pairing drops often and the connection is unstable"],
    },
    "latency": {
        "pos": ["Low latency gaming mode works great and audio sync is perfect", "Gaming latency is very low and there is no lag in firefights"],
        "neg": ["Latency is high in gaming and there is a noticeable lag", "Gaming mode still has audio delay and the sync is poor"],
    },
    "noise_cancellation": {
        "pos": ["Active noise cancellation works great and blocks most outside noise", "Noise cancellation is excellent on flights and in traffic", "ANC is strong and cuts out most background noise"],
        "neg": ["Noise cancellation is weak and lets in almost all outside noise", "ANC is average and does not block much noise"],
    },
    "comfort": {
        "pos": ["Very comfortable for long hours with no ear pain", "Comfortable fit and lightweight so I forget I am wearing them", "Comfort is excellent for all day use"],
        "neg": ["Uncomfortable after an hour and ears hurt with long use", "Comfort is poor and the earcups feel tight and painful"],
    },
    "build": {
        "pos": ["Build quality is solid and feels sturdy in hand", "Build quality is great with a premium finish"],
        "neg": ["Build quality is cheap and the plastic case feels flimsy", "Build quality is poor and the hinge feels loose and weak"],
    },
    "charging": {
        "pos": ["Charging speed is fast and charges my phone quickly", "Fast charging works great and fills the battery in under an hour", "Charging is quick and the output is stable"],
        "neg": ["Charging speed is slow and took two hours to fill my phone", "Fast charging does not work properly and it charges slowly"],
    },
    "compatibility": {
        "pos": ["Compatible with my Samsung and iPhone with no issues", "Works great with my phone and supports PPS fast charging", "Compatibility is good across my devices"],
        "neg": ["Not compatible with some phones and drops charging speed", "Compatibility is poor and it does not fast charge my phone"],
    },
    "heating": {
        "pos": ["Adapter stays cool even during fast charging", "It stays cool during use and does not get hot"],
        "neg": ["Heating is a problem and the adapter gets hot during charging", "It gets hot within minutes and heating is disappointing"],
    },
    "fabric": {
        "pos": ["Fabric quality is excellent, soft and breathable cotton", "Fabric is great for summer and feels soft on the skin", "Material quality is good and cotton feels premium"],
        "neg": ["Fabric is thin and the material quality is poor", "Cloth feels cheap and the fabric quality is disappointing"],
    },
    "stitching": {
        "pos": ["Stitching quality is solid and the seams are neat", "Stitching is great with no loose threads after washes"],
        "neg": ["Stitching is weak and threads started coming out", "Stitching quality is average and loose threads were visible"],
    },
    "fit_accuracy": {
        "pos": ["True to size and fits well as per the size chart", "Fit is excellent and exactly as described", "True to size with a comfortable fit"],
        "neg": ["Runs small and the size chart is not accurate", "Fit is poor and runs large compared to the size chart"],
    },
    "colour_accuracy": {
        "pos": ["Colour is exactly as shown in the photos", "Colour is accurate and true to the product images"],
        "neg": ["Colour looks different from the photos and faded after a wash", "Colour is not accurate and looked darker than shown"],
    },
    "shrinkage": {
        "pos": ["No shrinkage after multiple washes and the fabric feels soft", "Washed it three times with no shrinkage"],
        "neg": ["Shrinkage after the first wash is disappointing", "It shrunk after one wash and is now too tight"],
    },
    "durability": {
        "pos": ["Very durable and still works great after six months of use", "Durability is impressive and it lasted a full year without issues", "Build feels durable and reliable for everyday use"],
        "neg": ["Durability is poor and it broke after two months of use", "Not durable, the cable stopped working within weeks"],
    },
    "design": {
        "pos": ["Design looks premium and stylish", "Design is sleek and looks great in hand", "Style and design are excellent for the price"],
        "neg": ["Design looks cheap and the style is outdated", "Design is bulky and not attractive"],
    },

    "value": {
        "pos": ["Value for money is excellent and worth every rupee", "Great value for money at this price, highly recommend", "Worth it at this price and great value"],
        "neg": ["Not worth the price and value for money is poor", "Overpriced and the value for money is disappointing"],
    },
    "lightweight": {
        "pos": ["Lightweight design makes it comfortable to carry all day", "Very lightweight and comfortable to use for hours"],
        "neg": ["It feels heavy and not lightweight for long use"],
    },
    "waterproof": {
        "pos": ["Waterproof build survived rain and sweat without any issue", "IPX rating is accurate and it works great near water", "Water resistance is good and it survived a water splash"],
        "neg": ["Not waterproof in practice and stopped working after rain", "Water resistance is weak and moisture got inside"],
    },
}

QUALITY_ASPECTS = {"durability", "build", "heating", "stitching", "shrinkage", "fabric"}


def P(
    name: str,
    brand: str,
    price: float,
    mrp: float,
    rating: float,
    rating_count: int,
    good: list[str],
    bad: list[str],
    features: list[str],
    specs: dict[str, str],
    attrs: dict[str, str] | None = None,
    use_cases: list[str] | None = None,
    expert: float | None = None,
    suspicious: bool = False,
    model: str | None = None,
) -> dict[str, Any]:
    return {
        "name": name, "brand": brand, "price": float(price), "mrp": float(mrp), "rating": rating,
        "rating_count": rating_count, "good": good, "bad": bad, "features": features, "specs": specs,
        "attributes": attrs or {}, "use_cases": use_cases or [], "expert_score": expert,
        "suspicious": suspicious, "model_number": model,
    }


BLUEPRINTS: dict[str, list[dict[str, Any]]] = {
    "earbuds": [
        P("boAt Airdopes 141", "boAt", 1299, 2999, 4.1, 152000, ["battery", "bass", "value"], ["microphone", "build"],
          ["40H playtime", "ENx noise cancellation for calls", "BEAST low latency gaming mode", "IPX4 sweat resistance", "11mm drivers strong bass"],
          {"Playtime": "Up to 40 hours with case", "Driver": "8mm dynamic", "Charging": "Type-C, 10 min = 75 min playback", "Water resistance": "IPX4", "Latency": "60ms BEAST mode", "Bluetooth": "v5.2"},
          use_cases=["gaming", "music", "calling", "travelling"], expert=0.72, model="Airdopes 141"),
        P("Realme Buds T110", "Realme", 1499, 2499, 4.2, 48000, ["battery", "bass", "value"], ["microphone", "connectivity"],
          ["AI ENC clear calls", "38H total playback", "IPX5 water resistance", "11mm bass boost driver", "low latency gaming 88ms"],
          {"Playtime": "Up to 38 hours with case", "Driver": "11mm", "Water resistance": "IPX5", "Latency": "88ms gaming mode", "Bluetooth": "v5.4"},
          use_cases=["gaming", "music", "calling"], model="RMA2120"),
        P("Boult Z40", "Boult", 1399, 4999, 4.0, 21600, ["battery", "waterproof", "bass"], ["comfort", "latency"],
          ["45H playtime", "IPX5 waterproof", "Zen Mode with no low latency distraction", "strong bass", "ENC mic"],
          {"Playtime": "Up to 45 hours with case", "Water resistance": "IPX5", "Driver": "10mm", "Bluetooth": "v5.3"},
          use_cases=["music", "travelling", "outdoor"], model="Z40"),
        P("Noise Buds N1", "Noise", 1799, 3999, 4.1, 12400, ["noise_cancellation", "battery", "value"], ["microphone", "comfort"],
          ["active noise cancellation up to 25dB", "45H playtime", "quad mic ENC", "low latency gaming", "IPX5 water resistance"],
          {"Playtime": "Up to 45 hours with case", "ANC": "Up to 25dB", "Mics": "4 mic ENC", "Water resistance": "IPX5"},
          use_cases=["travelling", "music", "calling"], model="Buds N1"),
        P("Sony WF-C510", "Sony", 3999, 4999, 4.4, 3200, ["sound", "comfort", "durability"], ["microphone", "battery"],
          ["compact lightweight design", "clear calls", "20H battery", "IPX4 water resistance", "multipoint bluetooth"],
          {"Playtime": "Up to 20 hours with case", "Weight": "4.6g per bud", "Water resistance": "IPX4", "Bluetooth": "v5.3 multipoint"},
          use_cases=["music", "calling", "travelling"], expert=0.82, model="WF-C510"),
        P("JBL Tune Buds", "JBL", 4499, 6999, 4.3, 5800, ["bass", "noise_cancellation", "battery"], ["comfort", "latency"],
          ["active noise cancellation", "30H battery", "JBL Pure Bass sound", "4 mics for clear calls", "IP54 water resistant"],
          {"Playtime": "Up to 30 hours with case", "ANC": "Yes", "Water resistance": "IP54", "Driver": "10mm"},
          use_cases=["music", "travelling", "calling"], expert=0.84, model="Tune Buds"),
        P("Mivi DuoPods A25", "Mivi", 899, 1999, 4.0, 86000, ["battery", "value"], ["build", "microphone"],
          ["45H playtime", "13mm drivers strong bass", "ENC mic", "IPX5 water resistance", "made in India"],
          {"Playtime": "Up to 45 hours with case", "Driver": "13mm", "Water resistance": "IPX5"},
          use_cases=["music", "gaming"], model="DuoPods A25"),
        P("OnePlus Nord Buds 3", "OnePlus", 1999, 2799, 4.2, 9800, ["bass", "latency", "noise_cancellation"], ["microphone", "comfort"],
          ["12.4mm titanium driver", "ANC up to 25dB", "30H battery", "IP55 waterproof", "low latency gaming mode"],
          {"Playtime": "Up to 30 hours with case", "ANC": "Up to 25dB", "Driver": "12.4mm", "Water resistance": "IP55"},
          use_cases=["gaming", "music", "travelling"], expert=0.8, model="Nord Buds 3"),
    ],
    "headphones": [
        P("boAt Rockerz 450", "boAt", 1299, 3990, 4.1, 72000, ["battery", "value"], ["build", "comfort"],
          ["15H playback", "40mm drivers", "padded earcups", "wireless bluetooth 5.0", "built-in mic"],
          {"Playback": "Up to 15 hours", "Driver": "40mm", "Bluetooth": "v5.0", "Charging": "Micro USB"},
          use_cases=["music", "study"], model="Rockerz 450"),
        P("JBL Tune 510BT", "JBL", 2499, 3999, 4.3, 31000, ["bass", "battery", "comfort"], ["microphone", "noise_cancellation"],
          ["JBL Pure Bass sound", "40H battery", "fast charge 5 min = 2H", "lightweight foldable", "built-in mic"],
          {"Playback": "Up to 40 hours", "Driver": "32mm", "Fast charge": "5 min = 2 hours", "Weight": "160g"},
          use_cases=["music", "travelling", "study"], expert=0.76, model="Tune 510BT"),
        P("Sony WH-CH520", "Sony", 3999, 5990, 4.4, 14800, ["battery", "comfort", "sound"], ["build", "noise_cancellation"],
          ["DSEE sound", "50H battery", "quick charging", "multipoint connection", "lightweight comfort"],
          {"Playback": "Up to 50 hours", "Fast charge": "3 min = 1.5 hours", "Weight": "147g", "Bluetooth": "v5.2 multipoint"},
          use_cases=["study", "travelling", "calling", "music"], expert=0.8, model="WH-CH520"),
        P("boAt Rockerz 550", "boAt", 2199, 4990, 4.2, 35000, ["battery", "bass", "comfort"], ["latency", "microphone"],
          ["20H playback", "50mm drivers", "plush earcups", "gaming mode low latency", "ENx mic"],
          {"Playback": "Up to 20 hours", "Driver": "50mm", "Bluetooth": "v5.0", "Gaming mode": "Yes"},
          use_cases=["music", "gaming", "calling"], model="Rockerz 550"),
        P("Sony WH-1000XM4", "Sony", 19999, 29990, 4.7, 5400, ["noise_cancellation", "sound", "comfort", "battery"], ["value", "microphone"],
          ["industry leading noise cancellation", "30H battery", "speak to chat", "multipoint bluetooth", "DSEE Extreme"],
          {"Playback": "Up to 30 hours with ANC", "ANC": "Dual Noise Sensor", "Weight": "254g", "Bluetooth": "v5.0 multipoint"},
          use_cases=["travelling", "music", "calling", "coding"], expert=0.93, model="WH-1000XM4"),
        P("JBL Tune 770NC", "JBL", 5499, 9999, 4.4, 4200, ["noise_cancellation", "battery", "comfort"], ["latency", "microphone"],
          ["adaptive ANC", "70H battery", "JBL Pure Bass", "smart ambient", "multipoint"],
          {"Playback": "Up to 70 hours", "ANC": "Adaptive", "Weight": "220g", "Fast charge": "5 min = 3 hours"},
          use_cases=["travelling", "music", "calling"], expert=0.85, model="Tune 770NC"),
        P("Zebronics Zeb-Thunder", "Zebronics", 799, 1499, 3.9, 41000, ["value", "battery"], ["build", "comfort"],
          ["headset with mic", "25H playback", "foldable design", "40mm drivers", "AUX support"],
          {"Playback": "Up to 25 hours", "Driver": "40mm", "Weight": "190g"},
          use_cases=["study", "calling"], model="Zeb-Thunder"),
        P("boAt Rockerz 480", "boAt", 1999, 5990, 4.0, 8800, ["battery", "latency", "design"], ["microphone", "comfort"],
          ["RGB LEDs gaming design", "low latency gaming mode", "40H playback", "40mm drivers", "ENx mic"],
          {"Playback": "Up to 40 hours", "Driver": "40mm", "Gaming mode": "40ms low latency", "RGB": "Yes"},
          use_cases=["gaming", "music", "calling"], model="Rockerz 480"),
    ],
    "charger": [
        P("Samsung 25W Super Fast Charger", "Samsung", 999, 1699, 4.5, 9600, ["charging", "compatibility"], ["heating", "build"],
          ["25W super fast charging", "USB Type-C", "PD 3.0 and PPS protocol", "compact design", "1 year warranty"],
          {"Output": "25W", "Port": "USB Type-C", "Protocols": "PD 3.0, PPS", "Warranty": "1 year"},
          attrs={"wattage": "25w", "colour": "white", "ports": "1"}, use_cases=["calling", "travelling"], expert=0.8, model="EP-TA800"),
        P("Anker Nano II 65W GaN Charger", "Anker", 4299, 5999, 4.6, 2400, ["charging", "compatibility", "build"], ["value", "heating"],
          ["65W GaN II technology", "3 ports USB-C and USB-A", "PD 3.0 PPS support", "foldable pins", "compact portable design"],
          {"Output": "65W", "Ports": "2x USB-C, 1x USB-A", "Protocols": "PD 3.0, PPS, QC 4+", "Warranty": "18 months"},
          attrs={"wattage": "65w", "colour": "black", "ports": "3"}, use_cases=["travelling", "coding"], expert=0.9, model="A2663"),
        P("Portronics Adapto 65W GaN Charger", "Portronics", 1699, 2999, 4.2, 5600, ["charging", "value", "compatibility"], ["heating", "build"],
          ["65W fast charging", "GaN technology", "dual Type-C ports", "PD and QC 3.0", "compact body"],
          {"Output": "65W", "Ports": "2x USB-C", "Protocols": "PD 3.0, QC 3.0", "Warranty": "1 year"},
          attrs={"wattage": "65w", "colour": "white", "ports": "2"}, use_cases=["travelling"], model="POR-1784"),
        P("Ambrane 33W Mini Charger", "Ambrane", 599, 1499, 4.1, 12800, ["charging", "value", "compatibility"], ["build", "heating"],
          ["33W fast charging", "PD 3.0 adapter", "Type-C to Type-C cable included", "compact design", "BIS certified"],
          {"Output": "33W", "Port": "USB Type-C", "Protocols": "PD 3.0, PPS", "Warranty": "1 year"},
          attrs={"wattage": "33w", "colour": "white", "ports": "1"}, use_cases=["travelling"], model="RC-116"),
        P("Samsung 45W Fast Charger", "Samsung", 2799, 3499, 4.4, 3100, ["charging", "compatibility"], ["value", "heating"],
          ["45W super fast charging 2.0", "PPS protocol", "USB Type-C port", "travel adapter", "1 year warranty"],
          {"Output": "45W", "Port": "USB Type-C", "Protocols": "PD 3.0, PPS", "Warranty": "1 year"},
          attrs={"wattage": "45w", "colour": "white", "ports": "1"}, use_cases=["travelling"], model="EP-TA845"),
        P("Mi 67W SonicCharge Adapter", "Xiaomi", 1799, 2499, 4.3, 4200, ["charging", "value"], ["build", "compatibility"],
          ["67W fast charging", "USB-A port", "Mi Turbo Charge", "compact travel design", "6 months warranty"],
          {"Output": "67W", "Port": "USB-A", "Protocols": "Mi Turbo Charge, QC 3.0", "Warranty": "6 months"},
          attrs={"wattage": "67w", "colour": "white", "ports": "1"}, use_cases=["travelling"], model="AD33G"),
        P("Spigen ArcStation 70W GaN Charger", "Spigen", 3499, 4499, 4.5, 900, ["charging", "build", "compatibility"], ["value", "heating"],
          ["70W GaN fast charging", "3 ports dual USB-C", "PD 3.0 PPS", "compact foldable design", "2 year warranty"],
          {"Output": "70W", "Ports": "2x USB-C, 1x USB-A", "Protocols": "PD 3.0, PPS", "Warranty": "2 years"},
          attrs={"wattage": "70w", "colour": "black", "ports": "3"}, use_cases=["travelling", "coding"], model="ACH03716"),
    ],
    "tshirt": [
        P("H&M Oversized Cotton T-shirt", "H&M", 599, 999, 4.2, 4200, ["fabric", "fit_accuracy", "value"], ["shrinkage", "colour_accuracy"],
          ["oversized fit", "100% cotton", "crew neck", "everyday casual wear"],
          {"Fit": "Oversized", "Fabric": "100% cotton", "Neck": "Crew neck", "Wash care": "Machine wash cold"},
          attrs={"colour": "black", "size": "m", "fit": "oversized", "material": "cotton", "gender": "men"},
          use_cases=["summer"], model="HM-TS-01"),
        P("Bewakoof Oversized Black T-shirt", "Bewakoof", 499, 1199, 4.1, 8900, ["value", "design", "comfort"], ["shrinkage", "fabric"],
          ["pure cotton", "oversized fit", "drop shoulder", "black graphic print"],
          {"Fit": "Oversized", "Fabric": "100% cotton", "Sleeve": "Half sleeve", "Pattern": "Graphic print"},
          attrs={"colour": "black", "size": "l", "fit": "oversized", "material": "cotton", "gender": "unisex"},
          use_cases=["summer"], model="BW-TS-89"),
        P("Levi's Logo Cotton T-shirt", "Levi's", 1299, 1999, 4.3, 1500, ["fabric", "build", "durability", "fit_accuracy"], ["value", "shrinkage"],
          ["100% cotton", "regular fit", "chest logo print", "soft handfeel"],
          {"Fit": "Regular", "Fabric": "100% cotton", "Neck": "Round neck"},
          attrs={"colour": "white", "size": "m", "fit": "regular", "material": "cotton", "gender": "men"},
          use_cases=["summer"], model="LEV-TS-22"),
        P("Van Heusen Cotton Casual T-shirt", "Van Heusen", 899, 1499, 4.2, 2200, ["fabric", "colour_accuracy", "comfort"], ["fit_accuracy", "shrinkage"],
          ["cotton rich fabric", "slim fit", "solid colour", "breathable for summer"],
          {"Fit": "Slim", "Fabric": "Cotton rich", "Neck": "Polo collar"},
          attrs={"colour": "navy", "size": "l", "fit": "slim", "material": "cotton", "gender": "men"},
          use_cases=["summer"], model="VH-TS-10"),
        P("Nike Sportswear Cotton T-shirt", "Nike", 1999, 2695, 4.4, 900, ["fabric", "comfort", "design"], ["value", "shrinkage"],
          ["soft cotton jersey", "oversized fit", "embroidered logo", "breathable summer wear"],
          {"Fit": "Oversized", "Fabric": "100% cotton", "Neck": "Crew neck"},
          attrs={"colour": "black", "size": "xl", "fit": "oversized", "material": "cotton", "gender": "unisex"},
          use_cases=["summer"], expert=0.78, model="NIKE-TS-07"),
        P("Campus Sutra Oversized T-shirt", "Campus Sutra", 399, 999, 4.0, 6200, ["value", "comfort", "design"], ["stitching", "shrinkage"],
          ["oversized fit", "cotton blend", "front print", "drop shoulder"],
          {"Fit": "Oversized", "Fabric": "Cotton blend", "Sleeve": "Half sleeve"},
          attrs={"colour": "black", "size": "m", "fit": "oversized", "material": "cotton", "gender": "men"},
          use_cases=["summer"], model="CS-TS-41"),
    ],
    "shirt": [
        P("Van Heusen Cotton Formal Shirt", "Van Heusen", 1499, 2499, 4.3, 3100, ["fabric", "fit_accuracy"], ["stitching", "shrinkage"],
          ["100% cotton", "slim fit", "full sleeves", "formal office wear"],
          {"Fit": "Slim", "Fabric": "100% cotton", "Sleeve": "Full sleeve", "Collar": "Spread collar"},
          attrs={"colour": "white", "size": "m", "fit": "slim", "material": "cotton", "gender": "men"},
          use_cases=["summer", "coding"], model="VH-SH-14"),
        P("Peter England Casual Cotton Shirt", "Peter England", 1299, 2199, 4.2, 5400, ["fabric", "comfort"], ["shrinkage", "colour_accuracy"],
          ["cotton fabric", "regular fit", "button down collar", "casual wear"],
          {"Fit": "Regular", "Fabric": "100% cotton", "Pattern": "Solid"},
          attrs={"colour": "blue", "size": "l", "fit": "regular", "material": "cotton", "gender": "men"},
          use_cases=["summer"], model="PE-SH-31"),
        P("Levi's Linen Blend Shirt", "Levi's", 1999, 2999, 4.3, 800, ["fabric", "comfort", "design"], ["value", "shrinkage"],
          ["linen blend", "regular fit", "breathable summer shirt", "chest pocket"],
          {"Fit": "Regular", "Fabric": "Linen blend", "Sleeve": "Full sleeve"},
          attrs={"colour": "beige", "size": "m", "fit": "regular", "material": "linen", "gender": "men"},
          use_cases=["summer"], model="LEV-SH-05"),
        P("H&M Linen Shirt", "H&M", 1799, 2499, 4.1, 1400, ["fabric", "design"], ["fit_accuracy", "shrinkage"],
          ["100% linen", "relaxed fit", "resort collar", "summer collection"],
          {"Fit": "Relaxed", "Fabric": "100% linen", "Collar": "Resort collar"},
          attrs={"colour": "white", "size": "l", "fit": "relaxed", "material": "linen", "gender": "men"},
          use_cases=["summer"], model="HM-SH-08"),
        P("Arrow Cotton Slim Shirt", "Arrow", 1699, 2899, 4.2, 1200, ["fit_accuracy", "build", "fabric"], ["value", "shrinkage"],
          ["cotton fabric", "slim fit", "stretch comfort", "formal wear"],
          {"Fit": "Slim", "Fabric": "Cotton with stretch", "Cuff": "Button cuff"},
          attrs={"colour": "blue", "size": "m", "fit": "slim", "material": "cotton", "gender": "men"},
          use_cases=["summer", "coding"], model="AR-SH-19"),
        P("Allen Solly Cotton Shirt", "Allen Solly", 1899, 3299, 4.4, 950, ["fabric", "stitching", "fit_accuracy"], ["value", "shrinkage"],
          ["premium cotton", "slim fit", "structured collar", "office and casual"],
          {"Fit": "Slim", "Fabric": "100% cotton", "Wash care": "Machine wash"},
          attrs={"colour": "white", "size": "l", "fit": "slim", "material": "cotton", "gender": "men"},
          use_cases=["summer"], model="AS-SH-03"),
    ],
    "jeans": [
        P("Levi's 511 Slim Fit Jeans", "Levi's", 2999, 4299, 4.4, 3600, ["fabric", "fit_accuracy", "durability"], ["value", "colour_accuracy"],
          ["slim fit", "stretch denim", "mid rise", "classic 5 pocket"],
          {"Fit": "Slim", "Fabric": "Cotton elastane stretch denim", "Rise": "Mid rise", "Closure": "Button and zip"},
          attrs={"colour": "blue", "size": "32", "fit": "slim", "material": "denim", "gender": "men"},
          use_cases=["summer"], expert=0.8, model="04511-1115"),
        P("Wrangler Lasered Slim Jeans", "Wrangler", 1499, 2799, 4.2, 4100, ["fabric", "value"], ["fit_accuracy", "colour_accuracy"],
          ["slim fit", "whiskered wash", "stretch denim", "everyday wear"],
          {"Fit": "Slim", "Fabric": "Cotton polyester stretch", "Rise": "Mid rise"},
          attrs={"colour": "blue", "size": "32", "fit": "slim", "material": "denim", "gender": "men"},
          use_cases=["summer"], model="WR-JN-21"),
        P("Lee Slim Fit Jeans", "Lee", 1799, 2999, 4.3, 2200, ["comfort", "fit_accuracy", "fabric"], ["colour_accuracy", "shrinkage"],
          ["slim fit", "stretch denim", "soft handfeel", "clean look"],
          {"Fit": "Slim", "Fabric": "Cotton lycra blend", "Rise": "Mid rise"},
          attrs={"colour": "black", "size": "30", "fit": "slim", "material": "denim", "gender": "men"},
          use_cases=["summer"], model="LEE-JN-12"),
        P("Spykar Skinny Fit Jeans", "Spykar", 1299, 2299, 4.0, 1300, ["value", "fit_accuracy"], ["fabric", "durability"],
          ["skinny fit", "stretch denim", "faded wash", "low rise"],
          {"Fit": "Skinny", "Fabric": "Cotton spandex", "Rise": "Low rise"},
          attrs={"colour": "blue", "size": "30", "fit": "skinny", "material": "denim", "gender": "men"},
          use_cases=["summer"], model="SP-JN-09"),
        P("Pepe Jeans Regular Fit Jeans", "Pepe Jeans", 1999, 3499, 4.2, 900, ["fabric", "comfort", "durability"], ["value", "shrinkage"],
          ["regular fit", "heavy cotton denim", "mid rise", "five pocket styling"],
          {"Fit": "Regular", "Fabric": "Cotton denim", "Rise": "Mid rise"},
          attrs={"colour": "blue", "size": "34", "fit": "regular", "material": "denim", "gender": "men"},
          use_cases=["summer"], model="PJ-JN-33"),
        P("Numero Uno Straight Fit Jeans", "Numero Uno", 1599, 2599, 4.1, 700, ["value", "fabric"], ["stitching", "colour_accuracy"],
          ["straight fit", "mid blue wash", "stretch denim", "casual style"],
          {"Fit": "Straight", "Fabric": "Cotton stretch denim"},
          attrs={"colour": "blue", "size": "32", "fit": "straight", "material": "denim", "gender": "men"},
          use_cases=["summer"], model="NU-JN-18"),
    ],
    "sneakers": [
        P("Puma Smashic Sneakers", "Puma", 2199, 3999, 4.3, 4200, ["comfort", "design", "durability"], ["value", "fit_accuracy"],
          ["casual sneakers", "padded sockliner", "rubber outsole", "lace-up closure"],
          {"Style": "Casual sneakers", "Upper": "Synthetic leather", "Sole": "Rubber", "Closure": "Lace-up"},
          attrs={"colour": "white", "size": "9", "material": "leather", "gender": "men"}, use_cases=["summer", "running"], model="380367"),
        P("Nike Revolution 7 Running Shoes", "Nike", 2799, 3995, 4.4, 3800, ["comfort", "durability"], ["value", "fit_accuracy"],
          ["running shoes", "foam midsole", "breathable mesh upper", "rubber traction outsole"],
          {"Style": "Running", "Upper": "Engineered mesh", "Sole": "Foam with rubber pods", "Weight": "285g"},
          attrs={"colour": "black", "size": "9", "material": "mesh", "gender": "men"}, use_cases=["running", "gym"], expert=0.82, model="FB2207"),
        P("Campus First Running Shoes", "Campus", 1299, 1999, 4.1, 12000, ["value", "comfort", "lightweight"], ["durability", "fabric"],
          ["running shoes", "lightweight EVA sole", "mesh upper", "cushioned insole"],
          {"Style": "Running", "Upper": "Mesh", "Sole": "EVA", "Weight": "240g"},
          attrs={"colour": "blue", "size": "8", "material": "mesh", "gender": "men"}, use_cases=["running", "gym"], model="CMP-11"),
        P("Adidas Grand Court Sneakers", "Adidas", 2999, 4499, 4.3, 2600, ["design", "durability", "comfort"], ["value", "comfort"],
          ["classic tennis-inspired sneakers", "leather upper", "rubber cupsole", "padded collar"],
          {"Style": "Casual sneakers", "Upper": "Synthetic leather", "Sole": "Rubber cupsole"},
          attrs={"colour": "white", "size": "10", "material": "leather", "gender": "unisex"}, use_cases=["summer"], model="B42267"),
        P("Bata Ripple Sneakers", "Bata", 1499, 2499, 4.1, 2200, ["value", "comfort"], ["durability", "fit_accuracy"],
          ["casual sneakers", "memory foam insole", "slip resistant sole", "easy slip-on"],
          {"Style": "Casual sneakers", "Upper": "Mesh and synthetic", "Sole": "EVA"},
          attrs={"colour": "grey", "size": "9", "material": "mesh", "gender": "men"}, use_cases=["summer"], model="BT-551"),
        P("Red Tape Casual Sneakers", "Red Tape", 1899, 2999, 4.2, 1900, ["comfort", "design"], ["durability", "stitching"],
          ["casual sneakers", "cushioned footbed", "retro design", "textile upper"],
          {"Style": "Casual sneakers", "Upper": "Textile", "Sole": "Rubber"},
          attrs={"colour": "black", "size": "9", "material": "canvas", "gender": "men"}, use_cases=["summer"], model="RT-SN-44"),
    ],
    "smartwatch": [
        P("Noise ColorFit Pro 5", "Noise", 4499, 8999, 4.2, 6800, ["battery", "design", "value"], ["compatibility", "durability"],
          ["1.85 inch AMOLED display", "Bluetooth calling", "7 day battery", "100+ sports modes", "IP68 waterproof"],
          {"Display": "1.85 inch AMOLED", "Battery": "Up to 7 days", "Water resistance": "IP68", "Calling": "Bluetooth calling"},
          attrs={"colour": "black"}, use_cases=["running", "gym"], model="ColorFit Pro 5"),
        P("Fire-Boltt Ninja Call Pro Plus", "Fire-Boltt", 1799, 6999, 4.0, 15000, ["value", "battery", "design"], ["durability", "compatibility"],
          ["1.83 inch display", "Bluetooth calling", "120 sports modes", "7 day battery", "IP67"],
          {"Display": "1.83 inch", "Battery": "Up to 7 days", "Water resistance": "IP67"},
          attrs={"colour": "black"}, use_cases=["gym"], model="Ninja Call Pro Plus"),
        P("boAt Wave Call 2", "boAt", 1999, 5990, 4.1, 9800, ["battery", "design", "value"], ["compatibility", "durability"],
          ["1.83 inch HD display", "Bluetooth calling", "7 day battery", "IP68", "100 sports modes"],
          {"Display": "1.83 inch HD", "Battery": "Up to 7 days", "Water resistance": "IP68"},
          attrs={"colour": "blue"}, use_cases=["gym", "running"], model="Wave Call 2"),
        P("Samsung Galaxy Fit 3", "Samsung", 3999, 4999, 4.4, 2200, ["battery", "comfort", "compatibility"], ["durability", "value"],
          ["1.6 inch AMOLED display", "13 day battery", "100+ workouts", "Galaxy AI health tracking"],
          {"Display": "1.6 inch AMOLED", "Battery": "Up to 13 days", "Water resistance": "5ATM + IP68"},
          attrs={"colour": "silver"}, use_cases=["running", "gym"], expert=0.85, model="SM-R390"),
        P("Apple Watch SE (2nd Gen)", "Apple", 24999, 29900, 4.6, 1400, ["design", "durability", "compatibility"], ["battery", "value"],
          ["retina OLED display", "18 hour battery", "crash detection", "fitness tracking"],
          {"Display": "Retina OLED", "Battery": "Up to 18 hours", "Water resistance": "50m"},
          attrs={"colour": "black"}, use_cases=["running", "gym", "coding"], expert=0.9, model="MRE03"),
        P("Fastrack Reflex Play", "Fastrack", 2999, 4999, 4.1, 1300, ["design", "value"], ["battery", "durability"],
          ["1.3 inch AMOLED display", "BT calling", "7 day battery", "100 sports modes"],
          {"Display": "1.3 inch AMOLED", "Battery": "Up to 7 days", "Water resistance": "IP68"},
          attrs={"colour": "black"}, use_cases=["gym"], model="38072PP01"),
        P("Redmi Watch 5 Active", "Xiaomi", 1999, 3999, 4.2, 3400, ["battery", "value", "design"], ["compatibility", "durability"],
          ["2 inch LCD display", "18 day battery", "Bluetooth calling", "IPX8"],
          {"Display": "2 inch LCD", "Battery": "Up to 18 days", "Water resistance": "IPX8"},
          attrs={"colour": "black"}, use_cases=["gym", "running"], model="Redmi Watch 5 Active"),
        P("Amazfit Bip 5", "Amazfit", 2499, 4999, 4.3, 1700, ["battery", "design", "value"], ["compatibility", "durability"],
          ["1.91 inch display", "10 day battery", "BT calling", "120+ sports modes"],
          {"Display": "1.91 inch", "Battery": "Up to 10 days", "Water resistance": "IP68"},
          attrs={"colour": "black"}, use_cases=["gym", "running"], model="Bip 5"),
    ],
    "powerbank": [
        P("Anker 20000mAh Power Bank", "Anker", 3499, 4999, 4.5, 1900, ["battery", "durability", "charging"], ["value", "heating"],
          ["20000mAh capacity", "22.5W fast charging", "USB-C power delivery", "charges 2 devices at once"],
          {"Capacity": "20000mAh", "Output": "22.5W max", "Ports": "1x USB-C, 1x USB-A", "Warranty": "18 months"},
          attrs={"colour": "black", "capacity": "20000mah"}, use_cases=["travelling"], expert=0.88, model="A1287"),
        P("Ambrane 20000mAh Power Bank", "Ambrane", 1299, 2499, 4.1, 11000, ["battery", "value"], ["durability", "charging"],
          ["20000mAh capacity", "22.5W fast charging", "triple output", "BIS certified"],
          {"Capacity": "20000mAh", "Output": "22.5W max", "Ports": "1x USB-C, 2x USB-A"},
          attrs={"colour": "black", "capacity": "20000mah"}, use_cases=["travelling"], model="PP-20000"),
        P("Mi Power Bank 3i 20000mAh", "Xiaomi", 1799, 2999, 4.3, 8200, ["battery", "charging", "value"], ["durability", "heating"],
          ["20000mAh capacity", "18W fast charging", "three ports", "low power mode for earbuds"],
          {"Capacity": "20000mAh", "Output": "18W max", "Ports": "2x USB-A, 1x USB-C"},
          attrs={"colour": "black", "capacity": "20000mah"}, use_cases=["travelling"], model="3i 20000"),
        P("Portronics Luxcell 10000mAh", "Portronics", 999, 1999, 4.1, 4300, ["value", "design", "battery"], ["durability", "charging"],
          ["10000mAh capacity", "20W PD fast charging", "slim design", "USB-C input and output"],
          {"Capacity": "10000mAh", "Output": "20W max", "Ports": "1x USB-C, 1x USB-A"},
          attrs={"colour": "white", "capacity": "10000mah"}, use_cases=["travelling"], model="Luxcell 10K"),
        P("Samsung 10000mAh Battery Pack", "Samsung", 2199, 2999, 4.4, 1300, ["durability", "compatibility", "battery"], ["value", "heating"],
          ["10000mAh capacity", "25W super fast charging", "USB-C PD", "slim portable body"],
          {"Capacity": "10000mAh", "Output": "25W max", "Ports": "1x USB-C", "Warranty": "1 year"},
          attrs={"colour": "beige", "capacity": "10000mah"}, use_cases=["travelling"], model="EB-P3400"),
        P("Spigen ArcHybrid 20000mAh", "Spigen", 3999, 5499, 4.4, 600, ["durability", "charging", "battery"], ["value", "heating"],
          ["20000mAh capacity", "30W USB-C PD fast charging", "digital display", "pass-through charging"],
          {"Capacity": "20000mAh", "Output": "30W max", "Ports": "2x USB-C, 1x USB-A", "Warranty": "2 years"},
          attrs={"colour": "black", "capacity": "20000mah"}, use_cases=["travelling"], model="ACH02616"),
        P("boAt EnergyShroom 10000mAh", "boAt", 799, 1999, 3.9, 6800, ["value", "design", "battery"], ["durability", "charging"],
          ["10000mAh capacity", "20W fast charging", "compact body", "LED indicators"],
          {"Capacity": "10000mAh", "Output": "20W max", "Ports": "1x USB-C, 1x USB-A"},
          attrs={"colour": "blue", "capacity": "10000mah"}, use_cases=["travelling"], model="ES-10K"),
    ],
    "laptop": [
        P("Lenovo IdeaPad Slim 3", "Lenovo", 44990, 58990, 4.3, 1500, ["battery", "value", "durability"], ["heating", "design"],
          ["AMD Ryzen 5 processor", "16GB RAM", "512GB SSD", "15.6 inch FHD display", "Windows 11 with MS Office"],
          {"Processor": "AMD Ryzen 5 7520U", "RAM": "16GB LPDDR5", "Storage": "512GB SSD", "Display": "15.6 inch FHD", "OS": "Windows 11"},
          attrs={"colour": "grey", "storage": "512gb", "ram": "16gb"}, use_cases=["coding", "study"], expert=0.82, model="82XQ00DEIN"),
        P("HP 15s Ryzen 5 Laptop", "HP", 49990, 62999, 4.2, 1200, ["battery", "value", "durability"], ["heating", "design"],
          ["AMD Ryzen 5 processor", "16GB RAM", "512GB SSD", "15.6 inch FHD anti glare display", "Windows 11"],
          {"Processor": "AMD Ryzen 5 7520U", "RAM": "16GB", "Storage": "512GB SSD", "Display": "15.6 inch FHD", "OS": "Windows 11"},
          attrs={"colour": "silver", "storage": "512gb", "ram": "16gb"}, use_cases=["coding", "study"], model="15s-fq5328TU"),
        P("Dell Inspiron 15 3530", "Dell", 52990, 67990, 4.1, 900, ["durability", "design"], ["value", "heating"],
          ["Intel Core i5 processor", "16GB RAM", "512GB SSD", "15.6 inch FHD display", "Windows 11"],
          {"Processor": "Intel Core i5-1334U", "RAM": "16GB", "Storage": "512GB SSD", "Display": "15.6 inch FHD", "OS": "Windows 11"},
          attrs={"colour": "black", "storage": "512gb", "ram": "16gb"}, use_cases=["coding", "study"], model="i3530-2X0P2"),
        P("Asus Vivobook 15", "Asus", 54990, 69990, 4.3, 1800, ["value", "comfort", "durability"], ["battery", "heating"],
          ["Intel Core i5 processor", "16GB RAM", "512GB SSD", "15.6 inch FHD display", "Windows 11"],
          {"Processor": "Intel Core i5-1235U", "RAM": "16GB", "Storage": "512GB SSD", "Display": "15.6 inch FHD", "OS": "Windows 11"},
          attrs={"colour": "silver", "storage": "512gb", "ram": "16gb"}, use_cases=["coding", "study"], expert=0.78, model="X1504ZA-NJ322WS"),
        P("Acer Aspire 3", "Acer", 39990, 49999, 4.0, 1100, ["value", "battery"], ["durability", "heating"],
          ["AMD Ryzen 5 processor", "8GB RAM", "512GB SSD", "15.6 inch FHD display", "Windows 11"],
          {"Processor": "AMD Ryzen 5 7520U", "RAM": "8GB", "Storage": "512GB SSD", "Display": "15.6 inch FHD", "OS": "Windows 11"},
          attrs={"colour": "silver", "storage": "512gb", "ram": "8gb"}, use_cases=["study", "coding"], model="A325-0722"),
        P("Lenovo ThinkBook 14", "Lenovo", 59990, 73990, 4.5, 600, ["battery", "durability", "comfort", "compatibility"], ["value", "heating"],
          ["AMD Ryzen 7 processor", "16GB RAM", "512GB SSD", "14 inch FHD display", "backlit keyboard"],
          {"Processor": "AMD Ryzen 7 7730U", "RAM": "16GB", "Storage": "512GB SSD", "Display": "14 inch FHD", "OS": "Windows 11"},
          attrs={"colour": "grey", "storage": "512gb", "ram": "16gb"}, use_cases=["coding", "study", "travelling"], expert=0.88, model="21KY",
        ),
    ],
    "speaker": [
        P("JBL Go 3", "JBL", 2499, 3999, 4.5, 22000, ["sound", "waterproof", "design"], ["battery", "value"],
          ["JBL Pro Sound", "IP67 waterproof", "5 hour playtime", "sleek portable design"],
          {"Output": "4.2W", "Battery": "Up to 5 hours", "Water resistance": "IP67", "Weight": "209g"},
          attrs={"colour": "blue", "waterproof": "true"}, use_cases=["travelling", "outdoor", "music"], expert=0.86, model="JBLGO3"),
        P("boAt Stone 1000", "boAt", 2499, 6990, 4.2, 11000, ["battery", "sound", "waterproof"], ["build", "connectivity"],
          ["10W stereo sound", "14 hour battery", "IPX5 water resistance", "carry strap", "AUX and TF card support"],
          {"Output": "10W", "Battery": "Up to 14 hours", "Water resistance": "IPX5"},
          attrs={"colour": "black", "waterproof": "true"}, use_cases=["travelling", "outdoor", "music"], model="Stone 1000"),
        P("Sony SRS-XB100", "Sony", 3999, 4990, 4.4, 3100, ["sound", "waterproof", "design"], ["value", "battery"],
          ["compact portable design", "IP67 waterproof", "16 hour battery", "rich sound with bass", "strap for easy carrying"],
          {"Output": "8W", "Battery": "Up to 16 hours", "Water resistance": "IP67", "Weight": "274g"},
          attrs={"colour": "black", "waterproof": "true"}, use_cases=["travelling", "outdoor", "music"], expert=0.8, model="SRS-XB100"),
        P("Xiaomi Sound Outdoor Speaker", "Xiaomi", 2999, 4499, 4.3, 1800, ["sound", "battery", "waterproof"], ["value", "build"],
          ["30W output", "12 hour battery", "IP67 waterproof", "dual pairing stereo sound"],
          {"Output": "30W", "Battery": "Up to 12 hours", "Water resistance": "IP67"},
          attrs={"colour": "black", "waterproof": "true"}, use_cases=["travelling", "outdoor", "music"], model="Sound Outdoor"),
        P("Portronics SoundDrum 1", "Portronics", 1999, 3999, 4.1, 5300, ["value", "battery", "sound"], ["build", "waterproof"],
          ["12W output", "10 hour battery", "TWS pairing", "compact design"],
          {"Output": "12W", "Battery": "Up to 10 hours", "Water resistance": "IPX5"},
          attrs={"colour": "black", "waterproof": "true"}, use_cases=["travelling", "music"], model="SoundDrum 1"),
        P("Zebronics Zeb-Splash", "Zebronics", 899, 1999, 3.9, 14000, ["value", "battery"], ["sound", "build", "waterproof"],
          ["5W output", "8 hour battery", "IPX5 splash proof", "built-in mic", "compact body"],
          {"Output": "5W", "Battery": "Up to 8 hours", "Water resistance": "IPX5"},
          attrs={"colour": "red", "waterproof": "true"}, use_cases=["music"], suspicious=True, model="Zeb-Splash"),
        P("Marshall Emberton II", "Marshall", 9999, 11999, 4.7, 900, ["sound", "design", "waterproof"], ["value", "battery"],
          ["True stereophonic sound", "30 hour battery", "IP67 waterproof", "iconic design"],
          {"Output": "20W", "Battery": "Up to 30 hours", "Water resistance": "IP67", "Weight": "700g"},
          attrs={"colour": "black", "waterproof": "true"}, use_cases=["travelling", "outdoor", "music"], expert=0.92, model="Emberton II"),
    ],
}


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def _generate_reviews(product_name: str, good: list[str], bad: list[str], rating: float, rng: random.Random,
                      suspicious: bool, category: str, retailers: list[str], today: datetime) -> list[dict[str, Any]]:
    count = rng.randint(9, 14)
    reviews: list[dict[str, Any]] = []
    dup_text: str | None = None
    for i in range(count):
        if suspicious:
            # Synthetic pattern: duplicated praise, burst dates, only 5-star ratings
            review_rating = 5.0 if rng.random() < 0.9 else 4.0
            if dup_text is None:
                dup_text = (
                    f"{REVIEW_PHRASES[good[0]]['pos'][0]}. {REVIEW_PHRASES[good[1]]['pos'][0] if len(good) > 1 else REVIEW_PHRASES[good[0]]['pos'][1]}. "
                    "Best speaker ever, highly recommend to everyone."
                )
            text = dup_text
            review_date = today - timedelta(days=rng.randint(1, 4))
            verified = True
        else:
            # rating drawn around the product average
            spread = rng.random()
            if rating >= 4.3:
                review_rating = 5.0 if spread < 0.5 else (4.0 if spread < 0.92 else 3.0)
            elif rating >= 4.0:
                review_rating = 5.0 if spread < 0.35 else (4.0 if spread < 0.82 else (3.0 if spread < 0.93 else 2.0))
            else:
                review_rating = 5.0 if spread < 0.2 else (4.0 if spread < 0.55 else (3.0 if spread < 0.75 else 2.0))
            clauses: list[str] = []
            if review_rating >= 4:
                picks = rng.sample(good, k=min(len(good), 2 if rng.random() < 0.7 else 1))
                for j, aspect in enumerate(picks):
                    clause = rng.choice(REVIEW_PHRASES[aspect]["pos"]).capitalize()
                    clauses.append(clause if j == 0 else clause[0].lower() + clause[1:])
                if bad and rng.random() < 0.55:
                    aspect = rng.choice(bad)
                    clause = rng.choice(REVIEW_PHRASES[aspect]["neg"])
                    clauses.append(("but " if clauses else "") + clause[0].lower() + clause[1:])
                if rng.random() < 0.35:
                    clauses.append(rng.choice(REVIEW_PHRASES["value"]["pos"]))
            elif review_rating == 3:
                aspect = rng.choice(good)
                clauses.append(rng.choice(REVIEW_PHRASES[aspect]["pos"]))
                if bad:
                    b = rng.choice(bad)
                    clauses.append(rng.choice(REVIEW_PHRASES[b]["neg"]))
                clauses.append("Overall an average product at this price")
                clauses = [clauses[0][0].upper() + clauses[0][1:]] + [c[0].lower() + c[1:] for c in clauses[1:]]
            else:
                aspect = rng.choice(bad) if bad else rng.choice(good)
                clauses.append(rng.choice(REVIEW_PHRASES[aspect]["neg"]).capitalize())
                if bad and rng.random() < 0.5:
                    other = rng.choice([b for b in bad if b != aspect] or bad)
                    clause = rng.choice(REVIEW_PHRASES[other]["neg"])
                    clauses.append(clause[0].lower() + clause[1:])
            text = ". ".join(c.rstrip(".") for c in clauses) + "."
            review_date = today - timedelta(days=rng.randint(2, 320))
            verified = rng.random() < 0.7

        if review_rating >= 4.5:
            title = rng.choice(["Excellent product", "Highly recommended", "Loved it", "Great buy"])
        elif review_rating >= 4:
            title = rng.choice(["Really good", "Good product", "Worth buying", "Nice quality"])
        elif review_rating >= 3:
            title = rng.choice(["Decent for the price", "Okay product", "Average"])
        else:
            title = rng.choice(["Disappointed", "Not worth it", "Below expectations"])
        if suspicious:
            title = "Best speaker ever"
        source = retailers[i % len(retailers)]
        reviews.append({
            "external_id": f"{product_name}-{i}"[:150],
            "source": source,
            "author_label": "Verified Buyer" if verified else "Customer",
            "rating": review_rating,
            "title": title,
            "text": text,
            "verified_purchase": verified,
            "review_date": _iso(review_date),
            "language": "en",
            "is_synthetic": True,
        })
    return reviews


def build_demo_catalog() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (categories, products). Products include offers, price_history and reviews."""
    today = datetime.utcnow().replace(hour=12, minute=0, second=0, microsecond=0)
    categories: list[dict[str, Any]] = []
    products: list[dict[str, Any]] = []
    retailer_names = {r["slug"]: r["name"] for r in DEMO_RETAILERS}

    idx = 0
    for cdef in CATEGORY_DEFS:
        categories.append({
            "slug": cdef["slug"], "name": cdef["name"], "description": cdef["description"], "icon": cdef["icon"],
            "search_keywords": cdef["search_keywords"], "scoring_criteria": cdef["scoring_criteria"],
            "average_rating": cdef["average_rating"],
        })
        for bp in BLUEPRINTS[cdef["slug"]]:
            idx += 1
            rng = random.Random(7000 + idx)
            name_part = bp["name"].lower().replace("'", "").replace("(", "").replace(")", "").replace(" ", "-")
            slug = "".join(ch for ch in f"demo-{cdef['slug']}-{name_part}" if ch.isalnum() or ch in "-_")[:200]
            retailer_slugs = cdef["retailers"]
            n_offers = rng.choice([2, 3, 3])
            chosen = rng.sample(retailer_slugs, k=min(n_offers, len(retailer_slugs)))
            # make sure the base listing price is available on at least one retailer
            offers: list[dict[str, Any]] = []
            history: list[dict[str, Any]] = []
            base_price = bp["price"]
            for oi, rslug in enumerate(chosen):
                if oi == 0:
                    price = base_price
                else:
                    delta = rng.choice([-80, -49, 0, 60, 120, 199])
                    price = max(99.0, round((base_price + delta) * 1.0))
                mrp = bp["mrp"] if oi == 0 else round(bp["mrp"] * rng.uniform(0.97, 1.05), 0)
                shipping = 0 if rng.random() < 0.75 else rng.choice([25, 49, 59])
                r_name = retailer_names[rslug]
                offers.append({
                    "external_id": f"demo-{rslug}-{idx}-{oi}",
                    "retailer_slug": rslug,
                    "retailer": r_name,
                    "title": f"{bp['name']} ({rng.choice(['Black', 'Midnight Black', 'Blue', 'White', 'Combo'])} edition)" if oi else bp["name"],
                    "url": f"https://example.invalid/{rslug}/{slug}?ref=pickwise-demo",
                    "price": float(price),
                    "mrp": float(mrp),
                    "currency": "INR",
                    "shipping_cost": float(shipping),
                    "delivery_estimate": rng.choice(["2-3 days", "3-5 days", "Tomorrow", "4-6 days"]),
                    "seller_name": r_name.replace(" (Demo)", ""),
                    "in_stock": rng.random() > 0.08,
                    "warranty": {"earbuds": "1 year", "headphones": "1 year", "charger": "1 year", "smartwatch": "1 year", "powerbank": "1 year", "laptop": "1 year", "speaker": "1 year"}.get(cdef["slug"], "7 day return"),
                    "return_policy": "7 day replacement" if cdef["slug"] in ("earbuds", "headphones", "charger", "smartwatch", "powerbank", "laptop", "speaker") else "14 day return",
                    "available_offers": rng.sample(["10% instant discount on HDFC Bank cards", "No cost EMI available", "Flat Rs 100 off on UPI", "5% cashback on wallet"], k=rng.randint(1, 2)),
                    "rating": round(min(5.0, max(3.2, bp["rating"] + rng.uniform(-0.25, 0.2))), 1),
                    "rating_count": max(12, int(bp["rating_count"] / n_offers * rng.uniform(0.7, 1.2))),
                })
                # synthetic price history (120 days) — clearly demo data
                start_price = round(price * rng.uniform(1.04, 1.18), 0)
                points = 40
                for p in range(points):
                    frac = p / (points - 1)
                    drift = start_price + (price - start_price) * frac
                    noise = rng.uniform(-0.025, 0.025) * price if p < points - 1 else 0
                    hist_price = max(99.0, round((drift + noise) / 10) * 10 - 1)
                    if p == points - 1:
                        hist_price = price
                    recorded = today - timedelta(days=int(round((1 - frac) * 120)))
                    history.append({
                        "retailer_slug": rslug,
                        "external_id": f"demo-{rslug}-{idx}-{oi}",
                        "price": float(hist_price),
                        "mrp": float(mrp),
                        "in_stock": True,
                        "recorded_at": _iso(recorded),
                    })
            reviews = _generate_reviews(bp["name"], bp["good"], bp["bad"], bp["rating"], rng, bp["suspicious"], cdef["slug"], [retailer_names[r] for r in retailer_slugs], today)
            products.append({
                "blueprint": bp,
                "name": bp["name"],
                "slug": slug,
                "brand": bp["brand"],
                "category_slug": cdef["slug"],
                "model_number": bp["model_number"],
                "gtin": None,
                "description": f"{bp['name']} by {bp['brand']}. Key features: {', '.join(bp['features'])}. Demo catalogue entry with synthetic data.",
                "image_url": cdef["image"],
                "attributes": bp["attributes"],
                "features": bp["features"],
                "tags": [bp["brand"].lower(), cdef["slug"]] + [g.replace("_", " ") for g in bp["good"]],
                "use_cases": bp["use_cases"],
                "specs": bp["specs"],
                "expert_score": bp["expert_score"],
                "rating": bp["rating"],
                "rating_count": bp["rating_count"],
                "offers": offers,
                "price_history": history,
                "reviews": reviews,
                "is_synthetic": True,
                "variant_key": "base",
            })
    return categories, products
