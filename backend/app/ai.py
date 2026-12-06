import json
from app.config import settings

FOODS = {
    "cooked rice": {"calories": 130, "protein_g": 2.7, "carbs_g": 28.2, "fat_g": 0.3, "fibre_g": 0.4},
    "boiled egg": {"calories": 155, "protein_g": 13, "carbs_g": 1.1, "fat_g": 11, "fibre_g": 0},
    "banana": {"calories": 89, "protein_g": 1.1, "carbs_g": 22.8, "fat_g": 0.3, "fibre_g": 2.6},
    "chicken breast": {"calories": 165, "protein_g": 31, "carbs_g": 0, "fat_g": 3.6, "fibre_g": 0},
    "paneer": {"calories": 265, "protein_g": 18.3, "carbs_g": 1.2, "fat_g": 20.8, "fibre_g": 0},
    "whole milk": {"calories": 61, "protein_g": 3.2, "carbs_g": 4.8, "fat_g": 3.3, "fibre_g": 0},
}

def food_nutrition_for_quantity(food_name: str, quantity_g: float):
    """Scale a known reference entry deterministically; return None if unknown."""
    key = next((name for name in FOODS if name == food_name.lower().strip()), None)
    if not key or quantity_g <= 0:
        return None
    factor = float(quantity_g) / 100.0
    return {"food_name": key, "quantity_g": float(quantity_g),
        **{name: round(value * factor, 1) for name, value in FOODS[key].items()}}

def parse_food_estimate(text: str):
    low = text.lower()
    quantity = __import__("re").search(r"(\\d+(?:\\.\\d+)?)\\s*(?:g|grams?)\\b", low)
    grams = float(quantity.group(1)) if quantity else 100.0
    for name in FOODS:
        if name in low:
            values = food_nutrition_for_quantity(name, grams)
            return {**values, "basis": "scaled from per-100 g reference", "needs_confirmation": True,
                "note": "Approximate reference values; confirm the actual portion and preparation."}
    return {"food_name": text[:180], "needs_confirmation": True,
        "note": "No reliable matching food entry. Enter nutrition values from a label or trusted source before saving."}

def coach_reply(message: str, profile: dict | None = None):
    if settings.groq_api_key:
        try:
            from groq import Groq
            client = Groq(api_key=settings.groq_api_key)
            system = ("You are FitGPT, a cautious fitness and nutrition assistant. "
                      "Give practical general guidance, label estimates as estimates, "
                      "do not diagnose, prescribe, or encourage extreme dieting. "
                      "Ask users to seek medical care for urgent symptoms.")
            result = client.chat.completions.create(
                model=settings.groq_model,
                messages=[{"role":"system","content":system},{"role":"user","content":message}],
                temperature=0.4, max_tokens=500
            )
            return result.choices[0].message.content
        except Exception:
            pass
    return ("I'm FitGPT. I can help with training consistency, balanced meals, and tracking. "
            "Share your goal, recent activity, and what you ate or trained, and I'll help you review it. "
            "Treat calorie and macro estimates as approximate, and consult a qualified clinician for medical concerns.")
