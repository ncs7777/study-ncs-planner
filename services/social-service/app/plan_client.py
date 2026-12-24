import json
import os
import urllib.error
import urllib.request

PLAN_SERVICE_URL = os.getenv("PLAN_SERVICE_URL", "http://plan-service:8000")


class PlanServiceError(Exception):
    pass


def get_progress(user_id: int) -> dict:
    url = f"{PLAN_SERVICE_URL}/internal/progress/{user_id}"
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return json.load(r)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise PlanServiceError(str(e))


def get_plan(plan_id: int) -> dict | None:
    try:
        with urllib.request.urlopen(f"{PLAN_SERVICE_URL}/internal/plans/{plan_id}", timeout=3) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise PlanServiceError(str(e))
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise PlanServiceError(str(e))


def plan_service_is_alive() -> bool:
    try:
        with urllib.request.urlopen(f"{PLAN_SERVICE_URL}/api/plans/health", timeout=3) as r:
            return json.load(r).get("status") == "ok"
    except Exception:
        return False
