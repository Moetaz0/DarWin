import math
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives
from django.core.validators import validate_email
from django.db.models import Q
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import generics, permissions, serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from config.media import stored_media_url
from .models import User


class StoredImageField(serializers.ImageField):
    def to_representation(self, value):
        if not value:
            return None
        return stored_media_url(value.name, self.context.get("request"))


class UserSerializer(serializers.ModelSerializer):
    avatar = StoredImageField(read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "phone",
            "role",
            "newsletter",
            "language",
            "theme",
            "latitude",
            "longitude",
            "avatar",
        )


class UserSettingsSerializer(serializers.ModelSerializer):
    latitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=-90,
        max_value=90,
        required=False,
        allow_null=True,
    )
    longitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=-180,
        max_value=180,
        required=False,
        allow_null=True,
    )
    avatar = StoredImageField(required=False, allow_null=True)

    class Meta:
        model = User
        fields = (
            "newsletter",
            "language",
            "theme",
            "latitude",
            "longitude",
            "avatar",
        )

    def validate_avatar(self, image):
        if image and image.size > 5 * 1024 * 1024:
            raise serializers.ValidationError("Avatar image must be 5 MB or smaller.")
        return image

    def update(self, instance, validated_data):
        old_avatar_name = instance.avatar.name if instance.avatar else None
        updated_instance = super().update(instance, validated_data)
        if (
            old_avatar_name
            and "avatar" in validated_data
            and old_avatar_name != updated_instance.avatar.name
        ):
            instance.avatar.storage.delete(old_avatar_name)
        return updated_instance


class UserLocationSerializer(serializers.ModelSerializer):
    latitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=-90,
        max_value=90,
        allow_null=True,
    )
    longitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=-180,
        max_value=180,
        allow_null=True,
    )

    class Meta:
        model = User
        fields = ("latitude", "longitude")

    def validate(self, attrs):
        if ("latitude" in attrs) != ("longitude" in attrs):
            raise serializers.ValidationError(
                "Provide both latitude and longitude together."
            )
        if attrs.get("latitude") is None and attrs.get("longitude") is not None:
            raise serializers.ValidationError(
                "Latitude and longitude must both be null or both have values."
            )
        if attrs.get("longitude") is None and attrs.get("latitude") is not None:
            raise serializers.ValidationError(
                "Latitude and longitude must both be null or both have values."
            )
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError(
                {"current_password": ["Current password is incorrect."]}
            )
        if user.check_password(attrs["new_password"]):
            raise serializers.ValidationError(
                {"new_password": ["Choose a password different from your current one."]}
            )
        try:
            password_validation.validate_password(attrs["new_password"], user)
        except ValidationError as error:
            raise serializers.ValidationError(
                {"new_password": error.messages}
            ) from error
        return attrs

    def update(self, user, validated_data):
        user.set_password(validated_data["new_password"])
        user.save(update_fields=("password",))
        return user


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    latitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=-90,
        max_value=90,
        required=False,
        allow_null=True,
    )
    longitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=-180,
        max_value=180,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = User
        fields = (
            "username",
            "email",
            "phone",
            "password",
            "role",
            "newsletter",
            "language",
            "theme",
            "latitude",
            "longitude",
        )

    def create(self, validated_data):
        user = User.objects.create_user(**validated_data)
        send_auth_email(user, "verify")
        return user


class EmailTokenObtainPairSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        user = User.objects.filter(email__iexact=attrs["email"]).first()
        if user:
            user = authenticate(
                request=self.context.get("request"),
                username=user.get_username(),
                password=attrs["password"],
            )

        if user is None:
            raise AuthenticationFailed(
                "No active account found with the given credentials.",
                code="no_active_account",
            )

        refresh = self.get_token(user)
        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
        }

    @staticmethod
    def get_token(user):
        return RefreshToken.for_user(user)


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = (permissions.AllowAny,)


class MeView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        return Response(
            UserSerializer(request.user, context={"request": request}).data
        )

    def patch(self, request):
        serializer = UserSettingsSerializer(
            request.user, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            UserSerializer(request.user, context={"request": request}).data
        )


class UserSettingsView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        return Response(UserSettingsSerializer(request.user, context={"request": request}).data)

    def patch(self, request):
        serializer = UserSettingsSerializer(
            request.user, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            UserSettingsSerializer(
                request.user, context={"request": request}
            ).data
        )


