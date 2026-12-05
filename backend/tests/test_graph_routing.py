from app.config import settings
from app.llm.provider import get_chat_model


def test_get_chat_model_ollama_cloud_default(monkeypatch):
    monkeypatch.setattr(settings, "ollama_cloud_base_url", "http://localhost:11434")
    monkeypatch.setattr(settings, "ollama_cloud_model", "nemotron-3-super:cloud")
    model = get_chat_model(provider="ollama_cloud")
    assert model.model == "nemotron-3-super:cloud"
