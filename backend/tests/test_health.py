import io

from django.test import Client
from djangorestframework_camel_case.parser import CamelCaseJSONParser


def test_health_returns_camel_case_json():
    response = Client().get("/api/health/")

    body = response.json()

    assert response.status_code == 200
    assert body["status"] == "ok"
    assert isinstance(body["debugEnabled"], bool)
    assert "debug_enabled" not in body
    assert response["Content-Type"].startswith("application/json")


def test_json_parser_accepts_camel_case_request_fields():
    payload = io.BytesIO(b'{"departureAt":"2026-12-09T16:00:00Z","loadWeightLb":25000}')

    parsed = CamelCaseJSONParser().parse(payload)

    assert parsed == {
        "departure_at": "2026-12-09T16:00:00Z",
        "load_weight_lb": 25000,
    }
