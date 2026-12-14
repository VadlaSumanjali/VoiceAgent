"""Supabase JWT verification, request user context, and Supabase Auth REST client."""

from contextvars import ContextVar, Token
from dataclasses import dataclass
import logging
import threading
from typing import Any, Dict, Optional
from fastapi import HTTPException, Request, status
import httpx
import jwt
from jwt import PyJWKClient

from app.core.config import Settings

logger = logging.getLogger(__name__)

# Holds the verified Bearer JWT for the active request/coroutine tree so repositories
# forward the authenticated caller's token to Supabase PostgREST under RLS.
_request_user_token: ContextVar[Optional[str]] = ContextVar(
    "voxa_request_user_token", default=None
)

# Holds the verified user_id for the active request context as defense-in-depth.
_request_user_id: ContextVar[Optional[str]] = ContextVar(
    "voxa_request_user_id", default=None
)

_jwks_lock = threading.Lock()
_jwks_clients: Dict[str, PyJWKClient] = {}


@dataclass(frozen=True)
class AuthenticatedUser:
    """Server-verified identity extracted from the Supabase JWT (or local dev mode)."""

    user_id: str
    email: Optional[str] = None
    role: str = "authenticated"
    access_token: Optional[str] = None
    expires_at: Optional[int] = None


def get_request_user_token() -> Optional[str]:
    """Return the verified user's JWT from the current async/request context."""
    return _request_user_token.get()


def get_request_user_id() -> Optional[str]:
    """Return the verified user_id from the current async/request context."""
    return _request_user_id.get()


def bind_request_auth_context(
    user_id: Optional[str], access_token: Optional[str]
) -> tuple[Token, Token]:
    """Bind verified identity and token into ContextVars for downstream services/MCP."""
    t_id = _request_user_id.set(user_id)
    t_tok = _request_user_token.set(access_token)
    return t_id, t_tok


def reset_request_auth_context(tokens: tuple[Token, Token]) -> None:
    """Restore previous ContextVar state cleanly when the HTTP request finishes."""
    t_id, t_tok = tokens
    _request_user_id.reset(t_id)
    _request_user_token.reset(t_tok)


def _get_jwk_client(jwks_url: str, *, force_refresh: bool = False) -> PyJWKClient:
    with _jwks_lock:
        if force_refresh or jwks_url not in _jwks_clients:
            _jwks_clients[jwks_url] = PyJWKClient(
                jwks_url, cache_jwk_set=True, lifespan=300, timeout=5
            )
        return _jwks_clients[jwks_url]


def verify_supabase_jwt(token: str, settings: Settings) -> AuthenticatedUser:
    """Verify Supabase JWT signature, algorithm allowlist, issuer, audience, exp, nbf, sub."""
    allowed_algs = settings.supabase_allowed_algorithms
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token header.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    alg = str(header.get("alg") or "").upper()
    if not alg or alg == "NONE" or alg not in allowed_algs:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unsupported JWT signing algorithm.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    signing_key: Any = None
    if alg == "HS256":
        if not settings.supabase_jwt_secret.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="HS256 JWT verification secret is not configured.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        signing_key = settings.supabase_jwt_secret
    else:
        jwks_url = settings.effective_supabase_jwks_url
        if not jwks_url:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Asymmetric JWT JWKS URL is not configured.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        try:
            jwk_client = _get_jwk_client(jwks_url)
            signing_key = jwk_client.get_signing_key_from_jwt(token).key
        except Exception:
            # Refresh cached JWKS once on unknown kid (key rotation)
            try:
                jwk_client = _get_jwk_client(jwks_url, force_refresh=True)
                signing_key = jwk_client.get_signing_key_from_jwt(token).key
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Unable to resolve JWT signing key.",
                    headers={"WWW-Authenticate": "Bearer"},
                ) from exc

    decode_kwargs: Dict[str, Any] = {
        "algorithms": [alg],
        "audience": settings.supabase_jwt_audience or "authenticated",
        "options": {
            "verify_signature": True,
            "verify_exp": True,
            "verify_nbf": True,
            "verify_aud": bool(settings.supabase_jwt_audience),
            "require": ["exp", "sub"],
        },
    }
    issuer = settings.effective_supabase_issuer
    if issuer:
        decode_kwargs["issuer"] = issuer
        decode_kwargs["options"]["verify_iss"] = True

    try:
        decoded = jwt.decode(token, signing_key, **decode_kwargs)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    sub = str(decoded.get("sub") or "").strip()
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token subject is missing.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    exp_raw = decoded.get("exp")
    expires_at = int(exp_raw) if isinstance(exp_raw, (int, float)) else None
    email = decoded.get("email")
    role = str(decoded.get("role") or "authenticated")

    return AuthenticatedUser(
        user_id=sub,
        email=str(email) if email else None,
        role=role,
        access_token=token,
        expires_at=expires_at,
    )


def _extract_bearer_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        return token or None
    return None


def resolve_authenticated_user(request: Request, settings: Settings) -> AuthenticatedUser:
    """Resolve verified AuthenticatedUser from the request, updating ContextVars."""
    cached = getattr(request.state, "authenticated_user", None)
    if isinstance(cached, AuthenticatedUser):
        bind_request_auth_context(cached.user_id, cached.access_token)
        return cached

    if not settings.supabase_auth_required:
        # In optional local mode, accept valid bearer tokens if provided, otherwise use local-user.
        token = _extract_bearer_token(request)
        if token and (settings.supabase_jwt_secret.strip() or settings.effective_supabase_jwks_url):
            user = verify_supabase_jwt(token, settings)
        else:
            user = AuthenticatedUser(
                user_id="local-user",
                email=None,
                role="local",
                access_token=None,
                expires_at=None,
            )
        request.state.authenticated_user = user
        bind_request_auth_context(user.user_id, user.access_token)
        return user

    token = _extract_bearer_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = verify_supabase_jwt(token, settings)
    request.state.authenticated_user = user
    bind_request_auth_context(user.user_id, user.access_token)
    return user


