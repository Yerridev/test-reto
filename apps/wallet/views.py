from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.utils import timezone
import uuid

from .serializers import (
    WalletBalanceSerializer,
    DepositSerializer,
    WithdrawSerializer,
    LedgerEntrySerializer
)
from .services import WalletService


class WalletBalanceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        balance_data = WalletBalanceSerializer.get_balance(request.user)
        return Response(WalletBalanceSerializer(balance_data).data)


class DepositView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = DepositSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        from apps.users.services import KYCService
        can_deposit, reason = KYCService.check_deposit_limit(
            request.user,
            serializer.validated_data['amount']
        )

        if not can_deposit:
            return Response(
                {'error': f'Límite de depósito excedido: {reason}'},
                status=status.HTTP_400_BAD_REQUEST
            )

        result = WalletService.deposit(
            request.user,
            serializer.validated_data['amount'],
            uuid.uuid4(),
            f"Depósito vía {serializer.validated_data.get('payment_method', 'manual')}"
        )

        return Response({
            'success': True,
            'transaction_id': result['transaction_id'],
            'amount': result['amount'],
            'new_balance': result['new_balance']
        })


class WithdrawView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = WithdrawSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = WalletService.withdraw(
            request.user,
            serializer.validated_data['amount'],
            uuid.uuid4(),
            'Retiro solicitado'
        )

        return Response({
            'success': True,
            'transaction_id': result['transaction_id'],
            'amount': result['amount'],
            'new_balance': result['new_balance']
        })


class WalletStatementView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from_date = request.query_params.get('from_date')
        to_date = request.query_params.get('to_date')
        account = request.query_params.get('account')

        entries = WalletService.get_statement(
            request.user,
            from_date=from_date,
            to_date=to_date,
            account=account
        )

        serializer = LedgerEntrySerializer(entries, many=True)
        return Response(serializer.data)