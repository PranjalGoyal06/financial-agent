from __future__ import annotations

from fastapi.testclient import TestClient


def test_valid_csv_upload_stores_holdings(client: TestClient) -> None:
    """Verify that a valid CSV upload imports the trade records and stores holdings."""
    csv_content = (
        "symbol,isin,exchange,trade_type,quantity,price,trade_date\n"
        "INFY.NS,INE009A01021,NSE,buy,3,1420.5,2024-01-15\n"
    )

    response = client.post(
        "/api/v1/portfolio/upload",
        files={"file": ("portfolio.csv", csv_content, "text/csv")},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["imported_count"] == 1
    assert payload["holdings"][0]["canonical_ticker"] == "INFY.NS"
    assert payload["holdings"][0]["avg_cost"] == 1420.5

    portfolio_response = client.get("/api/v1/portfolio")
    assert portfolio_response.status_code == 200
    portfolio = portfolio_response.json()
    assert portfolio["total_holdings"] == 1
    assert portfolio["holdings"][0]["canonical_ticker"] == "INFY.NS"


def test_second_upload_replaces_existing_holdings(client: TestClient) -> None:
    """Verify that uploading a second portfolio CSV replaces existing holdings entirely (idempotency)."""
    first_csv = "symbol,isin,trade_type,quantity,price\nINFY.NS,INE009A01021,buy,3,1420.5\n"
    second_csv = "symbol,isin,trade_type,quantity,price\nTCS.NS,INE467B01029,buy,2,3900\n"

    first_response = client.post(
        "/api/v1/portfolio/upload",
        files={"file": ("portfolio.csv", first_csv, "text/csv")},
    )
    assert first_response.status_code == 201

    second_response = client.post(
        "/api/v1/portfolio/upload",
        files={"file": ("portfolio.csv", second_csv, "text/csv")},
    )
    assert second_response.status_code == 201

    holdings = client.get("/api/v1/portfolio").json()["holdings"]
    assert len(holdings) == 1
    assert holdings[0]["canonical_ticker"] == "TCS.NS"


def test_invalid_upload_leaves_existing_holdings_untouched(client: TestClient) -> None:
    """Verify that a failed/invalid CSV upload rolls back and leaves existing holdings unchanged."""
    valid_csv = "symbol,isin,trade_type,quantity,price\nINFY.NS,INE009A01021,buy,3,1420.5\n"
    invalid_csv = "symbol,isin,trade_type,quantity,price\nTCS.NS,INE467B01029,buy,-2,3900\n"
    
    assert (
        client.post(
            "/api/v1/portfolio/upload",
            files={"file": ("portfolio.csv", valid_csv, "text/csv")},
        ).status_code
        == 201
    )

    response = client.post(
        "/api/v1/portfolio/upload",
        files={"file": ("portfolio.csv", invalid_csv, "text/csv")},
    )

    assert response.status_code == 400
    assert response.json()["errors"] == [
        {
            "row": 2,
            "field": "quantity",
            "message": "quantity must be positive.",
        }
    ]
    holdings = client.get("/api/v1/portfolio").json()["holdings"]
    assert len(holdings) == 1
    assert holdings[0]["canonical_ticker"] == "INFY.NS"


def test_upload_rejects_non_csv_filename(client: TestClient) -> None:
    """Verify that uploading a file with a non-CSV extension returns 400."""
    response = client.post(
        "/api/v1/portfolio/upload",
        files={
            "file": (
                "notes.txt",
                "symbol,isin,trade_type,quantity,price\nAAPL,US0378331005,buy,1,10\n",
                "text/plain",
            )
        },
    )

    assert response.status_code == 400
    assert response.json()["message"] == "Portfolio upload must be a CSV file."


def test_upload_rejects_malformed_utf8(client: TestClient) -> None:
    """Verify that uploading a non-UTF-8 encoded CSV returns 400."""
    response = client.post(
        "/api/v1/portfolio/upload",
        files={"file": ("portfolio.csv", b"\xff\xfe", "text/csv")},
    )

    assert response.status_code == 400
    assert response.json()["message"] == "Portfolio CSV must be UTF-8 encoded."
