import json
import re
from app.config import settings
from app.ai import parse_food_estimate, food_nutrition_for_quantity

SYSTEM_PROMPT = """You are MacroFit, an integrated fitness logging assistant.
Interpret one user message as a possible food, workout, steps, water, sleep, body-weight,
or general fitness log. Return ONLY valid JSON with keys:
category (food|workout|steps|water|sleep|weight|note|unknown),
summary (short human-readable description),
data (object with only clearly stated or reliably estimated fields),
questions (array of missing details needed),
needs_confirmation (boolean).
Never invent a user's portion, workout duration, step count, water amount, sleep duration,
or body weight. For food, estimates may be provided only when the food and portion are clear;
mark estimated=true and explain uncertainty in summary. Do not claim device-tracked steps.
If the user is asking a question rather than logging, use category=note and leave data empty.
For workout logs capture activity, duration_min, intensity, exercise, sets, reps, and weight_kg
when stated. For food capture food_name, quantity_g, calories, protein_g, carbs_g, fat_g,
fibre_g when known. For water capture amount_ml; steps capture steps; sleep capture duration_min;
weight capture weight_kg. Missing values belong in questions, not guessed values.
"""

def interpret_message(message: str, context: dict | None = None) -> dict:
    if settings.groq_api_key:
        try:
            from groq import Groq
            client = Groq(api_key=settings.groq_api_key)
            response = client.chat.completions.create(
                model=settings.groq_model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": json.dumps({"message": message, "recent_context": context or {}}, ensure_ascii=False)}
                ],
                temperature=0.2,
                max_tokens=700,
                response_format={"type": "json_object"}
            )
            result = json.loads(response.choices[0].message.content)
            allowed = {"food", "workout", "steps", "water", "sleep", "weight", "note", "unknown"}
            if result.get("category") not in allowed:
                raise ValueError("Invalid AI category")
            result.setdefault("summary", "I interpreted your update.")
            result.setdefault("data", {})
            result.setdefault("questions", [])
            result.setdefault("needs_confirmation", True)
            if result.get("category") == "food":
                data = result.get("data") or {}
                food_name = str(data.get("food_name", "")).lower().strip()
                quantity = data.get("quantity_g")
                try:
                    quantity = float(quantity)
                except (TypeError, ValueError):
                    quantity = 0
                calculated = food_nutrition_for_quantity(food_name, quantity) if quantity > 0 else None
                if calculated:
                    data.update(calculated)
                    data["estimated"] = True
                    result["data"] = data
                    result["summary"] = "Reference-based estimate: " + str(quantity) + " g " + food_name + ". Review before saving."
                else:
                    for key in ("calories", "protein_g", "carbs_g", "fat_g", "fibre_g"):
                        data.pop(key, None)
                    result["data"] = data
                    result["questions"] = list(result.get("questions") or []) + [
                        "I need a supported food reference and portion in grams before I can calculate nutrition accurately."
                    ]
                    result["needs_confirmation"] = True
            return result
        except Exception:
            pass

    text = message.strip()
    low = text.lower()
    match = re.search(r"(\d+(?:\.\d+)?)\s*(ml|l|litre|liter)", low)
    if match and any(word in low for word in ("water", "drank", "drink", "ml", "litre", "liter")):
        amount = float(match.group(1))
        ml = amount * 1000 if match.group(2) in ("l", "litre", "liter") else amount
        return {"category": "water", "summary": f"Water intake: {ml:g} ml", "data": {"amount_ml": ml}, "questions": [], "needs_confirmation": True}

    match = re.search(r"(\d[\d,]*)\s*steps?", low)
    if match:
        steps = int(match.group(1).replace(",", ""))
        return {"category": "steps", "summary": f"Walking: {steps:,} steps (manual log)", "data": {"steps": steps, "source": "manual"}, "questions": [], "needs_confirmation": True}

    if any(word in low for word in ("workout", "trained", "training", "walk", "ran", "running", "cycling", "cricket", "gym")):
        duration = re.search(r"(\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?)", low)
        if duration:
            value = float(duration.group(1))
            mins = value * 60 if duration.group(2).startswith(("hour", "hr")) else value
            activity = next((name for name in ("walking", "running", "cycling", "cricket", "strength training", "gym") if name in low), "workout")
            return {"category": "workout", "summary": f"{activity.title()} for {mins:g} minutes", "data": {"activity": activity, "duration_min": mins, "intensity": "moderate"}, "questions": [], "needs_confirmation": True}

    if any(word in low for word in ("ate", "had", "meal", "food", "rice", "egg", "banana", "chicken", "paneer")):
        estimate = parse_food_estimate(text)
        if "calories" in estimate:
            grams = float(estimate.get("quantity_g", 100))
            return {"category": "food", "summary": f"Estimated {grams:g} g {estimate['food_name']}; review the estimate before saving.", "data": {"food_name": estimate["food_name"], "quantity_g": grams, "calories": estimate["calories"], "protein_g": estimate["protein_g"], "carbs_g": estimate["carbs_g"], "fat_g": estimate["fat_g"], "fibre_g": estimate["fibre_g"], "estimated": True}, "questions": [], "needs_confirmation": True}

    if "sleep" in low:
        match = re.search(r"(\d+(?:\.\d+)?)\s*(hours?|hrs?)", low)
        if match:
            mins = float(match.group(1)) * 60
            return {"category": "sleep", "summary": f"Sleep: {match.group(1)} hours", "data": {"duration_min": mins}, "questions": [], "needs_confirmation": True}

    return {"category": "unknown", "summary": "I need a little more detail to log this accurately.", "data": {}, "questions": ["Is this a meal, workout, steps, water, sleep, or body-weight update? Please include the amount or duration."], "needs_confirmation": True}
