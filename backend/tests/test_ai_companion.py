from app.ai import coach_reply


def test_companion_has_graceful_fallback_when_model_key_missing(monkeypatch):
    from app import ai
    monkeypatch.setattr(ai.settings, "groq_api_key", None)
    response = coach_reply(
        "Can you review my food today?",
        profile={"goal": "maintenance"},
        history=[{"role": "user", "content": "I am tracking meals"}],
        context={"nutrition_totals": {"protein_g": 80}},
    )
    assert isinstance(response, str)
    assert len(response) > 20
    assert "temporarily unavailable" in response.lower()
