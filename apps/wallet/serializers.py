from rest_framework import serializers
from .services import WalletService
from decimal import Decimal


class WalletBalanceSerializer(serializers.Serializer):
    balance = serializers.DecimalField(max_digits=18, decimal_places=4)
    available = serializers.DecimalField(max_digits=18, decimal_places=4)
    pending = serializers.DecimalField(max_digits=18, decimal_places=4)

    @staticmethod
    def get_balance(user):
        balance = WalletService.calculate_balance(user)
        pending = WalletService.get_account_balance(user, 'apuestas_pendientes')
        available = balance - pending
        return {
            'balance': balance,
            'available': available,
            'pending': pending
        }


class DepositSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=18, decimal_places=4, min_value=Decimal('1.00'))
    payment_method = serializers.CharField(max_length=50, required=False)


class WithdrawSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=18, decimal_places=4, min_value=Decimal('1.00'))


class LedgerEntrySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    account = serializers.CharField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=4)
    direction = serializers.CharField()
    description = serializers.CharField()
    created_at = serializers.DateTimeField()


class WalletStatementSerializer(serializers.Serializer):
    from_date = serializers.DateTimeField(required=False)
    to_date = serializers.DateTimeField(required=False)
    account = serializers.CharField(required=False)