"""Offline unit tests for the optional personal API key sign-in.

No network and no real key: every HTTP call goes to a fake transport.
Run with:  python -m pytest tests/test_personal_api.py
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import garmin_mcp  # noqa: E402
import garmin_personal_api as gpa  # noqa: E402

FAKE_KEY = "test-key-not-real"


def _jwt(exp: float) -> str:
    def enc(obj: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")
    return f"{enc({'alg': 'none'})}.{enc({'exp': exp})}.sig"


class FakeTransport:
    """Records calls and answers from a {path_prefix: (status, body)} table."""

    def __init__(self, routes: dict[str, tuple[int, object]], token_status: int = 200):
        self.routes = routes
        self.token_status = token_status
        self.calls: list[tuple[str, str, dict[str, str]]] = []
        self.tokens_issued = 0

    def __call__(self, method, url, headers):
        self.calls.append((method, url, headers))
        if url.endswith(gpa.TOKEN_PATH):
            assert method == "POST"
            assert headers["Authorization"] == f"ApiKey {FAKE_KEY}"
            if self.token_status != 200:
                return self.token_status, b""
            self.tokens_issued += 1
            return 200, _jwt(time.time() + 86400).encode()
        assert headers["Authorization"].startswith("Bearer ")
        path = url[len(gpa.PERSONAL_API_HOST):]
        for prefix, (status, body) in self.routes.items():
            if path.startswith(prefix):
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                return status, raw
        return 404, b""


def test_token_is_fetched_once_and_reused():
    t = FakeTransport({"/activitylist-service/": (200, [{"activityId": 1}])})
    c = gpa.PersonalApiClient(FAKE_KEY, transport=t)
    assert c.get_activities(0, 5) == [{"activityId": 1}]
    assert c.get_activities(0, 5) == [{"activityId": 1}]
    assert t.tokens_issued == 1
    assert "start=0&limit=5" in t.calls[1][1]


def test_bad_key_raises_auth_error_without_leaking_key():
    t = FakeTransport({}, token_status=401)
    c = gpa.PersonalApiClient(FAKE_KEY, transport=t)
    with pytest.raises(gpa.PersonalApiAuthError) as exc:
        c.check()
    assert FAKE_KEY not in str(exc.value)
    assert FAKE_KEY not in repr(c)


def test_expired_token_is_renewed_once_on_401():
    responses = iter([(401, b""), (200, b'{"ok": 1}')])

    class T(FakeTransport):
        def __call__(self, method, url, headers):
            if url.endswith(gpa.TOKEN_PATH):
                return super().__call__(method, url, headers)
            self.calls.append((method, url, headers))
            return next(responses)

    t = T({})
    c = gpa.PersonalApiClient(FAKE_KEY, transport=t)
    assert c.get_activity(42) == {"ok": 1}
    assert t.tokens_issued == 2


def test_unlisted_endpoint_becomes_not_available():
    c = gpa.PersonalApiClient(FAKE_KEY, transport=FakeTransport({}))
    with pytest.raises(gpa.PersonalApiNotAvailable):
        c.get_activity_splits(1)
    with pytest.raises(gpa.PersonalApiNotAvailable):
        c.get_training_status("2026-12-20")  # not on the personal host at all


def test_safe_swallows_not_available_but_not_auth_errors():
    def not_available():
        raise gpa.PersonalApiNotAvailable("x")

    def auth():
        raise gpa.PersonalApiAuthError("x")

    assert garmin_mcp._safe(not_available, default="missing") == "missing"
    with pytest.raises(gpa.PersonalApiAuthError):
        garmin_mcp._safe(auth)


def test_shapes_match_garminconnect():
    t = FakeTransport({
        "/sleep-service/sleep/dailySleep": (200, {"sleepTimeSeconds": 25200}),
        "/wellness-service/wellness/dailyHeartRate": (200, {"restingHeartRate": 48}),
        "/usersummary-service/stats/stress/daily/": (
            200, [{"calendarDate": "2026-12-20", "values": {"overallStressLevel": 27}}]
        ),
    })
    c = gpa.PersonalApiClient(FAKE_KEY, transport=t)
    assert c.get_sleep_data("2026-12-20") == {"dailySleepDTO": {"sleepTimeSeconds": 25200}}
    rhr = c.get_resting_heart_rate("2026-12-20")
    assert rhr["allMetrics"]["metricsMap"]["WELLNESS_RESTING_HEART_RATE"][0]["value"] == 48
    stress = c.get_all_day_stress("2026-12-20")  # dailyStress 404 → stats fallback
    assert stress["overallStressLevel"] == 27


@pytest.fixture
def api_key_mode(monkeypatch):
    t = FakeTransport({
        "/activitylist-service/": (200, []),
        "/sleep-service/": (200, {"sleepTimeSeconds": 27000}),
    })
    real = gpa.PersonalApiClient
    monkeypatch.setattr(gpa, "PersonalApiClient", lambda key: real(key, transport=t))
    monkeypatch.setenv("GARMIN_API_KEY", FAKE_KEY)
    monkeypatch.setenv("GARMIN_AUTH", "api_key")
    monkeypatch.setattr(garmin_mcp, "_client", None)
    yield t
    garmin_mcp._client = None


def test_status_reports_api_key_mode(api_key_mode):
    out = garmin_mcp.garmin_status()
    assert out["logged_in"] is True
    assert out["auth_mode"] == "api_key"
    assert "training readiness" in out["limits"]


def test_full_login_only_tool_says_not_available(api_key_mode):
    out = garmin_mcp.get_training_load()
    assert out["available"] is False
    assert "garmin_login" in out["next_step"]


def test_recovery_works_partially(api_key_mode):
    out = garmin_mcp.get_recovery()
    assert out["training_readiness"] is None
    assert out["sleep"]["weekly_avg_hours"] == 7.5


def test_auto_mode_falls_back_to_key(monkeypatch, api_key_mode):
    monkeypatch.setenv("GARMIN_AUTH", "auto")

    def no_login(**_):
        raise RuntimeError("no tokens")

    monkeypatch.setattr(garmin_mcp, "_login_with_recovery", no_login)
    assert garmin_mcp._is_api_key_client(garmin_mcp._get_client())


def test_auto_mode_without_key_keeps_login_error(monkeypatch):
    monkeypatch.delenv("GARMIN_API_KEY", raising=False)
    monkeypatch.setenv("GARMIN_AUTH", "auto")
    monkeypatch.setattr(garmin_mcp, "_client", None)

    def no_login(**_):
        raise RuntimeError("no tokens")

    monkeypatch.setattr(garmin_mcp, "_login_with_recovery", no_login)
    with pytest.raises(RuntimeError, match="garmin_login"):
        garmin_mcp._get_client()


def test_unfilled_desktop_placeholder_counts_as_no_key(monkeypatch):
    monkeypatch.setenv("GARMIN_API_KEY", "${user_config.garmin_api_key}")
    assert garmin_mcp._personal_api_key() is None


def test_unfilled_auth_mode_placeholder_means_auto(monkeypatch):
    monkeypatch.setenv("GARMIN_AUTH", "${user_config.auth_mode}")
    assert garmin_mcp._auth_mode() == "auto"


def test_api_key_only_checkbox(monkeypatch):
    monkeypatch.delenv("GARMIN_AUTH", raising=False)
    monkeypatch.setenv("GARMIN_API_KEY_ONLY", "true")
    assert garmin_mcp._auth_mode() == "api_key"
    monkeypatch.setenv("GARMIN_API_KEY_ONLY", "false")
    assert garmin_mcp._auth_mode() == "auto"


def test_tool_count_unchanged():
    tools = asyncio.run(garmin_mcp.mcp.list_tools())
    assert len(tools) == 28


def test_probe_reports_shape_not_values():
    t = FakeTransport({"/activitylist-service/": (200, [{"activityId": 123, "activityName": "Geheim"}])})
    c = gpa.PersonalApiClient(FAKE_KEY, transport=t)
    probe = c.probe()
    first = probe[0]
    assert first["status"] == 200 and first["length"] == 1
    assert first["item_keys"] == ["activityId", "activityName"]
    assert "Geheim" not in json.dumps(probe) and "123" not in json.dumps(probe)
    assert any(p.get("status") == 404 for p in probe)


def test_negative_stress_means_no_data():
    assert garmin_mcp._non_negative(-1) is None
    assert garmin_mcp._non_negative(27) == 27


def test_activities_are_paged_in_chunks_of_100():
    calls = []

    class T(FakeTransport):
        def __call__(self, method, url, headers):
            if url.endswith(gpa.TOKEN_PATH):
                return super().__call__(method, url, headers)
            calls.append(url)
            n = 100 if "start=0&" in url else 30
            return 200, json.dumps([{"activityId": i} for i in range(n)]).encode()

    c = gpa.PersonalApiClient(FAKE_KEY, transport=T({}))
    assert len(c.get_activities(0, 200)) == 130
    assert all("limit=100" in u for u in calls) and len(calls) == 2


def test_body_battery_levels_from_values_array():
    t = FakeTransport({"/wellness-service/wellness/bodyBattery/": (
        200, [{"charged": 40, "bodyBatteryValuesArray": [[1, 30], [2, 85], [3, 60]]}])})
    day = gpa.PersonalApiClient(FAKE_KEY, transport=t).get_body_battery("2026-12-19", "2026-12-20")[0]
    assert (day["highestBatteryLevel"], day["lowestBatteryLevel"], day["endOfDayBatteryLevel"]) == (85, 30, 60)


def test_probe_methods_never_raises():
    c = gpa.PersonalApiClient(FAKE_KEY, transport=FakeTransport({}))
    assert all("ok" in m for m in c.probe_methods())
