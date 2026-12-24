import json
import os
import urllib.error
import urllib.parse
import urllib.request

AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000")


class AuthServiceError(Exception):
    pass


def find_user(email: str) -> dict | None:
    query = urllib.parse.urlencode({"email": email})
    try:
        with urllib.request.urlopen(f"{AUTH_SERVICE_URL}/internal/users/by-email?{query}", timeout=3) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise AuthServiceError(str(e))
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise AuthServiceError(str(e))
