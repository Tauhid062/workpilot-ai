from django.conf import settings
from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core import audit
from apps.core.exceptions import DetailSerializer, ServiceError

from . import serializers as s
from . import services

User = get_user_model()


class SessionSerializer(s.serializers.Serializer):
    access = s.serializers.CharField()
    user = s.UserSerializer()


class AccessSerializer(s.serializers.Serializer):
    access = s.serializers.CharField()


class OnboardingResponseSerializer(s.serializers.Serializer):
    user = s.UserSerializer()
    organization_id = s.serializers.UUIDField(allow_null=True)


class RefreshRequestSerializer(s.serializers.Serializer):
    refresh = s.serializers.CharField(required=False, help_text="Optional; browsers use the httpOnly cookie.")


def _set_refresh_cookie(response, refresh: str):
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        refresh,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=settings.SECURE_COOKIES,
        samesite="Strict",
        path=settings.REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response):
    response.delete_cookie(settings.REFRESH_COOKIE_NAME, path=settings.REFRESH_COOKIE_PATH, samesite="Strict")


def _session_response(user, status_code=status.HTTP_200_OK):
    refresh = RefreshToken.for_user(user)
    response = Response(
        {"access": str(refresh.access_token), "user": s.UserSerializer(user).data}, status=status_code
    )
    _set_refresh_cookie(response, str(refresh))
    return response


class AuthThrottleMixin:
    throttle_scope = "auth"

    def get_throttles(self):
        from rest_framework.throttling import ScopedRateThrottle

        return [ScopedRateThrottle()]


class RegisterView(AuthThrottleMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(request=s.RegisterSerializer, responses={201: SessionSerializer})
    def post(self, request):
        ser = s.RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = services.register_user(**ser.validated_data, request=request)
        return _session_response(user, status.HTTP_201_CREATED)


class LoginView(AuthThrottleMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(request=s.LoginSerializer, responses={200: SessionSerializer})
    def post(self, request):
        ser = s.LoginSerializer(data=request.data, context={"request": request})
        if not ser.is_valid():
            audit.record("auth.login_failed", request=request, email=request.data.get("email", "")[:254])
            raise ServiceError("Email or password is incorrect.", code="invalid_credentials", status_code=401)
        user = ser.validated_data["user"]
        audit.record("auth.login", request=request, actor=user, target=user)
        return _session_response(user)


class RefreshView(APIView):
    """Rotates the refresh token. Reads it from the httpOnly cookie, or from
    the request body for non-browser API clients."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(request=RefreshRequestSerializer, responses=AccessSerializer)
    def post(self, request):
        from_body = bool(request.data.get("refresh"))
        raw = request.data.get("refresh") or request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if not raw:
            raise ServiceError("Not signed in.", code="not_authenticated", status_code=401)
        ser = TokenRefreshSerializer(data={"refresh": raw})
        try:
            ser.is_valid(raise_exception=True)
        except Exception:  # TokenError, blacklisted, inactive user
            response = Response(
                {"error": {"code": "token_not_valid", "message": "Session expired. Sign in again."}},
                status=status.HTTP_401_UNAUTHORIZED,
            )
            if not from_body:
                _clear_refresh_cookie(response)
            return response
        response = Response({"access": ser.validated_data["access"]})
        if "refresh" in ser.validated_data and not from_body:
            _set_refresh_cookie(response, ser.validated_data["refresh"])
        elif "refresh" in ser.validated_data:
            response.data["refresh"] = ser.validated_data["refresh"]
        return response


class LogoutView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(request=RefreshRequestSerializer, responses={204: None})
    def post(self, request):
        raw = request.data.get("refresh") or request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if raw:
            try:
                token = RefreshToken(raw)
                token.blacklist()
                user = User.objects.filter(pk=token.get("user_id")).first()
                audit.record("auth.logout", request=request, actor=user)
            except TokenError:
                pass
        response = Response(status=status.HTTP_204_NO_CONTENT)
        _clear_refresh_cookie(response)
        return response


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = s.UserSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch"]

    def get_object(self):
        return self.request.user


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(request=s.TokenSerializer, responses=DetailSerializer)
    def post(self, request):
        ser = s.TokenSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = services.verify_email(ser.validated_data["token"], request=request)
        return Response({"detail": "Email confirmed.", "email": user.email})


class ResendVerificationView(AuthThrottleMixin, APIView):
    throttle_scope = "auth_sensitive"
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=DetailSerializer)
    def post(self, request):
        if request.user.is_email_verified:
            return Response({"detail": "Your email is already confirmed."})
        services.send_verification_email(request.user)
        return Response({"detail": "We sent a new confirmation link."})


class ForgotPasswordView(AuthThrottleMixin, APIView):
    throttle_scope = "auth_sensitive"
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(request=s.EmailSerializer, responses=DetailSerializer)
    def post(self, request):
        ser = s.EmailSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.request_password_reset(ser.validated_data["email"], request=request)
        return Response({"detail": "If an account exists for this email, we sent a reset link."})


class ResetPasswordView(AuthThrottleMixin, APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(request=s.PasswordResetSerializer, responses=DetailSerializer)
    def post(self, request):
        ser = s.PasswordResetSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.reset_password(**ser.validated_data, request=request)
        return Response({"detail": "Password updated. You can sign in now."})


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=s.PasswordChangeSerializer, responses=SessionSerializer)
    def post(self, request):
        ser = s.PasswordChangeSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.save(update_fields=["password", "updated_at"])
        audit.record("auth.password_changed", request=request, target=request.user)
        return _session_response(request.user)


class OnboardingView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=s.OnboardingSerializer, responses=OnboardingResponseSerializer)
    def post(self, request):
        if request.user.is_onboarded:
            raise ServiceError("Onboarding is already complete.", code="already_onboarded")
        ser = s.OnboardingSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        org = services.complete_onboarding(request.user, **ser.validated_data, request=request)
        request.user.refresh_from_db()
        return Response(
            {
                "user": s.UserSerializer(request.user).data,
                "organization_id": str(org.id) if org else None,
            }
        )
