import time

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect

from .services import (
    SupabaseAuthError,
    SupabaseUnavailable,
    refresh_session,
    verify_access_token,
)


class SupabaseSessionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if request.path.startswith(("/auth/", "/static/", "/admin/")):
            return None

        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())

        if not request.user.is_active:
            logout(request)
            return redirect(settings.LOGIN_URL)

        access_token = request.session.get("supabase_access_token")
        refresh_token = request.session.get("supabase_refresh_token")
        identity = getattr(request.user, "supabase_identity", None)
        if not access_token or identity is None:
            logout(request)
            return redirect(settings.LOGIN_URL)

        if request.session.get("supabase_expires_at", 0) <= time.time() + 30:
            if not refresh_token:
                logout(request)
                return redirect(settings.LOGIN_URL)
            try:
                session_data = refresh_session(refresh_token)
                access_token = session_data["access_token"]
                claims = verify_access_token(access_token)
                self._store_session(request, session_data, claims)
            except SupabaseUnavailable:
                return self._unavailable_response()
            except (SupabaseAuthError, KeyError, TypeError):
                logout(request)
                return redirect(settings.LOGIN_URL)
        else:
            try:
                claims = verify_access_token(access_token)
            except SupabaseUnavailable:
                return self._unavailable_response()
            except SupabaseAuthError:
                logout(request)
                return redirect(settings.LOGIN_URL)

        if str(claims.get("sub")) != str(identity.supabase_uid):
            logout(request)
            return redirect(settings.LOGIN_URL)
        return None

    @staticmethod
    def _store_session(request, session_data, claims):
        if not session_data.get("refresh_token"):
            raise SupabaseAuthError("Supabase refresh token is missing.")
        request.session["supabase_access_token"] = session_data["access_token"]
        request.session["supabase_refresh_token"] = session_data[
            "refresh_token"
        ]
        request.session["supabase_expires_at"] = claims["exp"]

    @staticmethod
    def _unavailable_response():
        from django.http import HttpResponse

        return HttpResponse(
            "Authentication service is temporarily unavailable.",
            status=503,
            content_type="text/plain",
        )
