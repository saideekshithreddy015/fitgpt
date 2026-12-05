from app.calculations import calculate_energy, estimate_workout_calories

def test_energy_targets_are_positive():
    result = calculate_energy(25, "male", 175, 70, "moderate", "maintenance")
    assert result["bmr"] > 0
    assert result["tdee"] > result["bmr"]
    assert result["protein_target_g"] > 0

def test_workout_estimate_increases_with_duration():
    short = estimate_workout_calories("running", 15, "moderate", 70)
    long = estimate_workout_calories("running", 30, "moderate", 70)
    assert long > short
