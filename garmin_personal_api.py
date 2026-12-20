"""
Optional second sign-in for the Garmin MCP server: Garmin's official
Personal API key.

Garmin lets every Connect user create a personal API key in the account
settings (Garmin Connect web → Settings → Personal API Key). The key is
exchanged for an access token that is valid for 24 hours, and that token
reads the user's own data from a separate host:

    POST https://personal.connectapi.garmin.com/personalapitoken-service/
         personal-api/personal-api-key/token
         Authorization: ApiKey <key>          → access token (JWT)
    GET  https://personal.connectapi.garmin.com/<path>
         Authorization: Bearer <token>

Docs: https://developer.garmin.com/gc-developer-program/personal/personal-api/

The personal host serves only a subset of Garmin Connect (activities,
FIT downloads, sleep, HRV, body battery, stress, heart rate, weight),
read-only. Training status, training readiness, VO2max, race predictions,
personal records, gear, endurance/hill score, lactate threshold, workouts,
calendar and training plans are NOT available there.

`PersonalApiClient` mimics the few `garminconnect.Garmin` methods the
server's tools call, with the same return shapes where Garmin allows it.
Every other method raises `PersonalApiNotAvailable`, which the server's
`_safe()` helper treats as "missing data", so tools still answer with
whatever the key can deliver.

The key itself is never logged, never written to disk by this module and
never included in error messages.
"""
from __future__ import annotations

import base64
import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

log = logging.getLogger("garmin-mcp.personal-api")

PERSONAL_API_HOST = "https://personal.connectapi.garmin.com"
TOKEN_PATH = "/personalapitoken-service/personal-api/personal-api-key/token"

# Renew the access token this long before it expires.
_TOKEN_MARGIN_S = 10 * 60
# Assumed lifetime when the token carries no readable `exp` claim.
_DEFAULT_TOKEN_TTL_S = 23 * 3600
_TIMEOUT_S = 30
_ACTIVITY_PAGE = 100

# HTTP statuses that mean "this endpoint is not part of the personal API"
# (or not for this day). They become missing data, not a failed tool.
_NOT_AVAILABLE_STATUSES = {400, 403, 404, 405, 410}

UNAVAILABLE_FEATURES = [
    "training readiness",
    "training status",
    "VO2max and race predictions",
    "personal records",
    "gear",
    "endurance score and hill score",
    "lactate threshold",
    "workouts, training calendar and training plans",
    "goals",
]


class PersonalApiError(Exception):
    """Base class for personal API errors (network, server, unexpected)."""


class PersonalApiNotAvailable(PersonalApiError):
    """The requested data is not offered by Garmin's personal API."""


class PersonalApiAuthError(PersonalApiError):
    """Garmin rejected the API key (wrong, deleted or expired)."""


class PersonalApiRateLimitError(PersonalApiError):
    """Garmin answered 429 Too Many Requests."""


# (method, url, headers) -> (status, body bytes)
Transport = Callable[[str, str, dict[str, str]], tuple[int, bytes]]


def _urllib_transport(method: str, url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    req = urllib.request.Request(url, method=method, headers=headers, data=b"" if method == "POST" else None)
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT_S) as resp:  # noqa: S310 - fixed https host
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read() or b""
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise PersonalApiError(f"Could not reach Garmin ({type(e).__name__}).") from e