class UserLocationView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def patch(self, request):
        serializer = UserLocationSerializer(
            request.user,
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class NearbyUsersView(APIView):
    authentication_classes = (JWTAuthentication,)
    permission_classes = (permissions.IsAuthenticated,)

    radius_km = 10
    earth_radius_km = 6371

    def get(self, request):
        origin = request.user
        latitude_value = request.query_params.get("latitude", origin.latitude)
        longitude_value = request.query_params.get("longitude", origin.longitude)
        if latitude_value is None or longitude_value is None:
            return Response({"radius_km": self.radius_km, "users": []})
        try:
            latitude = float(latitude_value)
            longitude = float(longitude_value)
        except (TypeError, ValueError):
            return Response(
                {"detail": "Latitude and longitude must be valid coordinates."},
                status=400,
            )
        if (
            not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            return Response(
                {"detail": "Latitude and longitude are outside valid ranges."},
                status=400,
            )
        latitude_delta = math.degrees(self.radius_km / self.earth_radius_km)
        longitude_delta = min(
            180,
            math.degrees(
                self.radius_km
                / (
                    self.earth_radius_km
                    * max(abs(math.cos(math.radians(latitude))), 0.000001)
                )
            ),
        )
        candidates = User.objects.filter(
            is_active=True,
            latitude__gte=max(-90, latitude - latitude_delta),
            latitude__lte=min(90, latitude + latitude_delta),
            longitude__isnull=False,
        ).exclude(pk=origin.pk)

        if longitude_delta < 180:
            lower_longitude = longitude - longitude_delta
            upper_longitude = longitude + longitude_delta
            if lower_longitude < -180:
                candidates = candidates.filter(
                    Q(longitude__gte=lower_longitude + 360)
                    | Q(longitude__lte=upper_longitude)
                )
            elif upper_longitude > 180:
                candidates = candidates.filter(
                    Q(longitude__gte=lower_longitude)
                    | Q(longitude__lte=upper_longitude - 360)
                )
            else:
                candidates = candidates.filter(
                    longitude__gte=lower_longitude,
                    longitude__lte=upper_longitude,
                )

        users = []
        for user in candidates.only(
            "id", "username", "role", "latitude", "longitude", "avatar"
        ):
            user_latitude = float(user.latitude)
            user_longitude = float(user.longitude)
            lat_delta = math.radians(user_latitude - latitude)
            lon_delta = math.radians(user_longitude - longitude)
            haversine = (
                math.sin(lat_delta / 2) ** 2
                + math.cos(math.radians(latitude))
                * math.cos(math.radians(user_latitude))
                * math.sin(lon_delta / 2) ** 2
            )
            distance = 2 * self.earth_radius_km * math.asin(
                min(1, math.sqrt(haversine))
            )
            if distance > self.radius_km:
                continue
            users.append(
                {
                    "id": user.pk,
                    "username": user.get_username(),
                    "role": user.role,
                    "latitude": user_latitude,
                    "longitude": user_longitude,
                    "avatar": (
                        stored_media_url(user.avatar.name, request)
                        if user.avatar
                        else None
                    ),
                    "distance_km": round(distance, 1),
                }
            )

        users.sort(key=lambda user: user["distance_km"])
        return Response({"radius_km": self.radius_km, "users": users})


class ChangePasswordView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request):
        serializer = ChangePasswordSerializer(
            request.user, data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"detail": "Password changed successfully."})


class LoginView(TokenObtainPairView):
    serializer_class = EmailTokenObtainPairSerializer
    permission_classes = (permissions.AllowAny,)


def make_auth_link(user, action):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    query = urlencode({"uid": uid, "token": token})
    return f"{settings.FRONTEND_URL}/auth/{action}?{query}"


def send_auth_email(user, action):
    if action == "verify":
        subject = "Verify your DarWin email address"
        message = (
            "Welcome to DarWin. Verify your email address by opening this link:\n\n"
            f"{make_auth_link(user, action)}\n\n"
            "This link can only be used once."
        )
    else:
        subject = "Reset your DarWin password"
        message = (
            "We received a request to reset your DarWin password. Open this link "
            "to choose a new password:\n\n"
            f"{make_auth_link(user, action)}\n\n"
            "If you did not request this, you can ignore this email."
        )

    html_message = render_to_string(
        "users/emails/auth_email.html",
        {
            "username": user.get_username(),
            "action": action,
            "url": make_auth_link(user, action),
        },
    )

    email = EmailMultiAlternatives(
        subject=subject,
        body=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
    )
    email.attach_alternative(html_message, "text/html")
    email.send(fail_silently=False)


class VerifyEmailView(APIView):
    permission_classes = (permissions.AllowAny,)

    def get(self, request):
        user = get_user_from_token(request.query_params)
        if not user or user.is_email_verified:
            return Response(
                {"detail": "This verification link is invalid or has already been used."},
                status=400,
            )
        if not default_token_generator.check_token(
            user, request.query_params.get("token", "")
        ):
            return Response(
                {"detail": "This verification link is invalid or expired."},
                status=400,
            )

        user.is_email_verified = True
        user.save(update_fields=("is_email_verified",))
        return Response({"detail": "Email address verified successfully."})


class PasswordResetRequestView(APIView):
    permission_classes = (permissions.AllowAny,)

    def post(self, request):
        email = request.data.get("email", "")
        try:
            validate_email(email)
        except ValidationError:
            return Response({"detail": "Enter a valid email address."}, status=400)

        user = User.objects.filter(email__iexact=email).first()
        if user:
            send_auth_email(user, "reset-password")

        return Response(
            {"detail": "If an account exists for this email, a reset link has been sent."}
        )


class PasswordResetConfirmView(APIView):
    permission_classes = (permissions.AllowAny,)

    def post(self, request):
        user = get_user_from_token(request.data)
        token = request.data.get("token", "")
        password = request.data.get("password", "")
        if not user or not default_token_generator.check_token(user, token):
            return Response({"detail": "This reset link is invalid or expired."}, status=400)
        if not password:
            return Response({"detail": "A new password is required."}, status=400)

        try:
            password_validation.validate_password(password, user)
        except ValidationError as error:
            return Response({"detail": error.messages}, status=400)

        user.set_password(password)
        user.save(update_fields=("password",))
        return Response({"detail": "Password reset successfully."})


def get_user_from_token(data):
    try:
        uid = force_str(urlsafe_base64_decode(data.get("uid", "")))
        return User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return None
