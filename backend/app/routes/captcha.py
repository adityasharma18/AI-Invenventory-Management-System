"""
Cloudflare Turnstile CAPTCHA check.

Set TURNSTILE_SECRET_KEY on the server to turn it on. While it is unset the check is
skipped (so the app keeps working before the keys are configured).
"""
import json
import os
import urllib.parse
import urllib.request

from fastapi import HTTPException

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def captcha_enabled() -> bool:
    return bool(os.getenv("TURNSTILE_SECRET_KEY", "").strip())


def verify_captcha(token: str | None, remote_ip: str | None = None) -> None:
    """Raise 400 if the CAPTCHA token is missing or invalid. No-op when not configured."""
    secret = os.getenv("TURNSTILE_SECRET_KEY", "").strip()
    if not secret:
        return

    if not token:
        raise HTTPException(status_code=400, detail="Please complete the CAPTCHA check.")

    data = {"secret": secret, "response": token}
    if remote_ip:
        data["remoteip"] = remote_ip

    try:
        req = urllib.request.Request(VERIFY_URL, data=urllib.parse.urlencode(data).encode(), method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.load(resp)
    except Exception as e:
        print(f"[CAPTCHA ERROR] {e}")
        raise HTTPException(status_code=503, detail="Couldn't check the CAPTCHA right now. Please try again.")

    if not result.get("success"):
        print(f"[CAPTCHA FAILED] {result.get('error-codes')}")
        raise HTTPException(status_code=400, detail="CAPTCHA check failed. Please try again.")