def _jwt_expiry(token: str) -> float | None:
    """Read the `exp` claim of a JWT without verifying it (only for caching)."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    try:
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        exp = json.loads(base64.urlsafe_b64decode(payload)).get("exp")
        return float(exp) if isinstance(exp, (int, float)) else None
    except Exception:  # noqa: BLE001
        return None


def _extract_token(body: bytes) -> str:
    """The token endpoint answers with the raw JWT; accept JSON too, defensively."""
    text = body.decode("utf-8", errors="replace").strip()
    if text.startswith("{"):
        try:
            data = json.loads(text)
        except ValueError:
            data = {}
        for key in ("access_token", "accessToken", "token"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return ""
    return text.strip('"')


def _shape(data: Any) -> dict[str, Any]:
    """Describe JSON structure without values: type, keys, list length."""
    if isinstance(data, dict):
        out: dict[str, Any] = {"type": "object", "keys": sorted(data)[:40]}
        nested = {k: sorted(v)[:25] for k, v in data.items() if isinstance(v, dict)}
        if nested:
            out["nested_keys"] = dict(list(nested.items())[:6])
        lists = {k: len(v) for k, v in data.items() if isinstance(v, list)}
        if lists:
            out["list_lengths"] = lists
        return out
    if isinstance(data, list):
        out = {"type": "list", "length": len(data)}
        if data and isinstance(data[0], dict):
            out["item_keys"] = sorted(data[0])[:40]
            nested = {k: sorted(v)[:25] for k, v in data[0].items() if isinstance(v, dict)}
            if nested:
                out["item_nested_keys"] = dict(list(nested.items())[:6])
        return out
    return {"type": type(data).__name__}


def _add_body_battery_levels(day: dict[str, Any]) -> None:
    """Derive highest / lowest / latest level from bodyBatteryValuesArray.

    Entries look like [timestamp_ms, level] (sometimes with extra fields);
    the level is the last number between 0 and 100 in each entry.
    """
    levels: list[float] = []
    for entry in day.get("bodyBatteryValuesArray") or []:
        if not isinstance(entry, list):
            continue
        for v in reversed(entry[1:]):
            if isinstance(v, (int, float)) and 0 <= v <= 100:
                levels.append(v)
                break
    if levels:
        day.setdefault("highestBatteryLevel", max(levels))
        day.setdefault("lowestBatteryLevel", min(levels))
        day.setdefault("endOfDayBatteryLevel", levels[-1])


class PersonalApiClient:
    """Read-only Garmin client backed by the official personal API key."""

    auth_mode = "api_key"

    def __init__(self, api_key: str, transport: Transport | None = None,
                 host: str = PERSONAL_API_HOST) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("Personal API key is empty.")
        self._api_key = api_key.strip()
        self._transport = transport or _urllib_transport
        self._host = host.rstrip("/")
        self._token: str | None = None
        self._token_expires_at = 0.0
        self._lock = threading.Lock()

    def __repr__(self) -> str:  # never show the key
        return "PersonalApiClient(<key hidden>)"

    # --- token handling -------------------------------------------------

    def _fetch_token(self) -> None:
        status, body = self._transport(
            "POST",
            self._host + TOKEN_PATH,
            {"Authorization": f"ApiKey {self._api_key}", "Accept": "*/*"},
        )
        if status in (400, 401, 403):
            raise PersonalApiAuthError(
                "Garmin rejected the personal API key (wrong, deleted or expired). "
                "Create a new key in Garmin Connect → Settings → Personal API Key."
            )
        if status == 429:
            raise PersonalApiRateLimitError("Garmin rate limit reached; try again later.")
        if status != 200:
            raise PersonalApiError(f"Garmin token service answered HTTP {status}.")
        token = _extract_token(body)
        if not token:
            raise PersonalApiError("Garmin token service returned no token.")
        self._token = token
        self._token_expires_at = _jwt_expiry(token) or (time.time() + _DEFAULT_TOKEN_TTL_S)
        log.info("Personal API access token obtained")

    def _access_token(self, force: bool = False) -> str:
        with self._lock:
            if force or not self._token or time.time() > self._token_expires_at - _TOKEN_MARGIN_S:
                self._fetch_token()
            assert self._token is not None
            return self._token

    def check(self) -> None:
        """Exchange the key for a token; raises PersonalApiAuthError if rejected."""
        self._access_token(force=True)

    # --- HTTP -----------------------------------------------------------

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = self._host + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        for attempt in range(2):
            headers = {
                "Authorization": f"Bearer {self._access_token(force=attempt > 0)}",
                "Accept": "application/json",
            }
            status, body = self._transport("GET", url, headers)
            if status == 401 and attempt == 0:
                continue  # token expired early: mint a new one once
            break
        if status == 401:
            raise PersonalApiAuthError(
                "Garmin rejected the personal API token. The key may have expired; "
                "create a new one in Garmin Connect → Settings → Personal API Key."
            )
        if status == 429:
            raise PersonalApiRateLimitError("Garmin rate limit reached; try again later.")
        if status in _NOT_AVAILABLE_STATUSES:
            raise PersonalApiNotAvailable(f"{path} is not available with the personal API key (HTTP {status}).")
        if status == 204 or (200 <= status < 300 and not body.strip()):
            return None
        if not 200 <= status < 300:
            raise PersonalApiError(f"Garmin answered HTTP {status} for {path}.")
        try:
            return json.loads(body)
        except ValueError as e:
            raise PersonalApiError(f"Garmin returned no JSON for {path}.") from e

    # --- garminconnect-compatible methods ---------------------------------

    def get_full_name(self) -> str | None:
        # The social profile (and with it the name) is not on the personal host.
        return None

    def get_activities(self, start: int = 0, limit: int = 20,
                       activitytype: str | None = None) -> Any:
        # The personal host returns at most ~100 activities per call (and may
        # reject larger limits), so page through in chunks.
        out: list[Any] = []
        offset = start
        while len(out) < limit:
            chunk = min(_ACTIVITY_PAGE, limit - len(out))
            params: dict[str, Any] = {"start": str(offset), "limit": str(chunk)}
            if activitytype:
                params["activityType"] = activitytype
            page = self._get("/activitylist-service/activities/search/activities", params)
            if not isinstance(page, list) or not page:
                break
            out.extend(page)
            if len(page) < chunk:
                break
            offset += len(page)
        return out

    def get_activity(self, activity_id: int | str) -> Any:
        return self._get(f"/activity-service/activity/{int(activity_id)}")

    # Activity sub-resources: not documented for the personal host. Tried as
    # on Garmin Connect; a 404 simply becomes missing data.
    def get_activity_splits(self, activity_id: int | str) -> Any:
        return self._get(f"/activity-service/activity/{int(activity_id)}/splits")

    def get_activity_split_summaries(self, activity_id: int | str) -> Any:
        return self._get(f"/activity-service/activity/{int(activity_id)}/split_summaries")

    def get_activity_hr_in_timezones(self, activity_id: int | str) -> Any:
        return self._get(f"/activity-service/activity/{int(activity_id)}/hrTimeInZones")

    def get_activity_power_in_timezones(self, activity_id: int | str) -> Any:
        return self._get(f"/activity-service/activity/{int(activity_id)}/powerTimeInZones")

    def get_activity_exercise_sets(self, activity_id: int | str) -> Any:
        return self._get(f"/activity-service/activity/{int(activity_id)}/exerciseSets")

    def get_hrv_data(self, cdate: str) -> Any:
        return self._get(f"/hrv-service/hrv/{cdate}")

    def get_sleep_data(self, cdate: str) -> Any:
        data = self._get("/sleep-service/sleep/dailySleep", {"date": cdate})
        # Garmin Connect wraps the night in `dailySleepDTO`; keep that shape.
        if isinstance(data, dict) and "dailySleepDTO" not in data and (
            "sleepTimeSeconds" in data or "sleepScores" in data
        ):
            return {"dailySleepDTO": data}
        return data

    def get_body_battery(self, startdate: str, enddate: str | None = None) -> Any:
        data = self._get(
            "/wellness-service/wellness/bodyBattery/reports/daily",
            {"startDate": startdate, "endDate": enddate or startdate},
        )
        if isinstance(data, list):
            for day in data:
                if isinstance(day, dict):
                    _add_body_battery_levels(day)
        return data

    def get_resting_heart_rate(self, cdate: str) -> Any:
        data = self._get("/wellness-service/wellness/dailyHeartRate", {"date": cdate})
        rhr = data.get("restingHeartRate") if isinstance(data, dict) else None
        if not isinstance(rhr, (int, float)):
            return None
        # Same shape as garminconnect's get_resting_heart_rate().
        return {"allMetrics": {"metricsMap": {"WELLNESS_RESTING_HEART_RATE": [
            {"value": rhr, "calendarDate": cdate}
        ]}}}

    def get_all_day_stress(self, cdate: str) -> Any:
        try:
            return self._get(f"/wellness-service/wellness/dailyStress/{cdate}")
        except PersonalApiNotAvailable:
            pass
        data = self._get(f"/usersummary-service/stats/stress/daily/{cdate}/{cdate}")
        item = data[0] if isinstance(data, list) and data else data
        if isinstance(item, dict) and isinstance(item.get("values"), dict):
            return {**item["values"], "calendarDate": item.get("calendarDate", cdate)}
        return item

    def probe(self) -> list[dict[str, Any]]:
        """Call known endpoints and report only status codes and data shape.

        For debugging which paths the personal host serves. Returns field
        names, list lengths and HTTP status, never the values themselves.
        """
        from datetime import date, timedelta

        today = date.today()
        d1 = (today - timedelta(days=1)).isoformat()
        d7 = (today - timedelta(days=7)).isoformat()
        d30 = (today - timedelta(days=30)).isoformat()
        t = today.isoformat()
        acts = "/activitylist-service/activities/search/activities"
        checks: list[tuple[str, dict[str, Any] | None]] = [
            (acts, {"start": "0", "limit": "5"}),
            (acts, {"limit": "5"}),
            (acts, {"startDate": d30, "endDate": t, "limit": "5"}),
            (acts, None),
            ("/activitylist-service/activities/search/activities/", {"start": "0", "limit": "5"}),
            (f"/hrv-service/hrv/{d1}", None),
            (f"/hrv-service/hrv/daily/{d7}/{t}", None),
            ("/sleep-service/sleep/dailySleep", {"date": d1}),
            ("/sleep-service/sleep/dailySleepSummariesByDate", {"startDate": d7, "endDate": t}),
            ("/wellness-service/wellness/bodyBattery/reports/daily", {"startDate": d7, "endDate": t}),
            ("/wellness-service/wellness/dailyHeartRate", {"date": d1}),
            ("/usersummary-service/usersummary/daily", {"calendarDate": d1}),
            ("/usersummary-service/v2/dailysummaries", {"startDate": d7, "endDate": t}),
            (f"/usersummary-service/stats/stress/daily/{d7}/{t}", None),
            (f"/wellness-service/wellness/dailyStress/{d1}", None),
            (f"/usersummary-service/stats/steps/daily/{d7}/{t}", None),
            ("/userprofile-service/userprofile/settings", None),
            (f"/wellnessactivity-service/activity/summary/range/{d30}/{t}", None),
        ]
        out: list[dict[str, Any]] = []
        for path, params in checks:
            url = self._host + path
            if params:
                url += "?" + urllib.parse.urlencode(params)
            entry: dict[str, Any] = {"path": path, "params": sorted(params) if params else []}
            try:
                status, body = self._transport(
                    "GET", url,
                    {"Authorization": f"Bearer {self._access_token()}", "Accept": "application/json"},
                )
            except PersonalApiError as e:
                entry["error"] = str(e)
                out.append(entry)
                continue
            entry["status"] = status
            try:
                data = json.loads(body) if body.strip() else None
            except ValueError:
                data = None
                entry["body"] = "not JSON"
            if not 200 <= status < 300:
                # Garmin's error text (no personal data), shortened.
                entry["error_text"] = body.decode("utf-8", "replace")[:160]
            entry.update(_shape(data))
            out.append(entry)
        return out

    def probe_methods(self) -> list[dict[str, Any]]:
        """Run the client methods the tools use; report shape and fill rate only."""
        from datetime import date, timedelta

        today = date.today()
        d1 = (today - timedelta(days=1)).isoformat()
        d7 = (today - timedelta(days=7)).isoformat()
        t = today.isoformat()

        def filled(items: Any, key: str) -> Any:
            if isinstance(items, list):
                return sum(1 for i in items if isinstance(i, dict) and i.get(key) is not None)
            return None

        checks: list[tuple[str, Callable[[], Any], Callable[[Any], dict[str, Any]]]] = [
            ("get_activities(0,200)", lambda: self.get_activities(0, 200),
             lambda r: {"len": len(r) if isinstance(r, list) else None,
                        "with_startTimeLocal": filled(r, "startTimeLocal")}),
            ("get_sleep_data(yesterday)", lambda: self.get_sleep_data(d1),
             lambda r: {"has_dto": isinstance(r, dict) and "dailySleepDTO" in r,
                        "sleepTimeSeconds_set": isinstance(r, dict) and
                        (r.get("dailySleepDTO") or {}).get("sleepTimeSeconds") is not None}),
            ("get_sleep_data(today)", lambda: self.get_sleep_data(t),
             lambda r: {"has_dto": isinstance(r, dict) and "dailySleepDTO" in r,
                        "sleepTimeSeconds_set": isinstance(r, dict) and
                        (r.get("dailySleepDTO") or {}).get("sleepTimeSeconds") is not None}),
            ("get_body_battery(7d)", lambda: self.get_body_battery(d7, t),
             lambda r: {"len": len(r) if isinstance(r, list) else None,
                        "charged_set": filled(r, "charged"),
                        "levels_set": filled(r, "highestBatteryLevel"),
                        "last_item_charged_set": isinstance(r, list) and bool(r)
                        and isinstance(r[-1], dict) and r[-1].get("charged") is not None}),
            ("get_resting_heart_rate(today)", lambda: self.get_resting_heart_rate(t),
             lambda r: {"set": r is not None}),
            ("get_resting_heart_rate(yesterday)", lambda: self.get_resting_heart_rate(d1),
             lambda r: {"set": r is not None}),
            ("get_hrv_data(yesterday)", lambda: self.get_hrv_data(d1),
             lambda r: {"type": type(r).__name__}),
        ]
        out: list[dict[str, Any]] = []
        for name, call, describe in checks:
            entry: dict[str, Any] = {"method": name}
            try:
                entry.update(describe(call()))
                entry["ok"] = True
            except Exception as e:  # noqa: BLE001 - diagnostics
                entry["ok"] = False
                entry["error"] = f"{type(e).__name__}: {e}"[:200]
            out.append(entry)
        return out

    def __getattr__(self, name: str) -> Any:
        # Any other garminconnect method (training status, VO2max, gear, ...)
        # is not part of the personal API.
        if name.startswith("get_"):
            def _unavailable(*_args: Any, **_kwargs: Any) -> Any:
                raise PersonalApiNotAvailable(
                    f"{name} is not available with the personal API key. "
                    "Use garmin_login for full Garmin Connect data."
                )
            return _unavailable
        raise AttributeError(name)
