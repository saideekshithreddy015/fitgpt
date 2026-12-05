ACTIVITY = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "active": 1.725, "very_active": 1.9}

def calculate_energy(age: int, sex: str, height_cm: float, weight_kg: float, activity_level: str, goal: str):
    # Mifflin-St Jeor. 'other' uses the midpoint of the sex-specific constants.
    offset = 5 if sex == "male" else (-161 if sex == "female" else -78)
    bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age + offset
    tdee = bmr * ACTIVITY.get(activity_level, 1.55)
    adjustment = {"fat_loss": -300, "maintenance": 0, "muscle_gain": 200}.get(goal, 0)
    calories = max(1200, round(tdee + adjustment))
    protein = round(weight_kg * (1.8 if goal == "muscle_gain" else 1.6))
    return {"bmi": round(weight_kg / ((height_cm / 100) ** 2), 1), "bmr": round(bmr), "tdee": round(tdee), "calorie_target": calories, "protein_target_g": protein}

def estimate_workout_calories(activity: str, duration_min: float, intensity: str, weight_kg: float):
    # Approximate MET values, deliberately transparent and editable.
    name = activity.lower()
    if any(k in name for k in ["run", "jog"]): met = 8.0
    elif any(k in name for k in ["walk", "steps"]): met = 3.5
    elif any(k in name for k in ["cycle", "bike"]): met = 6.8
    elif any(k in name for k in ["cricket", "bowling"]): met = 5.5
    elif any(k in name for k in ["strength", "weight", "gym", "push", "pull"]): met = 5.0
    else: met = 4.0
    met *= {"light": 0.8, "moderate": 1.0, "vigorous": 1.2}.get(intensity, 1.0)
    return round(met * 3.5 * weight_kg / 200 * duration_min)
