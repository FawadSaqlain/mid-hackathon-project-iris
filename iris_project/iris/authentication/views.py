import logging
import time
import uuid

from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from iris.models import SupabaseIdentity

from .forms import LoginForm, SignupForm
from .services import (
    SupabaseAuthError,
    SupabaseConfigurationError,
    SupabaseUnavailable,
    login_with_password,
    refresh_session,
    revoke_session,
    signup as supabase_signup,
    verify_access_token,
)


logger = logging.getLogger(__name__)


def _establish_session(request, session_data):
    if not isinstance(session_data, dict):
        raise SupabaseAuthError("Supabase returned an invalid session.")
    access_token = session_data.get("access_token")
    refresh_token = session_data.get("refresh_token")
    if not access_token or not refresh_token:
        raise SupabaseAuthError(
            "Supabase did not return a complete authenticated session."
        )

    claims = verify_access_token(access_token)
    try:
        supabase_uid = uuid.UUID(str(claims["sub"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise SupabaseAuthError(
            "Supabase returned an invalid account identifier."
        ) from exc

    user_data = session_data.get("user")
    if not isinstance(user_data, dict):
        user_data = {}
    response_uid = user_data.get("id")
    if response_uid:
        try:
            response_uid = uuid.UUID(str(response_uid))
        except (ValueError, TypeError) as exc:
            raise SupabaseAuthError(
                "Supabase returned an invalid account identifier."
            ) from exc
        if response_uid != supabase_uid:
            raise SupabaseAuthError(
                "The authenticated Supabase account did not match its token."
            )
    email = user_data.get("email") or claims.get("email")
    if not email:
        raise SupabaseAuthError(
            "The authenticated Supabase account has no email address."
        )
    user_metadata = user_data.get("user_metadata")
    if not isinstance(user_metadata, dict):
        user_metadata = claims.get("user_metadata")
    if not isinstance(user_metadata, dict):
        user_metadata = {}
    display_name = user_metadata.get("display_name") or email

    try:
        with transaction.atomic():
            identity = (
                SupabaseIdentity.objects.select_related("user")
                .filter(supabase_uid=supabase_uid)
                .first()
            )
            if identity is None:
                user_model = get_user_model()
                user = user_model.objects.create_user(
                    username=f"supabase_{supabase_uid.hex}",
                    email=email,
                    first_name=str(display_name)[:150],
                )
                identity = SupabaseIdentity.objects.create(
                    user=user,
                    supabase_uid=supabase_uid,
                )
            else:
                user = identity.user
                if user.email != email:
                    user.email = email
                    user.save(update_fields=["email"])
    except IntegrityError as exc:
        raise SupabaseAuthError(
            "The Supabase identity could not be linked to a local account."
        ) from exc

    auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session.cycle_key()
    request.session["supabase_access_token"] = access_token
    request.session["supabase_refresh_token"] = refresh_token
    request.session["supabase_expires_at"] = claims["exp"]
    return identity


def _safe_next(request):
    candidate = request.POST.get("next") or request.GET.get("next") or ""
    if url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return reverse("home")


@never_cache
@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            session_data = login_with_password(
                form.cleaned_data["email"],
                form.cleaned_data["password"],
            )
            _establish_session(request, session_data)
        except SupabaseConfigurationError:
            messages.error(
                request,
                "Supabase authentication is not configured. Add SUPABASE_URL and SUPABASE_ANON_KEY to the server environment, then restart IRIS.",
            )
        except SupabaseUnavailable:
            messages.error(
                request,
                "Authentication is temporarily unavailable. Try again shortly.",
            )
        except SupabaseAuthError as exc:
            if exc.status_code is not None:
                messages.error(request, "Email or password is incorrect.")
            else:
                logger.warning(
                    "Supabase login session could not be established "
                    "(reason=%s).",
                    str(exc),
                )
                messages.error(
                    request,
                    "Supabase accepted the login, but IRIS could not validate "
                    f"the session: {exc}",
                )
        else:
            return redirect(_safe_next(request))
    return render(
        request,
        "authentication/login.html",
        {"form": form},
    )


@never_cache
@require_http_methods(["GET", "POST"])
def signup_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            session_data = supabase_signup(
                form.cleaned_data["email"],
                form.cleaned_data["password"],
                form.cleaned_data["display_name"],
            )
            if not session_data.get("access_token") or not session_data.get(
                "refresh_token"
            ):
                messages.error(
                    request,
                    "Supabase did not start a session. Turn off email confirmation in Supabase Auth, then try registering again.",
                )
                return render(
                    request,
                    "authentication/signup.html",
                    {"form": form},
                )
            _establish_session(request, session_data)
        except SupabaseConfigurationError:
            messages.error(
                request,
                "Supabase authentication is not configured. Add SUPABASE_URL and SUPABASE_ANON_KEY to the server environment, then restart IRIS.",
            )
            return render(
                request,
                "authentication/signup.html",
                {"form": form},
            )
        except SupabaseUnavailable:
            messages.error(
                request,
                "Could not reach Supabase. Check the server connection and try again.",
            )
            return render(
                request,
                "authentication/signup.html",
                {"form": form},
            )
        except SupabaseAuthError as exc:
            if exc.status_code is not None:
                error_code = exc.error_code or "not_provided"
                logger.warning(
                    "Supabase signup request rejected (HTTP %s, code=%s).",
                    exc.status_code,
                    error_code,
                )
                if error_code in {"user_already_exists", "email_exists"}:
                    message = (
                        "An account with this email already exists. "
                        "Try signing in instead."
                    )
                elif error_code == "weak_password":
                    message = (
                        "Supabase rejected this password. Choose a stronger "
                        "password that meets your project's password policy."
                    )
                elif error_code == "signup_disabled":
                    message = (
                        "Signups are disabled in Supabase. Enable new user "
                        "signups in the Supabase Auth settings."
                    )
                else:
                    message = (
                        "Supabase rejected the signup "
                        f"(HTTP {exc.status_code}, code: {error_code}). "
                        "Check the Supabase Auth settings and terminal output."
                    )
            else:
                reason = str(exc)
                logger.warning(
                    "Supabase returned a signup session IRIS could not establish "
                    "(reason=%s).",
                    reason,
                )
                if reason == (
                    "The Supabase identity could not be linked to a local account."
                ):
                    message = (
                        "Supabase created the account, but IRIS could not link "
                        "it to its local user record. Check the terminal for "
                        "the safe diagnostic reason."
                    )
                elif reason.startswith("Supabase access token"):
                    message = (
                        "Supabase created the account, but IRIS rejected its "
                        f"access token: {reason}"
                    )
                else:
                    message = (
                        "Supabase responded, but IRIS could not establish the "
                        "signup session. Check the terminal for the safe "
                        "diagnostic reason."
                    )
            messages.error(request, message)
        else:
            return redirect(_safe_next(request))
    return render(
        request,
        "authentication/signup.html",
        {"form": form},
    )


@require_POST
def logout_view(request):
    access_token = request.session.get("supabase_access_token")
    refresh_token = request.session.get("supabase_refresh_token")
    expires_at = request.session.get("supabase_expires_at", 0)
    auth_logout(request)
    if access_token or refresh_token:
        try:
            if not access_token or expires_at <= time.time() + 30:
                if not refresh_token:
                    raise SupabaseAuthError(
                        "Supabase refresh token is unavailable."
                    )
                session_data = refresh_session(refresh_token)
                access_token = session_data.get("access_token")
                if not access_token:
                    raise SupabaseAuthError(
                        "Supabase did not return an access token."
                    )
            revoke_session(access_token)
        except SupabaseUnavailable:
            logger.warning("Supabase logout revocation could not be reached.")
            messages.warning(
                request,
                "Your IRIS session ended, but Supabase sign-out could not be confirmed.",
            )
        except SupabaseAuthError:
            logger.warning("Supabase rejected a logout revocation request.")
            messages.warning(
                request,
                "Your IRIS session ended, but Supabase sign-out could not be confirmed.",
            )
    return redirect("login")
