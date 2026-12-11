import re
from app.ai import parse_food_estimate

def interpret_message(message: str, context: dict | None = None) -> dict:
    """Deterministic log parser. This path deliberately makes no AI/provider calls."""
    text = message.strip()
    low = text.lower()

    # Questions and general discussion belong in the separate AI-powered FAQ.
    question_words = ("why ", "how ", "what ", "when ", "should ", "can i ", "is it ",
                      "does ", "do i ", "which ", "explain ", "tell me ")
    if text.endswith("?") or low.startswith(question_words):
        return {"category": "note",
                "summary": "For nutrition, workout and fitness questions, open MacroFit FAQ. Your logbook stays fast and focused on tracking.",
                "data": {}, "questions": [], "needs_confirmation": False}

    match = re.search(r"(\d+(?:\.\d+)?)\s*(ml|l|litres?|liters?)\b", low)
    if match and any(word in low for word in ("water", "drank", "drink", "ml", "litre", "liter")):
        amount = float(match.group(1))
        ml = amount * 1000 if match.group(2).startswith("l") else amount
        return {"category": "water", "summary": f"Water intake: {ml:g} ml",
                "data": {"amount_ml": ml}, "questions": [], "needs_confirmation": True}

    match = re.search(r"(\d[\d,]*)\s*steps?", low)
    if match:
        steps = int(match.group(1).replace(",", ""))
        return {"category": "steps", "summary": f"Walking: {steps:,} steps (manual log)",
                "data": {"steps": steps, "source": "manual"}, "questions": [], "needs_confirmation": True}

    if any(word in low for word in ("workout", "trained", "training", "walk", "ran", "running", "cycling", "cricket", "gym", "jog")):
        duration = re.search(r"(\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?)\b", low)
        if duration:
            value = float(duration.group(1))
            mins = value * 60 if duration.group(2).startswith(("hour", "hr")) else value
            activity = next((name for name in ("walking", "running", "cycling", "cricket", "strength training", "gym", "jogging") if name in low), "workout")
            return {"category": "workout", "summary": f"{activity.title()} for {mins:g} minutes",
                    "data": {"activity": activity, "duration_min": mins, "intensity": "moderate"},
                    "questions": [], "needs_confirmation": True}
        return {"category": "unknown", "summary": "I spotted a workout update, but need its duration before saving.",
                "data": {}, "questions": ["How many minutes did you train?"],
                "needs_confirmation": True}

    if "sleep" in low or "slept" in low:
        match = re.search(r"(\d+(?:\.\d+)?)\s*(hours?|hrs?)\b", low)
        if match:
            mins = float(match.group(1)) * 60
            return {"category": "sleep", "summary": f"Sleep: {mins / 60:g} hours",
                    "data": {"duration_min": mins}, "questions": [], "needs_confirmation": True}
        return {"category": "unknown", "summary": "I spotted a sleep update, but need the duration.",
                "data": {}, "questions": ["How many hours did you sleep?"],
                "needs_confirmation": True}

    weight = re.search(r"(?:weight\s*(?:is|of|:)?\s*|weigh(?:ing)?\s*)(\d+(?:\.\d+)?)\s*(?:kg|kgs)?\b", low)
    if weight:
        kg = float(weight.group(1))
        return {"category": "weight", "summary": f"Body weight: {kg:g} kg",
                "data": {"weight_kg": kg}, "questions": [], "needs_confirmation": True}

    if any(word in low for word in ("ate", "had", "meal", "food", "rice", "egg", "banana", "chicken", "paneer", "milk", "breakfast", "lunch", "dinner", "snack")):
        estimate = parse_food_estimate(text)
        if "calories" in estimate:
            grams = float(estimate.get("quantity_g", 100))
            return {"category": "food",
                    "summary": f"Reference estimate: {grams:g} g {estimate['food_name']}. Review before saving.",
                    "data": {"food_name": estimate["food_name"], "quantity_g": grams,
                             "calories": estimate["calories"], "protein_g": estimate["protein_g"],
                             "carbs_g": estimate["carbs_g"], "fat_g": estimate["fat_g"],
                             "fibre_g": estimate["fibre_g"], "estimated": True},
                    "questions": [], "needs_confirmation": True}
        return {"category": "unknown",
                "summary": "I recognised a food entry, but don't have a reliable nutrition reference for it yet.",
                "data": {}, "questions": ["Please use the Nutrition page to enter its portion and nutrition from a label or trusted source."],
                "needs_confirmation": True}

    return {"category": "unknown", "summary": "I couldn't identify a log type yet.",
            "data": {}, "questions": ["Try a clear entry such as '300 ml water', '2,500 steps', 'slept 7 hours', or 'walked for 30 minutes'."],
            "needs_confirmation": True}
