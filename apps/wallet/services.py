import uuid
import hashlib
import json
from decimal import Decimal
from django.db import transaction, IntegrityError
from django.db.models import Sum
from django.utils import timezone
from typing import Optional, Dict, Any

from .models import LedgerEntry, Account, IdempotencyKey
from apps.core.exceptions import (
    InsufficientFundsError,
    DuplicateBetError,
    FairBetException
)


class WalletService:
    @staticmethod
    def calculate_balance(user) -> Decimal:
        credits = LedgerEntry.objects.filter(
            user=user,
            direction=LedgerEntry.DIRECTION_CREDIT
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0')

        debits = LedgerEntry.objects.filter(
            user=user,
            direction=LedgerEntry.DIRECTION_DEBIT
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0')

        return credits - debits

    @staticmethod
    @transaction.atomic
    def _create_ledger_entry(
        user,
        account: str,
        amount: Decimal,
        direction: str,
        transaction_id: uuid,
        bet=None,
        description: str = ''
    ):
        return LedgerEntry.objects.create(
            user=user,
            account=account,
            amount=amount,
            direction=direction,
            transaction_id=transaction_id,
            bet=bet,
            description=description
        )

    @staticmethod
    @transaction.atomic
    def deposit(user, amount: Decimal, transaction_id: uuid = None, description: str = 'Depósito') -> Dict[str, Any]:
        if amount <= 0:
            raise FairBetException('El monto debe ser mayor a 0')

        if not transaction_id:
            transaction_id = uuid.uuid4()

        WalletService._create_ledger_entry(
            user=user,
            account=Account.DEPOSITS,
            amount=amount,
            direction=LedgerEntry.DIRECTION_CREDIT,
            transaction_id=transaction_id,
            description=description
        )

        WalletService._create_ledger_entry(
            user=user,
            account=Account.WALLET_USER,
            amount=amount,
            direction=LedgerEntry.DIRECTION_CREDIT,
            transaction_id=transaction_id,
            description=description
        )

        return {
            'transaction_id': str(transaction_id),
            'amount': float(amount),
            'new_balance': float(WalletService.calculate_balance(user))
        }

    @staticmethod
    @transaction.atomic
    def withdraw(user, amount: Decimal, transaction_id: uuid = None, description: str = 'Retiro') -> Dict[str, Any]:
        if amount <= 0:
            raise FairBetException('El monto debe ser mayor a 0')

        if not transaction_id:
            transaction_id = uuid.uuid4()

        user_lock = type(user).objects.select_for_update().get(pk=user.pk)

        balance = WalletService.calculate_balance(user_lock)
        if balance < amount:
            raise InsufficientFundsError()

        WalletService._create_ledger_entry(
            user=user,
            account=Account.WALLET_USER,
            amount=amount,
            direction=LedgerEntry.DIRECTION_DEBIT,
            transaction_id=transaction_id,
            description=description
        )

        WalletService._create_ledger_entry(
            user=user,
            account=Account.WITHDRAWALS,
            amount=amount,
            direction=LedgerEntry.DIRECTION_DEBIT,
            transaction_id=transaction_id,
            description=description
        )

        return {
            'transaction_id': str(transaction_id),
            'amount': float(amount),
            'new_balance': float(WalletService.calculate_balance(user))
        }

    @staticmethod
    @transaction.atomic
    def place_bet(user, amount: Decimal, bet, idempotency_key: str = None) -> Dict[str, Any]:
        if amount <= 0:
            raise FairBetException('El monto de la apuesta debe ser mayor a 0')

        transaction_id = uuid.uuid4()

        if idempotency_key:
            existing = IdempotencyKey.objects.filter(
                key=idempotency_key,
                user=user,
                endpoint='place_bet'
            ).first()
            if existing and existing.used_at:
                raise DuplicateBetError()
            if existing:
                existing.delete()

        user_lock = type(user).objects.select_for_update().get(pk=user.pk)

        balance = WalletService.calculate_balance(user_lock)
        if balance < amount:
            raise InsufficientFundsError()

        WalletService._create_ledger_entry(
            user=user,
            account=Account.WALLET_USER,
            amount=amount,
            direction=LedgerEntry.DIRECTION_DEBIT,
            transaction_id=transaction_id,
            bet=bet,
            description=f'Apuesta #{bet.id}'
        )

        WalletService._create_ledger_entry(
            user=user,
            account=Account.PENDING_BETS,
            amount=amount,
            direction=LedgerEntry.DIRECTION_CREDIT,
            transaction_id=transaction_id,
            bet=bet,
            description=f'Apuesta #{bet.id}'
        )

        if idempotency_key:
            IdempotencyKey.objects.create(
                key=idempotency_key,
                user=user,
                endpoint='place_bet',
                used_at=timezone.now()
            )

        return {
            'transaction_id': str(transaction_id),
            'amount': float(amount),
            'remaining_balance': float(balance - amount)
        }

    @staticmethod
    @transaction.atomic
    def settle_bet(bet, won: bool, payout: Decimal = None) -> Dict[str, Any]:
        transaction_id = uuid.uuid4()
        user = bet.user
        stake = bet.stake

        user_lock = type(user).objects.select_for_update().get(pk=user.pk)

        WalletService._create_ledger_entry(
            user=user,
            account=Account.PENDING_BETS,
            amount=stake,
            direction=LedgerEntry.DIRECTION_DEBIT,
            transaction_id=transaction_id,
            bet=bet,
            description=f'Settle apuesta #{bet.id}'
        )

        if won and payout:
            WalletService._create_ledger_entry(
                user=user,
                account=Account.WALLET_USER,
                amount=payout,
                direction=LedgerEntry.DIRECTION_CREDIT,
                transaction_id=transaction_id,
                bet=bet,
                description=f'Ganancia apuesta #{bet.id}'
            )

            WalletService._create_ledger_entry(
                user=user,
                account=Account.WON_BETS,
                amount=payout,
                direction=LedgerEntry.DIRECTION_CREDIT,
                transaction_id=transaction_id,
                bet=bet,
                description=f'Ganancia apuesta #{bet.id}'
            )

            profit = payout - stake
            WalletService._create_ledger_entry(
                user=user,
                account=Account.HOUSE,
                amount=profit,
                direction=LedgerEntry.DIRECTION_DEBIT,
                transaction_id=transaction_id,
                bet=bet,
                description=f'Ganancia casa #{bet.id}'
            )
        else:
            WalletService._create_ledger_entry(
                user=user,
                account=Account.HOUSE,
                amount=stake,
                direction=LedgerEntry.DIRECTION_DEBIT,
                transaction_id=transaction_id,
                bet=bet,
                description=f'Pérdida apuesta #{bet.id}'
            )

            WalletService._create_ledger_entry(
                user=user,
                account=Account.LOST_BETS,
                amount=stake,
                direction=LedgerEntry.DIRECTION_DEBIT,
                transaction_id=transaction_id,
                bet=bet,
                description=f'Pérdida apuesta #{bet.id}'
            )

        return {
            'transaction_id': str(transaction_id),
            'won': won,
            'payout': float(payout) if payout else 0,
            'new_balance': float(WalletService.calculate_balance(user))
        }

    @staticmethod
    @transaction.atomic
    def process_cashout(bet, cashout_amount: Decimal) -> Dict[str, Any]:
        transaction_id = uuid.uuid4()
        user = bet.user
        stake = bet.stake

        user_lock = type(user).objects.select_for_update().get(pk=user.pk)

        WalletService._create_ledger_entry(
            user=user,
            account=Account.PENDING_BETS,
            amount=stake,
            direction=LedgerEntry.DIRECTION_DEBIT,
            transaction_id=transaction_id,
            bet=bet,
            description=f'Cashout apuesta #{bet.id}'
        )

        WalletService._create_ledger_entry(
            user=user,
            account=Account.WALLET_USER,
            amount=cashout_amount,
            direction=LedgerEntry.DIRECTION_CREDIT,
            transaction_id=transaction_id,
            bet=bet,
            description=f'Cashout #{bet.id}'
        )

        return {
            'transaction_id': str(transaction_id),
            'cashout_amount': float(cashout_amount),
            'new_balance': float(WalletService.calculate_balance(user))
        }

    @staticmethod
    def get_statement(user, from_date=None, to_date=None, account=None):
        queryset = LedgerEntry.objects.filter(user=user)

        if from_date:
            queryset = queryset.filter(created_at__gte=from_date)
        if to_date:
            queryset = queryset.filter(created_at__lte=to_date)
        if account:
            queryset = queryset.filter(account=account)

        return queryset.order_by('-created_at')

    @staticmethod
    def get_account_balance(user, account: str) -> Decimal:
        credits = LedgerEntry.objects.filter(
            user=user,
            account=account,
            direction=LedgerEntry.DIRECTION_CREDIT
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0')

        debits = LedgerEntry.objects.filter(
            user=user,
            account=account,
            direction=LedgerEntry.DIRECTION_DEBIT
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0')

        return credits - debits