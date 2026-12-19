import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

import jwt
from django.conf import settings
from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWKClientError
from jwt.exceptions import (
    ExpiredSignatureError,
    InvalidAlgorithmError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidSignatureError,
    ImmatureSignatureError,
    MissingRequiredClaimError,
    PyJWTError,
)


class SupabaseAuthError(Exception):
    def __init__(self, message, *, status_code=None, error_code=None):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class SupabaseUnavailable(SupabaseAuthError):
    pass


class SupabaseConfigurationError(SupabaseUnavailable):
    pass


_jwks_client = None


def _auth_config():
    if not settings.SUPABASE_URL or not settings.SUPABASE_ANON_KEY:
        raise SupabaseConfigurationError(
            "Supabase authentication is not configured."
        )
    supabase_url = urlsplit(settings.SUPABASE_URL)
    if (
        supabase_url.scheme != "https"
        or not supabase_url.hostname
        or supabase_url.path not in ("", "/")
        or supabase_url.query
        or supabase_url.fragment
        or supabase_url.username
        or supabase_url.password
    ):
        raise SupabaseConfigurationError(
            "The Supabase project URL must be a valid HTTPS URL."
        )
    return settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY


def _request(method, endpoint, payload=None, access_token=None, query=None):
    base_url, anon_key = _auth_config()
    url = f"{base_url}/auth/v1/{endpoint}"
    if query:
        url = f"{url}?{urlencode(query)}"
    headers = {
        "apikey": anon_key,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"

    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=10) as response:
            data = response.read()
    except HTTPError as exc:
        try:
            details = json.loads(exc.read().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            details = {}
        if not isinstance(details, dict):
            details = {}
        error_code = details.get("code") or details.get("error_code")
        if not isinstance(error_code, str):
            error_code = None
        message = (
            details.get("msg")
            or details.get("message")
            or details.get("error_description")
            or "Supabase rejected the authentication request."
        )
        raise SupabaseAuthError(
            str(message),
            status_code=exc.code,
            error_code=error_code,
        ) from None
    except (TimeoutError, URLError, OSError) as exc:
        raise SupabaseUnavailable(
            "Supabase authentication is temporarily unavailable."
        ) from exc

    if not data:
        return {}
    try:
        response_data = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SupabaseUnavailable(
            "Supabase returned an invalid authentication response."
        ) from exc
    if not isinstance(response_data, dict):
        raise SupabaseUnavailable(
            "Supabase returned an invalid authentication response."
        )
    return response_data


def signup(email, password, display_name):
    return _request(
        "POST",
        "signup",
        {
            "email": email,
            "password": password,
            "data": {"display_name": display_name},
        },
    )


def login_with_password(email, password):
    return _request(
        "POST",
        "token",
        {"email": email, "password": password},
        query={"grant_type": "password"},
    )


def revoke_session(access_token):
    return _request(
        "POST",
        "logout",
        access_token=access_token,
    )


def refresh_session(refresh_token):
    return _request(
        "POST",
        "token",
        {"refresh_token": refresh_token},
        query={"grant_type": "refresh_token"},
    )


def verify_access_token(access_token):
    global _jwks_client

    base_url, _ = _auth_config()
    issuer = settings.SUPABASE_JWT_ISSUER
    if not issuer:
        raise SupabaseConfigurationError(
            "The Supabase JWT issuer is not configured."
        )
    if _jwks_client is None:
        _jwks_client = PyJWKClient(
            f"{base_url}/auth/v1/.well-known/jwks.json",
            cache_keys=True,
            lifespan=settings.SUPABASE_JWKS_CACHE_SECONDS,
            timeout=5,
        )
    try:
        signing_key = _jwks_client.get_signing_key_from_jwt(access_token)
        claims = jwt.decode(
            access_token,
            signing_key.key,
            algorithms=["ES256", "RS256"],
            audience=settings.SUPABASE_JWT_AUDIENCE,
            issuer=issuer,
            leeway=settings.SUPABASE_JWT_LEEWAY_SECONDS,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except PyJWKClientConnectionError as exc:
        raise SupabaseUnavailable(
            "Supabase signing keys are temporarily unavailable."
        ) from exc
    except PyJWKClientError as exc:
        raise SupabaseAuthError(
            "Supabase signing key was not found in the JWKS."
        ) from exc
    except ExpiredSignatureError as exc:
        raise SupabaseAuthError(
            "Supabase access token has expired."
        ) from exc
    except ImmatureSignatureError as exc:
        try:
            unverified_claims = jwt.decode(
                access_token,
                options={
                    "verify_signature": False,
                    "verify_exp": False,
                    "verify_iat": False,
                    "verify_nbf": False,
                    "verify_aud": False,
                    "verify_iss": False,
                },
            )
            nbf = float(unverified_claims.get("nbf", time.time()))
            seconds_ahead = max(0, round(nbf - time.time()))
        except (PyJWTError, TypeError, ValueError):
            seconds_ahead = None
        if seconds_ahead is None:
            reason = "the token is not valid yet"
        else:
            reason = (
                f"the token is not valid for another {seconds_ahead} seconds"
            )
        raise SupabaseAuthError(
            "Supabase access token is not yet valid; "
            f"{reason}. Check that the computer clock is synchronized."
        ) from exc
    except InvalidSignatureError as exc:
        raise SupabaseAuthError(
            "Supabase access token signature is invalid."
        ) from exc
    except InvalidAudienceError as exc:
        raise SupabaseAuthError(
            "Supabase access token audience does not match the configured audience."
        ) from exc
    except InvalidIssuerError as exc:
        raise SupabaseAuthError(
            "Supabase access token issuer does not match the configured issuer."
        ) from exc
    except InvalidAlgorithmError as exc:
        raise SupabaseAuthError(
            "Supabase access token uses an unsupported signing algorithm."
        ) from exc
    except MissingRequiredClaimError as exc:
        raise SupabaseAuthError(
            "Supabase access token is missing a required claim."
        ) from exc
    except (PyJWTError, ValueError) as exc:
        raise SupabaseAuthError(
            f"Supabase access token validation failed ({type(exc).__name__})."
        ) from exc
    return claims