def resolve_optional_authenticated_user(
    request: Request, settings: Settings
) -> Optional[AuthenticatedUser]:
    """Resolve verified user if Bearer token is present; never errors for anonymous callers."""
    token = _extract_bearer_token(request)
    if not token:
        if not settings.supabase_auth_required:
            return AuthenticatedUser(user_id="local-user", role="local")
        return None
    try:
        user = verify_supabase_jwt(token, settings)
        request.state.authenticated_user = user
        bind_request_auth_context(user.user_id, user.access_token)
        return user
    except HTTPException:
        return None


def resolve_request_user_id(request: Request, settings: Settings) -> str:
    """Backward-compatible helper returning verified user_id string."""
    return resolve_authenticated_user(request, settings).user_id


class SupabaseAuthClient:
    """Proxies signup, login, refresh, and logout directly to Supabase GoTrue API."""

    def __init__(self, settings: Settings, http_client: Optional[httpx.Client] = None) -> None:
        self._settings = settings
        self._client = http_client

    @property
    def configured(self) -> bool:
        return bool(
            self._settings.supabase_url.strip()
            and self._settings.supabase_anon_key.strip()
        )

    def _base_auth_url(self) -> str:
        if not self.configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase Auth is not configured on this backend.",
            )
        return f"{self._settings.supabase_url.rstrip('/')}/auth/v1"

    def _headers(self, bearer_token: Optional[str] = None) -> Dict[str, str]:
        headers = {
            "apikey": self._settings.supabase_anon_key,
            "Content-Type": "application/json",
        }
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Optional[Dict[str, Any]] = None,
        bearer_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        url = f"{self._base_auth_url()}{path}"
        headers = self._headers(bearer_token=bearer_token)
        try:
            if self._client is not None:
                res = self._client.request(method, url, json=json_body, headers=headers)
            else:
                with httpx.Client(timeout=15.0) as client:
                    res = client.request(method, url, json=json_body, headers=headers)
        except httpx.RequestError as exc:
            logger.warning("Supabase Auth network error on %s: %s", path, type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service is temporarily unreachable.",
            ) from exc

        payload: Dict[str, Any] = {}
        if res.content:
            try:
                parsed = res.json()
                if isinstance(parsed, dict):
                    payload = parsed
            except ValueError:
                payload = {}

        if res.status_code >= 400:
            raw_msg = str(
                payload.get("error_description")
                or payload.get("msg")
                or payload.get("message")
                or payload.get("error")
                or ""
            ).lower()
            error_code = str(payload.get("error_code") or "").lower()
            if "email not confirmed" in raw_msg or error_code == "email_not_confirmed":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Please verify your email address before signing in.",
                )
            if "signup" in path and res.status_code in (400, 422):
                if "already registered" in raw_msg or error_code == "user_already_exists":
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="An account with this email already exists.",
                    )
                safe_msg = (
                    payload.get("msg")
                    or payload.get("message")
                    or "Invalid signup details. Please check your email and password."
                )
                raise HTTPException(
                    status_code=res.status_code,
                    detail=str(safe_msg),
                )
            if res.status_code in (400, 401):
                detail = "Invalid credentials or expired session."
                if "refresh" in path:
                    detail = "Refresh token is invalid or expired. Please sign in again."
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)
            if res.status_code == 422:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=payload.get("msg") or "Invalid signup parameters.",
                )
            if res.status_code == 429:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many authentication requests. Please wait before retrying.",
                )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Authentication provider returned an unexpected error.",
            )

        return payload

    @staticmethod
    def _sanitize_session(payload: Dict[str, Any]) -> Dict[str, Any]:
        raw_user = payload.get("user") if isinstance(payload.get("user"), dict) else {}
        user_meta = (
            raw_user.get("user_metadata")
            if isinstance(raw_user.get("user_metadata"), dict)
            else {}
        )
        safe_user = (
            {
                "id": raw_user.get("id"),
                "email": raw_user.get("email"),
                "display_name": user_meta.get("display_name")
                or user_meta.get("full_name")
                or "",
            }
            if raw_user.get("id")
            else None
        )
        access_token = payload.get("access_token")
        return {
            "access_token": access_token,
            "refresh_token": payload.get("refresh_token"),
            "expires_in": payload.get("expires_in"),
            "expires_at": payload.get("expires_at"),
            "token_type": payload.get("token_type", "bearer"),
            "user": safe_user,
            "email_confirmation_required": bool(safe_user and not access_token),
        }

    def signup(
        self, *, email: str, password: str, display_name: str = ""
    ) -> Dict[str, Any]:
        body: Dict[str, Any] = {
            "email": email,
            "password": password,
            "data": {"display_name": display_name} if display_name else {},
        }
        payload = self._request("POST", "/signup", json_body=body)
        return self._sanitize_session(payload)

    def login(self, *, email: str, password: str) -> Dict[str, Any]:
        payload = self._request(
            "POST",
            "/token?grant_type=password",
            json_body={"email": email, "password": password},
        )
        return self._sanitize_session(payload)

    def refresh(self, *, refresh_token: str) -> Dict[str, Any]:
        payload = self._request(
            "POST",
            "/token?grant_type=refresh_token",
            json_body={"refresh_token": refresh_token},
        )
        return self._sanitize_session(payload)

    def logout(self, *, access_token: str) -> Dict[str, Any]:
        self._request("POST", "/logout", bearer_token=access_token)
        return {"logged_out": True}
