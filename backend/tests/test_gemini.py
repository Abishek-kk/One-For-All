"""Gemini client with a mocked HTTP transport: no real Gemini request is made here."""

import json
from typing import Any

import httpx
import pytest

from app.intelligence.gemini import (
    GeminiInterpreter,
    IncidentInterpretation,
    InterpreterUnavailableError,
    InvalidInterpretationError,
    build_interpreter,
    build_prompt,
    parse_response,
)
from tests.conftest import make_settings

REPORT = {
    "title": "Burst main",
    "description": "Water gushing near the transformer on MG Road",
    "department": "WATER",
    "incident_type": "WATER_PIPELINE_LEAKAGE",
    "severity": "HIGH",
    "situation": "ESCALATING",
    "location_description": "MG Road bus stop",
    "gps_available": True,
}
VALID = {
    "detected_problem": "A water main is leaking near a transformer.",
    "primary_department": "WATER",
    "incident_category": "PIPELINE_LEAKAGE",
    "possible_affected_departments": ["ELECTRICITY", "ROADS_TRAFFIC", "ELECTRICITY"],
    "keywords": ["burst", "transformer", " "],
    "mentioned_affected_services": [],
    "potential_consequences": ["The transformer may be exposed to water."],
    "missing_information": ["Leak size"],
    "clarification_questions": ["Is water reaching the transformer?"],
}


def gemini_body(data: Any, finish: str = "STOP") -> dict[str, Any]:
    text = data if isinstance(data, str) else json.dumps(data)
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": finish}]}


def interpreter(handler: Any) -> GeminiInterpreter:
    return GeminiInterpreter(
        api_key="test-key",
        model="gemini-test",
        base_url="https://gemini.example/v1beta",
        timeout=5,
        transport=httpx.MockTransport(handler),
    )


def test_valid_response_is_validated_and_cleaned() -> None:
    result = parse_response(gemini_body(VALID))
    assert isinstance(result, IncidentInterpretation)
    assert result.incident_category == "PIPELINE_LEAKAGE"
    assert result.possible_affected_departments == ["ELECTRICITY", "ROADS_TRAFFIC"]
    assert result.keywords == ["burst", "transformer"]


def test_unknown_values_are_allowed() -> None:
    data = {**VALID, "primary_department": "UNKNOWN", "incident_category": "UNKNOWN"}
    assert parse_response(gemini_body(data)).incident_category == "UNKNOWN"


def test_long_lists_are_cut_not_rejected() -> None:
    data = {**VALID, "keywords": [f"k{i}" for i in range(40)]}
    assert len(parse_response(gemini_body(data)).keywords) == 15


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        (gemini_body("not json at all"), "not valid JSON"),
        (gemini_body({**VALID, "incident_category": "ALIEN_INVASION"}), "incident_category"),
        (gemini_body({**VALID, "primary_department": "POLICE"}), "primary_department"),
        # Extra keys are refused: the model may not add, say, asset IDs or coordinates.
        (gemini_body({**VALID, "nearby_assets": ["PIPE-9"]}), "nearby_assets"),
        (gemini_body({k: v for k, v in VALID.items() if k != "detected_problem"}), "detected"),
        (gemini_body(VALID, finish="SAFETY"), "SAFETY"),
        ({"promptFeedback": {"blockReason": "SAFETY"}}, "blocked"),
        ({}, "No candidate"),
    ],
)
def test_invalid_responses_are_rejected(payload: Any, reason: str) -> None:
    with pytest.raises(InvalidInterpretationError) as error:
        parse_response(payload)
    assert reason in error.value.reason


def test_request_shape_and_success() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=gemini_body(VALID))

    result = interpreter(handler).interpret(REPORT)
    assert result.detected_problem.startswith("A water main")
    [request] = seen
    assert request.url.path == "/v1beta/models/gemini-test:generateContent"
    assert "key" not in str(request.url)  # never in the URL
    assert request.headers["x-goog-api-key"] == "test-key"
    body = json.loads(request.content)
    assert body["generationConfig"] == {"temperature": 0, "responseMimeType": "application/json"}
    assert "MG Road bus stop" in body["contents"][0]["parts"][0]["text"]


@pytest.mark.parametrize("status_code", [429, 500, 503, 403])
def test_http_errors_mean_unavailable(status_code: int) -> None:
    with pytest.raises(InterpreterUnavailableError) as error:
        interpreter(lambda r: httpx.Response(status_code, json={})).interpret(REPORT)
    assert str(status_code) in error.value.reason


def test_network_failure_and_timeout_mean_unavailable() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(InterpreterUnavailableError):
        interpreter(refuse).interpret(REPORT)
    with pytest.raises(InterpreterUnavailableError, match="in time"):
        interpreter(slow).interpret(REPORT)


def test_non_json_body_is_invalid() -> None:
    with pytest.raises(InvalidInterpretationError):
        interpreter(lambda r: httpx.Response(200, text="<html>")).interpret(REPORT)


def test_prompt_forbids_invention_and_carries_no_coordinates() -> None:
    prompt = build_prompt(REPORT)
    assert "Do not add facts" in prompt
    assert '"UNKNOWN"' in prompt
    assert "latitude" not in prompt and "longitude" not in prompt


def test_no_key_means_no_interpreter() -> None:
    assert build_interpreter(make_settings()) is None
    assert build_interpreter(make_settings(GEMINI_API_KEY="  ")) is None
    configured = build_interpreter(make_settings(GEMINI_API_KEY="k", GEMINI_MODEL="gemini-x"))
    assert configured is not None and configured.model_name == "gemini-x"
