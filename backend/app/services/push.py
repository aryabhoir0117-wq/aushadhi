import base64
import json
import logging

import google.auth.transport.requests
import requests
from google.oauth2 import service_account
from starlette.concurrency import run_in_threadpool

from app.config import settings

log = logging.getLogger("uvicorn.error")
SCOPES = ["https://www.googleapis.com/auth/firebase.messaging"]
_creds = None


def configured():
    return bool(settings.fcm_project_id and settings.fcm_service_account_b64)


def _credentials():
    global _creds
    if _creds is None:
        info = json.loads(base64.b64decode(settings.fcm_service_account_b64))
        _creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    if not _creds.valid:
        _creds.refresh(google.auth.transport.requests.Request())
    return _creds


def _send_sync(token, title, body, data):
    try:
        creds = _credentials()
        url = f"https://fcm.googleapis.com/v1/projects/{settings.fcm_project_id}/messages:send"
        message = {
            "message": {
                "token": token,
                "notification": {"title": title, "body": body},
                "data": {k: str(v) for k, v in (data or {}).items()},
                "android": {"priority": "HIGH"},
            }
        }
        r = requests.post(
            url, json=message, headers={"Authorization": f"Bearer {creds.token}"}, timeout=15
        )
    except Exception:
        log.exception("Push send failed")
        return "failed"
    if r.status_code == 200:
        return "sent"
    if r.status_code == 404 or "UNREGISTERED" in r.text:
        return "invalid"
    log.warning("Push rejected: %s %s", r.status_code, r.text[:300])
    return "failed"


async def send_push(token, title, body, data=None):
    return await run_in_threadpool(_send_sync, token, title, body, data)
