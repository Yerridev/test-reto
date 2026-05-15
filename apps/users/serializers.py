from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from datetime import date

from apps.core.validators import validate_birth_date, validate_peruvian_dni
from .models import SelfExclusion, DepositLimit

User = get_user_model()


class UserRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password_confirm = serializers.CharField(write_only=True)
    birth_date = serializers.DateField()

    class Meta:
        model = User
        fields = ['email', 'username', 'password', 'password_confirm', 'birth_date', 'dni', 'phone']

    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({'password_confirm': 'Las contraseñas no coinciden'})

        validate_birth_date(attrs['birth_date'])

        if attrs.get('dni'):
            if not validate_peruvian_dni(attrs['dni']):
                raise serializers.ValidationError({'dni': 'DNI inválido'})

        return attrs

    def create(self, validated_data):
        validated_data.pop('password_confirm')
        user = User.objects.create_user(**validated_data)
        return user


class UserSerializer(serializers.ModelSerializer):
    is_verified = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'email', 'username', 'dni', 'birth_date', 'phone',
            'account_status', 'kyc_verified_at', 'is_verified',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'account_status', 'kyc_verified_at', 'created_at', 'updated_at']


class KYCVerificationSerializer(serializers.Serializer):
    dni = serializers.CharField(max_length=8, min_length=8)
    birth_date = serializers.DateField()

    def validate_dni(self, value):
        if not value.isdigit():
            raise serializers.ValidationError('El DNI debe contener solo números')
        return value

    def validate_birth_date(self, value):
        validate_birth_date(value)
        return value


class SelfExclusionSerializer(serializers.ModelSerializer):
    class Meta:
        model = SelfExclusion
        fields = ['id', 'start_date', 'end_date', 'reason', 'is_indefinite', 'created_at']
        read_only_fields = ['id', 'start_date', 'created_at']


class DepositLimitSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepositLimit
        fields = ['daily_limit', 'weekly_limit', 'monthly_limit', 'last_increase_at']
        read_only_fields = ['last_increase_at']

    def validate(self, attrs):
        for field in ['daily_limit', 'weekly_limit', 'monthly_limit']:
            if field in attrs and attrs[field] <= 0:
                raise serializers.ValidationError({field: 'El límite debe ser mayor a 0'})
        return attrs


class DepositLimitUpdateSerializer(serializers.Serializer):
    daily_limit = serializers.DecimalField(max_digits=18, decimal_places=4, required=False, min_value=0)
    weekly_limit = serializers.DecimalField(max_digits=18, decimal_places=4, required=False, min_value=0)
    monthly_limit = serializers.DecimalField(max_digits=18, decimal_places=4, required=False, min_value=0)