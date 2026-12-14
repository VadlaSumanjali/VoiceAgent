"""Google OAuth2, Gmail API, and Google Calendar API providers."""

import secrets
from typing import Dict, List, Optional
from urllib.parse import urlencode
from fastapi import HTTPException
import httpx

from app.core.config import Settings

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar",
]


class GoogleOAuthService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._pending_states: Dict[str, str] = {}
        self._tokens: Dict[str, dict] = {}

    @property
    def credentials_configured(self) -> bool:
        return bool(
            self._settings.google_client_id and self._settings.google_client_secret
        )

    def get_status(self, user_id: str) -> dict:
        tok = self._tokens.get(user_id)
        return {
            "provider": "google",
            "credentials_configured": self.credentials_configured,
            "connected": bool(tok and tok.get("access_token")),
            "account_email": tok.get("account_email") if tok else None,
            "required_scopes": GOOGLE_SCOPES,
        }

    def build_auth_url(self, user_id: str) -> str:
        if not self.credentials_configured:
            raise HTTPException(
                status_code=503,
                detail="GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are not configured in backend/.env.",
            )
        state = secrets.token_urlsafe(24)
        self._pending_states[state] = user_id
        query = urlencode(
            {
                "client_id": self._settings.google_client_id,
                "redirect_uri": self._settings.google_redirect_uri,
                "response_type": "code",
                "scope": " ".join(GOOGLE_SCOPES),
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
            }
        )
        return f"{GOOGLE_AUTH_ENDPOINT}?{query}"

    def exchange_code(self, code: str, state: str) -> dict:
        user_id = self._pending_states.pop(state, None)
        if not user_id:
            raise HTTPException(status_code=400, detail="Invalid or expired OAuth state.")
        if not self.credentials_configured:
            raise HTTPException(
                status_code=503,
                detail="Google OAuth client credentials are not configured.",
            )
        with httpx.Client(timeout=15.0) as client:
            res = client.post(
                GOOGLE_TOKEN_ENDPOINT,
                data={
                    "code": code,
                    "client_id": self._settings.google_client_id,
                    "client_secret": self._settings.google_client_secret,
                    "redirect_uri": self._settings.google_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if res.status_code != 200:
                raise HTTPException(
                    status_code=502,
                    detail=f"Google token exchange failed ({res.status_code}).",
                )
            token_data = res.json()
        self._tokens[user_id] = token_data
        return self.get_status(user_id)

    def get_access_token(self, user_id: str) -> Optional[str]:
        tok = self._tokens.get(user_id)
        return tok.get("access_token") if tok else None

    def disconnect(self, user_id: str) -> dict:
        self._tokens.pop(user_id, None)
        return self.get_status(user_id)


class GmailApiProvider:
    """Gmail REST API client using OAuth2 access tokens."""

    def __init__(self, oauth: GoogleOAuthService, user_id: str = "local-user") -> None:
        self._oauth = oauth
        self._user_id = user_id

    @property
    def connected(self) -> bool:
        return bool(self._oauth.get_access_token(self._user_id))

    @property
    def account_email(self) -> Optional[str]:
        return self._oauth.get_status(self._user_id).get("account_email")

    def send_email(self, recipient: str, subject: str, body: str) -> tuple[bool, str]:
        import base64
        from email.message import EmailMessage as MimeEmail

        token = self._oauth.get_access_token(self._user_id)
        if not token:
            return (
                False,
                "Gmail OAuth is not connected yet. Connect Google in Settings to send emails.",
            )

        msg = MimeEmail()
        msg["To"] = recipient
        msg["Subject"] = subject
        msg.set_content(body)
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

        with httpx.Client(timeout=15.0) as client:
            res = client.post(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                headers={"Authorization": f"Bearer {token}"},
                json={"raw": raw},
            )
            if res.status_code not in (200, 201):
                return False, f"Gmail API error ({res.status_code}): {res.text}"
            return True, "Sent via Gmail API"


class GoogleCalendarApiProvider:
    """Google Calendar REST API client using OAuth2 access tokens."""

    def __init__(self, oauth: GoogleOAuthService, user_id: str = "local-user") -> None:
        self._oauth = oauth
        self._user_id = user_id

    def list_primary_events(self, time_min: str, time_max: str) -> List[dict]:
        token = self._oauth.get_access_token(self._user_id)
        if not token:
            raise HTTPException(
                status_code=503,
                detail="Google Calendar OAuth is not connected.",
            )
        with httpx.Client(timeout=15.0) as client:
            res = client.get(
                "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                headers={"Authorization": f"Bearer {token}"},
                params={
                    "timeMin": time_min,
                    "timeMax": time_max,
                    "singleEvents": "true",
                    "orderBy": "startTime",
                },
            )
            res.raise_for_status()
            return res.json().get("items", [])
