"""Response shapes of the portfolio, watchlist, artifacts and research endpoints.

The frontend reads these through types generated from the OpenAPI schema, so the
tests pin both the declared schema and the JSON actually sent.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from app.config import settings
from app.db import AsyncSessionLocal
from app.main import app
from app.market_data.schemas import HistoricalBar, HistoricalDataResponse, MarketQuote
from app.market_data.service import MarketDataService, set_market_data
from app.models import Artifact, ResearchRunEventModel, ResearchRunModel
from fastapi.testclient import TestClient
from sqlalchemy import delete

HOLDING_KEYS = {
    "id", "raw_ticker", "canonical_ticker", "exchange", "asset_class", "quantity",
    "avg_cost", "currency", "purchase_date", "created_at",
}
CSV = (
    "symbol,isin,exchange,trade_type,quantity,price,trade_date\n"
    "INFY.NS,INE009A01021,NSE,buy,3,1420.5,2024-01-15\n"
    "HDFCBANK.NS,INE040A01034,NSE,buy,1,1600.25,2024-03-01\n"
)
RUN_ID = "run_shapes0001"

TYPED_ENDPOINTS = [
    ("get", "/api/v1/portfolio"),
    ("get", "/api/v1/portfolio/quotes"),
    ("get", "/api/v1/portfolio/valued"),
    ("post", "/api/v1/portfolio/upload"),
    ("get", "/api/v1/watchlists"),
    ("post", "/api/v1/watchlists"),
    ("patch", "/api/v1/watchlists/{watchlist_id}"),
    ("get", "/api/v1/watchlists/{watchlist_id}/items"),
    ("post", "/api/v1/watchlists/{watchlist_id}/items"),
    ("get", "/api/v1/artifacts"),
    ("post", "/api/v1/artifacts"),
    ("patch", "/api/v1/artifacts/{artifact_id}"),
    ("post", "/api/v1/research/trigger"),
    ("post", "/api/v1/research/resume/{run_id}"),
    ("post", "/api/v1/research/cancel/{run_id}"),
    ("get", "/api/v1/research/status/{run_id}"),
    ("get", "/api/v1/research/events/{run_id}"),
    ("get", "/api/v1/research/runs"),
    ("patch", "/api/v1/research/runs/{run_id}"),
    ("delete", "/api/v1/research/runs/{run_id}"),
    ("post", "/api/v1/research/schedule"),
    ("get", "/api/v1/research/schedules"),
    ("delete", "/api/v1/research/schedules/{schedule_id}"),
    ("get", "/api/v1/research/recommendations"),
    ("get", "/api/v1/research/artifact/{run_id}/{artifact_type}"),
]


@pytest.mark.parametrize(("method", "path"), TYPED_ENDPOINTS)
def test_endpoint_declares_a_named_response_schema(method: str, path: str) -> None:
    responses = app.openapi()["paths"][path][method]["responses"]
    ok = next(v for k, v in responses.items() if k.startswith("2"))
    schema = ok["content"]["application/json"]["schema"]
    # Either a named model or a map of named models (quotes).
    assert "$ref" in schema or "$ref" in schema.get("additionalProperties", {}), schema


def test_upload_declares_its_error_shape() -> None:
    responses = app.openapi()["paths"]["/api/v1/portfolio/upload"]["post"]["responses"]
    assert responses["400"]["content"]["application/json"]["schema"]["$ref"].endswith("/UploadErrorResponse")


def _quote(ticker: str) -> MarketQuote:
    if ticker.startswith("HDFC"):
        raise RuntimeError("provider down")
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return MarketQuote(
        ticker=ticker, exchange="NSE", price=1500.0, day_change=1.0, day_change_pct=0.5, volume=1,
        week52_high=2000.0, week52_low=1000.0, provider="yfinance", fetched_at=now,
        fresh_until=now + timedelta(seconds=90), is_stale=False,
    )


def _history(ticker: str, *_: str) -> HistoricalDataResponse:
    bars = [
        HistoricalBar(date=date(2026, 1, i + 1), open=1, high=1, low=1, close=100 + i, volume=1)
        for i in range(3)
    ]
    return HistoricalDataResponse(
        ticker=ticker, range="1mo", interval="1d", bars=bars, adjusted=True,
        provider="yfinance", fetched_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


@pytest.fixture()
def fake_quotes():
    provider = MagicMock()
    provider.get_quote.side_effect = _quote
    provider.get_historical.side_effect = _history
    set_market_data(MarketDataService(provider, use_db_cache=False, min_interval_s=0))


@pytest.fixture()
def research_run(client: TestClient):
    """A finished run with two events and a ticker verdict for INFY.NS."""
    user_id = settings.default_user_id

    async def seed() -> None:
        async with AsyncSessionLocal() as s:
            async with s.begin():
                s.add(ResearchRunModel(
                    id=RUN_ID, user_id=user_id, status="completed", title="Shapes",
                    errors=["sector failed"], completed_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
                ))
            async with s.begin():
                s.add_all([
                    ResearchRunEventModel(
                        run_id=RUN_ID, node="macro", event_type="node_start", summary="start",
                        payload_json={"a": 1}, created_at=datetime(2026, 1, 1, 10, tzinfo=timezone.utc),
                    ),
                    ResearchRunEventModel(
                        run_id=RUN_ID, node="ticker", target="INFY.NS", event_type="node_complete",
                        level="WARNING", summary="end", payload_json={},
                        created_at=datetime(2026, 1, 1, 11, tzinfo=timezone.utc),
                    ),
                    Artifact(
                        source_type="research_run", source_ref_id=RUN_ID, title="INFY", ticker="INFY.NS",
                        content_markdown="# INFY", tags='["ticker"]', user_id=user_id,
                        metadata_json={
                            "artifact_type": "ticker", "target": "INFY.NS", "recommendation": "buy",
                            "confidence_score": 72, "evidence_pack_json": [{"id": "e1", "claim": "c"}],
                        },
                    ),
                ])

    async def clean() -> None:
        async with AsyncSessionLocal() as s:
            async with s.begin():
                await s.execute(delete(Artifact).where(Artifact.source_ref_id == RUN_ID))
                await s.execute(delete(ResearchRunModel).where(ResearchRunModel.id == RUN_ID))

    asyncio.run(clean())
    asyncio.run(seed())
    yield RUN_ID
    asyncio.run(clean())


def _user() -> dict[str, str]:
    # Query-parameter defaults are bound at import, so pass the test user explicitly.
    return {"user_id": settings.default_user_id}


def test_portfolio_shapes(client: TestClient, fake_quotes, research_run) -> None:
    upload = client.post("/api/v1/portfolio/upload", files={"file": ("p.csv", CSV, "text/csv")})
    assert upload.status_code == 201
    body = upload.json()
    assert set(body) == {"import_id", "imported_count", "holdings", "warnings"}
    assert set(body["holdings"][0]) == HOLDING_KEYS
    # Whole decimals stay integers; fractional ones are floats.
    assert body["holdings"][0]["quantity"] == 3 and isinstance(body["holdings"][0]["quantity"], int)
    assert body["holdings"][0]["avg_cost"] == 1420.5

    bad = client.post("/api/v1/portfolio/upload", files={"file": ("p.txt", "x", "text/plain")})
    assert bad.status_code == 400
    assert bad.json() == {
        "message": "Portfolio upload must be a CSV file.",
        "errors": [{"row": 1, "field": "file", "message": "filename must end with .csv."}],
    }

    portfolio = client.get("/api/v1/portfolio").json()
    assert set(portfolio) == {"user_id", "portfolio_id", "holdings", "total_holdings", "realized_pnl", "updated_at"}
    assert portfolio["total_holdings"] == 2

    valued = client.get("/api/v1/portfolio/valued").json()
    assert set(valued["summary"]) == {"total_market_value", "total_unrealized_pnl", "realized_pnl"}
    infy = next(h for h in valued["holdings"] if h["canonical_ticker"] == "INFY.NS")
    assert set(infy) == HOLDING_KEYS | {
        "market_value", "unrealized_pnl_pct", "recommendation", "confidence_score", "last_updated", "run_id",
    }
    assert (infy["recommendation"], infy["confidence_score"], infy["run_id"]) == ("buy", 72, RUN_ID)
    hdfc = next(h for h in valued["holdings"] if h["canonical_ticker"] == "HDFCBANK.NS")
    assert hdfc["market_value"] is None and hdfc["recommendation"] is None

    quotes = client.get("/api/v1/portfolio/quotes").json()
    # A failed quote carries only the error, not a row of nulls.
    assert quotes["HDFCBANK.NS"] == {"error": "provider down"}
    assert quotes["INFY.NS"]["price"] == 1500.0
    assert quotes["INFY.NS"]["sparkline"] == [100.0, 101.0, 102.0]
    assert {"ticker", "exchange", "day_change", "day_change_pct", "fetched_at", "is_stale"} <= set(quotes["INFY.NS"])
    assert "error" not in quotes["INFY.NS"]


def test_watchlist_shapes(client: TestClient) -> None:
    lists = client.get("/api/v1/watchlists", params=_user()).json()
    assert [set(w) for w in lists["watchlists"]] == [{"id", "name", "slug", "type"}]

    created = client.post("/api/v1/watchlists", json={"name": "Tech"}, params=_user())
    assert created.status_code == 201
    wl = created.json()
    assert {k: wl[k] for k in ("name", "slug", "type")} == {"name": "Tech", "slug": "tech", "type": "custom"}

    renamed = client.patch(f"/api/v1/watchlists/{wl['id']}", json={"name": "Tech 2"})
    assert renamed.json() == {"message": "Watchlist renamed"}

    item = client.post(f"/api/v1/watchlists/{wl['id']}/items", json={"ticker": "INFY.NS"})
    assert item.status_code == 201
    assert set(item.json()) == {"id", "ticker", "exchange"}
    assert client.get(f"/api/v1/watchlists/{wl['id']}/items", params=_user()).json() == {"tickers": ["INFY.NS"]}


def test_artifact_shapes(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.research.store as store

    monkeypatch.setattr(store, "get_collection", MagicMock(side_effect=RuntimeError("no vector store")))
    created = client.post(
        "/api/v1/artifacts",
        json={"title": "Note", "content_markdown": "hi", "tags": ["x"], "source_type": "shape_test"},
        params=_user(),
    )
    assert created.status_code == 201
    art_id = created.json()["id"]
    try:
        assert created.json() == {"id": art_id, "title": "Note", "status": "created"}
        listed = client.get("/api/v1/artifacts", params={"source_type": "shape_test"}).json()["artifacts"]
        assert len(listed) == 1
        assert {k: v for k, v in listed[0].items() if k != "created_at"} == {
            "id": art_id, "title": "Note", "source_type": "shape_test", "source_ref_id": None,
            "content_markdown": "hi", "tags": ["x"], "metadata_json": {},
        }
        renamed = client.patch(f"/api/v1/artifacts/{art_id}", json={"title": "Note 2"})
        assert renamed.json() == {"id": art_id, "title": "Note 2", "status": "updated"}
    finally:
        assert client.delete(f"/api/v1/artifacts/{art_id}").status_code == 204


def test_research_shapes(client: TestClient, research_run: str) -> None:
    run_id = research_run
    assert client.get(f"/api/v1/research/status/{run_id}").json() == {
        "run_id": run_id, "status": "completed", "failed_sections": 1, "errors": ["sector failed"],
    }

    events = client.get(f"/api/v1/research/events/{run_id}").json()
    assert events["run_id"] == run_id
    assert [set(e) for e in events["events"]] == [
        {"timestamp", "node", "target", "event_type", "level", "summary", "payload"}
    ] * 2
    later = client.get(f"/api/v1/research/events/{run_id}", params={"after": "2026-01-01T10:30:00Z"}).json()
    assert [e["node"] for e in later["events"]] == ["ticker"]

    runs = client.get("/api/v1/research/runs", params=_user()).json()["runs"]
    assert [set(r) for r in runs] == [{"id", "title", "status", "started_at", "completed_at"}]
    assert client.patch(f"/api/v1/research/runs/{run_id}", json={"title": "x"}).json() == {"status": "renamed"}

    artifact = client.get(f"/api/v1/research/artifact/{run_id}/ticker", params={"target": "infy.ns"}).json()
    assert {k: v for k, v in artifact.items() if k != "created_at"} == {
        "run_id": run_id, "artifact_type": "ticker", "target": "INFY.NS", "content_markdown": "# INFY",
        "evidence_pack": [{"id": "e1", "claim": "c"}], "recommendation": "buy", "confidence_score": 72,
    }

    sched = client.post("/api/v1/research/schedule", params={"cron_expression": "0 9 * * 1", **_user()}).json()
    assert set(sched) == {"id", "cron_expression", "watchlist_id", "is_active", "created_at"}
    schedules = client.get("/api/v1/research/schedules", params=_user()).json()["schedules"]
    assert set(schedules[0]) == set(sched) | {"watchlist_name", "next_run_time"}
    assert client.delete(f"/api/v1/research/schedules/{sched['id']}").json() == {"status": "deleted"}

    assert client.post(f"/api/v1/research/cancel/{run_id}").json() == {
        "status": "not_running", "message": f"Run {run_id} is not currently active.",
    }
    assert client.delete(f"/api/v1/research/runs/{run_id}").json() == {"status": "deleted"}


def test_recommendations_shape(client: TestClient, fake_quotes, research_run: str) -> None:
    client.post("/api/v1/portfolio/upload", files={"file": ("p.csv", CSV, "text/csv")})
    recs = client.get("/api/v1/research/recommendations", params=_user()).json()["recommendations"]
    assert len(recs) == 1
    assert set(recs[0]) == {"ticker", "recommendation", "confidence_score", "last_updated", "run_id"}
    assert (recs[0]["ticker"], recs[0]["recommendation"], recs[0]["run_id"]) == ("INFY.NS", "buy", research_run)
