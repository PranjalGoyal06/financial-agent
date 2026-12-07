"""Session management endpoints and auto-titling over the real database (LLMs stubbed)."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

SESSIONS = "/api/v1/chat/sessions"


def _agent(text: str) -> MagicMock:
    async def _astream(*args, **kwargs):
        for ch in text:
            yield {"event": "on_chat_model_stream", "name": "Stub", "data": {"chunk": MagicMock(content=ch)}}

    stub = MagicMock()
    stub.astream_events = _astream
    return stub


def _chat(client: TestClient, thread_id: str, message: str, reply: str = "Sure.", **extra) -> str:
    with (
        patch("app.chat.service.build_agent", return_value=_agent(reply)) as build,
        patch("app.chat.service.build_portfolio_context", new_callable=AsyncMock, return_value="none"),
    ):
        body = client.post("/api/v1/chat", json={"message": message, "thread_id": thread_id, **extra}).text
    _chat.last_build = build  # type: ignore[attr-defined]
    return body


def _title_llm(reply: str) -> MagicMock:
    llm = MagicMock()
    llm.ainvoke = AsyncMock(return_value=MagicMock(content=reply))
    return llm


def _get(client: TestClient, sid: str) -> dict:
    return client.get(f"{SESSIONS}/{sid}").json()


def test_first_reply_titles_the_session_and_pushes_the_title(client: TestClient) -> None:
    sid = client.post(SESSIONS).json()["id"]
    with patch("app.chat.titles.model_for_role", return_value=_title_llm("Reliance outlook")):
        body = _chat(client, sid, "What do you think of Reliance for the long term?")
    assert "event: session_title" in body and '"title":"Reliance outlook"' in body
    detail = _get(client, sid)
    assert detail["title"] == "Reliance outlook" and detail["title_source"] == "auto"

    # Later replies leave the title alone and make no title call.
    with patch("app.chat.titles.model_for_role") as factory:
        body = _chat(client, sid, "And its debt?")
    factory.assert_not_called()
    assert "session_title" not in body


def test_title_falls_back_to_the_first_words_without_a_provider(client: TestClient) -> None:
    sid = client.post(SESSIONS).json()["id"]
    with patch("app.chat.titles.model_for_role", side_effect=ValueError("No configured LLM provider")):
        _chat(client, sid, "Should I trim my HDFC Bank position after the rally?")
    assert _get(client, sid)["title"] == "Should I trim my HDFC Bank…"


def test_user_title_is_never_overwritten(client: TestClient) -> None:
    sid = client.post(SESSIONS).json()["id"]
    renamed = client.patch(f"{SESSIONS}/{sid}", json={"title": "My banks"}).json()
    assert renamed["title_source"] == "user"
    with patch("app.chat.titles.model_for_role") as factory:
        body = _chat(client, sid, "How are my banks doing?")
    factory.assert_not_called()
    assert "session_title" not in body
    assert _get(client, sid)["title"] == "My banks"


def test_lenses_reach_the_agent(client: TestClient) -> None:
    sid = client.post(SESSIONS).json()["id"]
    with patch("app.chat.titles.model_for_role", side_effect=ValueError("none")):
        _chat(client, sid, "Is TCS cheap?", lenses=["valuation", "risk"])
    assert _chat.last_build.call_args.kwargs["lenses"] == ["valuation", "risk"]  # type: ignore[attr-defined]


def test_unknown_lens_is_rejected(client: TestClient) -> None:
    response = client.post("/api/v1/chat", json={"message": "hi", "lenses": ["astrology"]})
    assert response.status_code == 422


def test_pin_archive_and_partial_patch(client: TestClient) -> None:
    a = client.post(SESSIONS).json()["id"]
    b = client.post(SESSIONS).json()["id"]

    pinned = client.patch(f"{SESSIONS}/{a}", json={"pinned": True}).json()
    assert pinned["pinned"] is True and pinned["title"] == "New Chat" and pinned["title_source"] == "default"
    ids = [s["id"] for s in client.get(SESSIONS).json()["sessions"]]
    assert ids[0] == a  # pinned first, even though b is newer

    archived = client.patch(f"{SESSIONS}/{a}", json={"archived": True}).json()
    assert archived["archived"] is True and archived["pinned"] is False
    active = [s["id"] for s in client.get(SESSIONS).json()["sessions"]]
    assert a not in active and b in active
    assert [s["id"] for s in client.get(SESSIONS, params={"archived": True}).json()["sessions"]] == [a]

    client.patch(f"{SESSIONS}/{a}", json={"archived": False})
    assert a in [s["id"] for s in client.get(SESSIONS).json()["sessions"]]


def test_patch_rejects_an_empty_title_and_unknown_session(client: TestClient) -> None:
    sid = client.post(SESSIONS).json()["id"]
    assert client.patch(f"{SESSIONS}/{sid}", json={"title": ""}).status_code == 422
    assert client.patch(f"{SESSIONS}/nope", json={"pinned": True}).status_code == 404


def test_search_matches_titles_and_message_text(client: TestClient) -> None:
    titled = client.post(SESSIONS).json()["id"]
    client.patch(f"{SESSIONS}/{titled}", json={"title": "Gold ETF allocation"})
    talked = client.post(SESSIONS).json()["id"]
    with patch("app.chat.titles.model_for_role", return_value=_title_llm("Bank stocks")):
        _chat(client, talked, "Tell me about banks", reply="Kotak Mahindra looks steady.")
    client.post(SESSIONS)  # an unrelated session

    def search(q: str) -> list[str]:
        return [s["id"] for s in client.get(SESSIONS, params={"q": q}).json()["sessions"]]

    assert search("gold etf") == [titled]
    assert search("KOTAK") == [talked]
    assert search("100%") == []  # LIKE wildcards are matched literally


def test_delete_removes_the_session(client: TestClient) -> None:
    sid = client.post(SESSIONS).json()["id"]
    assert client.delete(f"{SESSIONS}/{sid}").status_code == 204
    assert client.get(f"{SESSIONS}/{sid}").status_code == 404
