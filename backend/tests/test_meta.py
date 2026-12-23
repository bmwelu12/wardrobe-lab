from fastapi.testclient import TestClient

from wardrobe_lab import __version__
from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app
from wardrobe_lab.statements import StatementKind


def test_health(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "version": __version__, "read_only": False}


def test_statement_kinds_lists_all_three(client: TestClient) -> None:
    res = client.get("/api/statement-kinds")
    assert res.status_code == 200
    kinds = [row["kind"] for row in res.json()]
    assert kinds == ["measured", "recorded", "opinion"]
    assert {k.value for k in StatementKind} == set(kinds)


def test_cors_allows_only_dev_server(client: TestClient) -> None:
    c = client
    ok = c.options(
        "/api/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    other = c.options(
        "/api/health",
        headers={"Origin": "https://example.com", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in other.headers


def test_openapi_schema_has_meta_routes(settings: Settings) -> None:
    schema = create_app(settings).openapi()
    assert "/api/health" in schema["paths"]
    assert "/api/statement-kinds" in schema["paths"]
