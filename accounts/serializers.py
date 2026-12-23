"""Serializers for registration, login and staff management."""

from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import Centre, Role, User


class CentreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Centre
        fields = ["id", "name", "slug", "phone", "address", "created_at"]
        read_only_fields = ["id", "slug", "created_at"]


class UserSerializer(serializers.ModelSerializer):
    centre_name = serializers.CharField(source="centre.name", read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "role",
            "centre",
            "centre_name",
            "is_active",
            "date_joined",
        ]
        read_only_fields = ["id", "role", "centre", "date_joined"]


class RegisterSerializer(serializers.Serializer):
    """Public sign-up: creates a centre and its first admin."""

    centre_name = serializers.CharField(max_length=120)
    centre_phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, validators=[validate_password])

    def validate_email(self, value: str) -> str:
        value = value.lower().strip()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def create(self, validated_data: dict) -> User:
        with transaction.atomic():
            centre = Centre.objects.create(
                name=validated_data["centre_name"],
                phone=validated_data.get("centre_phone", ""),
            )
            user = User.objects.create_user(
                email=validated_data["email"],
                password=validated_data["password"],
                full_name=validated_data["full_name"],
                role=Role.ADMIN,
                centre=centre,
            )
        return user


class LoginSerializer(TokenObtainPairSerializer):
    """Same contract as simplejwt's serializer, plus the user's profile."""

    username_field = "email"

    def validate(self, attrs):
        attrs["email"] = attrs.get("email", "").strip().lower()
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()

    def validate(self, attrs):
        try:
            self.token = RefreshToken(attrs["refresh"])
        except TokenError as exc:
            raise serializers.ValidationError(
                {"refresh": "This refresh token is invalid or has already been blacklisted."}
            ) from exc
        return attrs

    def save(self, **kwargs):
        self.token.blacklist()


class TeacherSerializer(serializers.ModelSerializer):
    """Admin-only creation and editing of centre staff."""

    password = serializers.CharField(
        write_only=True, required=False, validators=[validate_password]
    )
    centre_name = serializers.CharField(source="centre.name", read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "role",
            "centre",
            "centre_name",
            "is_active",
            "password",
        ]
        read_only_fields = ["id"]

    def validate_email(self, value: str) -> str:
        value = value.lower().strip()
        existing = User.objects.filter(email__iexact=value)
        if self.instance:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate(self, attrs):
        role = attrs.get("role", getattr(self.instance, "role", Role.TEACHER))
        centre = attrs.get("centre", getattr(self.instance, "centre", None))
        if role == Role.TEACHER and centre is None:
            request = self.context.get("request")
            centre = getattr(getattr(request, "user", None), "centre", None)
            if centre is None:
                raise serializers.ValidationError({"centre": "A teacher needs a centre."})
            attrs["centre"] = centre
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        if not password:
            raise serializers.ValidationError({"password": "This field is required."})
        return User.objects.create_user(password=password, **validated_data)

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance
