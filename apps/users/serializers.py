from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import F
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from . import constants
from .models import MasterProfile, TraderProfile, ClientProfile
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from .broker_requirements import BROKER_FIELD_SCHEMAS
import re
from apps.users.constants import USERNAME_REGEX, RESERVED_USERNAMES

User = get_user_model()

class CustomUserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)
    password2 = serializers.CharField(write_only=True)

    class Meta:
         model = User
         fields = [
             "username",
             "email",
             "full_name",
             "password",
             "password2",
             "phone_number",
             "role"
            ]

    def validate_username(self, value):
        username = value.lower()
        print("VALIDATE USERNAME", value)

        if not re.match(USERNAME_REGEX, username):
            raise serializers.ValidationError(
                "Username must be 3–30 characters and contain only lowercase letters, numbers, dot or underscore."
            )

        if username in RESERVED_USERNAMES:
            raise serializers.ValidationError("This username is reserved.")

        if User.objects.filter(username=username).exists():
            raise serializers.ValidationError("Username already taken.")

        return username  # ensure lowercase storage

    def validate(self, validated_data):
       if validated_data['password'] != validated_data['password2']:
           print("VALIDATE", validated_data)
           raise serializers.ValidationError({
               "detail": "Passwords do not match"
           })
       return validated_data

    def create(self, validated_data):
        validated_data.pop("password2")
        print("CREATE VALIDATED DATA", validated_data)
        password = validated_data.pop("password")
        user = User.objects.create(**validated_data)
        user.set_password(password)
        user.save()
        return user


class MyTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)

        # Add custom claims
        token['username'] = user.username
        token['role'] = user.role
        # ...

        token['token_version'] = user.token_version


        return token

    def validate(self, attrs):
        data = super().validate(attrs)

        # Bump version so all previously issued access tokens become invalid immediately.
        User.objects.filter(pk=self.user.pk).update(token_version=F("token_version") + 1)
        self.user.refresh_from_db(fields=["token_version"])

        latest_refresh = self.get_token(self.user)
        data["refresh"] = str(latest_refresh)
        data["access"] = str(latest_refresh.access_token)

        # Keep only the most recent login active for this user by revoking older refresh tokens.
        current_refresh_token = RefreshToken(data["refresh"])
        current_jti = current_refresh_token["jti"]

        previous_tokens = OutstandingToken.objects.filter(user=self.user).exclude(jti=current_jti)
        for token in previous_tokens:
            BlacklistedToken.objects.get_or_create(token=token)

        return data

class CustomUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'full_name', 'role']
        read_only_fields = ['username', 'role']


# -----------------------------
# TRADER SERIALIZER
# -----------------------------

class TraderCreateSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(write_only=True)
    email = serializers.EmailField(write_only=True)
    password = serializers.CharField(write_only=True)
    password2 = serializers.CharField(write_only=True)  # Password confirmation
    master_id = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(role='MASTER'), write_only=True)

    class Meta:
        model = TraderProfile
        fields = ['full_name', 'email', 'password', 'password2', 'master_id']

    def validate(self, data):
        if data['password'] != data['password2']:
            raise serializers.ValidationError({
                "detail": "Passwords do not match"
            })

        full_name = data.get('full_name')
        master = data.get('master_id')

        expected_username = f"{full_name.lower().replace(' ', '.')}@{master.username}"

        if User.objects.filter(username=expected_username, role="TRADER").exists():
            raise serializers.ValidationError({
                "detail": "A trader with this name already exists under the same master."
            })

        return data

    def create(self, validated_data):
        validated_data.pop('password2')  # Remove before passing to create_user
        full_name = validated_data.pop('full_name')
        email = validated_data.pop('email')
        password = validated_data.pop('password')
        master = validated_data.pop('master_id')

        username = f"{full_name.lower().replace(' ', '.')}" + f"@{master.username}"

        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                email=email,
                full_name=full_name,
                password=password,
                role='TRADER'
            )

            trader = TraderProfile.objects.create(user=user, master=master)

        return trader

    def to_representation(self, instance):
        return {
            "id": instance.id,
            "username": instance.user.username,
            "full_name": instance.user.full_name,
            "email": instance.user.email,
            "master": instance.master.username
        }

class TraderUpdateSerializer(serializers.ModelSerializer):
    email = serializers.EmailField()

    class Meta:
        model = TraderProfile
        fields = ['email']

    def update(self, instance, validated_data):
        user = instance.user

        user.email = validated_data.get('email', user.email)

        user.save()

        return instance

# -----------------------------
# CLIENT SERIALIZER
# -----------------------------

class ClientCreateSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(write_only=True)
    email = serializers.EmailField(write_only=True)
    password = serializers.CharField(write_only=True)
    password2 = serializers.CharField(write_only=True)
    master_id = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(role='MASTER'), write_only=True)

    pan_number = serializers.CharField()
    dob = serializers.DateField()
    broker_name = serializers.CharField()
    broker_client_code = serializers.CharField()
    broker_details_extra_fields = serializers.JSONField()

    class Meta:
        model = ClientProfile
        fields = [
            'full_name', 'email', 'password', 'password2', 'master_id', 'pan_number', 'dob', 'broker_name',
            'broker_client_code', 'broker_details_extra_fields'
        ]

    def validate(self, data):
        if data['password'] != data['password2']:
            raise serializers.ValidationError({
                "detail": "Passwords do not match"
            })

        broker_client_code = data.get('broker_client_code')
        master = data.get('master_id')

        expected_username = f"{broker_client_code}@{master.username}"

        if User.objects.filter(username=expected_username, role="CLIENT").exists():
            raise serializers.ValidationError({
                "detail": "A client with this client code already exists under the same master."
            })

        broker_name = data["broker_name"]
        broker_details_extra_fields = data.get("broker_details_extra_fields", {})

        required_fields = [f["input_name"] for f in BROKER_FIELD_SCHEMAS.get(broker_name.upper(), [])]

        missing = [field for field in required_fields if field not in broker_details_extra_fields]

        if missing:
            raise serializers.ValidationError({
                "detail": f"Missing required fields for {broker_name}: {missing}"
            })

        if broker_name.upper() == "ANGELONE":
            data["broker_details_extra_fields"]["access_token"] = ""

        elif broker_name.upper() == "SYMPHONY":
            data["broker_details_extra_fields"]["access_token"] = ""

        elif broker_name.upper() == "ZERODHA":
            data["broker_details_extra_fields"]["access_token"] = ""

        return data

    def create(self, validated_data):
        validated_data.pop('password2')
        full_name = validated_data.pop('full_name')
        email = validated_data.pop('email')
        password = validated_data.pop('password')
        master = validated_data.pop('master_id')
        broker_client_code = validated_data['broker_client_code']

        username = f"{broker_client_code}@{master.username}"

        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                email=email,
                full_name=full_name,
                password=password,
                role=constants.ROLE_CLIENT
            )
            client = ClientProfile.objects.create(user=user, master=master, **validated_data)
        return client

    def to_representation(self, instance):
        return {
            "id": instance.id,
            "username": instance.user.username,
            "full_name": instance.user.full_name,
            "email": instance.user.email,
            "master": instance.master.username,
            "broker_name": instance.broker_name,
            "broker_client_code": instance.broker_client_code,
            "is_active": instance.is_active,
            "pan_number": instance.pan_number,
            "dob": instance.dob.isoformat(),
            "broker_details_extra_fields": instance.broker_details_extra_fields,
            "last_endpoint_status": instance.last_endpoint_status,
        }

class ClientUpdateSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(required=False)
    email = serializers.EmailField(required=False)

    pan_number = serializers.CharField(required=False)
    dob = serializers.DateField(required=False)
    broker_name = serializers.CharField(required=False)
    broker_details_extra_fields = serializers.JSONField(required=False)
    is_active = serializers.BooleanField(required=False)

    class Meta:
        model = ClientProfile
        fields = [
            'full_name', 'email', 'pan_number', 'dob', 'broker_name', 'broker_details_extra_fields', 'is_active'
        ]

    def validate(self, data):

        if "broker_details_extra_fields" not in data:
            return data

        broker_name = self.instance.broker_name.upper()
        broker_details_extra_fields = data.get("broker_details_extra_fields", {})

        required_fields = [f["input_name"] for f in BROKER_FIELD_SCHEMAS.get(broker_name, [])]

        missing = [field for field in required_fields if field not in broker_details_extra_fields]

        if missing:
            raise serializers.ValidationError({
                "detail": f"Missing required fields for {broker_name}: {missing}"
            })

        return data

    def update(self, instance, validated_data):

        print(validated_data)

        user = instance.user

        user.full_name = validated_data.get('full_name', user.full_name)
        user.email = validated_data.get('email', user.email)
        user.save()

        # Merge broker_details_extra_fields instead of replacing
        if 'broker_details_extra_fields' in validated_data:
            old_data = instance.broker_details_extra_fields or {}
            new_data = validated_data['broker_details_extra_fields'] or {}
            # Avoid overwriting existing access_token unless explicitly included
            merged = {**old_data, **new_data}
            instance.broker_details_extra_fields = merged

        for field in [
            'pan_number', 'dob', 'is_active'
        ]:
            if field in validated_data:

                # if field == 'broker_name' and validated_data['broker_name'] != instance.broker_name and 'broker_details_extra_fields' in validated_data:

                #     if validated_data['broker_name'].upper() == 'ANGELONE':
                #         validated_data['broker_details_extra_fields']['access_token'] = ""

                #     elif validated_data['broker_name'].upper() == 'ZERODHA':
                #         validated_data['broker_details_extra_fields']['access_token'] = ""

                #     instance.broker_details_extra_fields = validated_data['broker_details_extra_fields']
                #     instance.last_endpoint_status = {}

                setattr(instance, field, validated_data[field])

        instance.save()

        return instance

# -----------------------------
# PASSWORD SERIALIZER
# -----------------------------

class PasswordChangeSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True)
    password2 = serializers.CharField(write_only=True)

    def validate(self, data):
        if data["password"] != data["password2"]:
            raise serializers.ValidationError({
                "detail" : "Passwords do not match"
            })
        return data

    def update(self, instance, validated_data):
        instance.set_password(validated_data["password"])
        instance.save()

        return instance

class ClientHealthSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username")
    master_username = serializers.CharField(source="master.username")
    full_name = serializers.CharField(source="user.full_name")
    class Meta:
        model = ClientProfile
        fields = ['username', 'master_username',"full_name", 'broker_name', 'broker_client_code', 'last_endpoint_status']
        read_only_fields = ['username', 'master_username',"full_name", 'broker_name', 'broker_client_code', 'last_endpoint_status']
