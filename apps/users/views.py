from rest_framework import status, generics
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.authtoken.models import Token
from django.contrib.auth import authenticate

from .serializers import (
    UserRegistrationSerializer,
    UserSerializer,
    KYCVerificationSerializer,
    SelfExclusionSerializer,
    DepositLimitSerializer,
    DepositLimitUpdateSerializer
)
from .services import KYCService
from apps.core.exceptions import FairBetException


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get('email')
        password = request.data.get('password')

        if not email or not password:
            return Response(
                {'error': 'Email y contraseña son requeridos'},
                status=status.HTTP_400_BAD_REQUEST
            )

        user = authenticate(username=email, password=password)

        if not user:
            return Response(
                {'error': 'Credenciales inválidas'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        token, created = Token.objects.get_or_create(user=user)
        return Response({
            'token': token.key,
            'user': UserSerializer(user).data
        })


class RegisterView(generics.CreateAPIView):
    serializer_class = UserRegistrationSerializer
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            UserSerializer(user).data,
            status=status.HTTP_201_CREATED
        )


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class KYCVerifyView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = KYCVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = KYCService.verify_user(
            request.user,
            dni=serializer.validated_data['dni'],
            birth_date=serializer.validated_data['birth_date']
        )

        return Response(UserSerializer(user).data)


class SelfExclusionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        days = request.data.get('days')
        reason = request.data.get('reason', 'Usuario')

        if not days:
            return Response({'days': 'Este campo es requerido'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            KYCService.request_self_exclusion(request.user, days=int(days), reason=reason)
        except FairBetException as e:
            return Response({'detail': str(e.detail)}, status=status.HTTP_400_BAD_REQUEST)

        return Response({'detail': 'Autoexclusión solicitada correctamente'}, status=status.HTTP_200_OK)

    def get(self, request):
        exclusions = request.user.self_exclusions.filter(revoked_at__isnull=True)
        serializer = SelfExclusionSerializer(exclusions, many=True)
        return Response(serializer.data)


class DepositLimitView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        limits = KYCService.get_deposit_limits(request.user)
        return Response(DepositLimitSerializer(limits).data)

    def put(self, request):
        serializer = DepositLimitUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            limits = KYCService.update_deposit_limits(
                request.user,
                daily=serializer.validated_data.get('daily_limit'),
                weekly=serializer.validated_data.get('weekly_limit'),
                monthly=serializer.validated_data.get('monthly_limit')
            )
        except FairBetException as e:
            return Response({'detail': str(e.detail)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(DepositLimitSerializer(limits).data)