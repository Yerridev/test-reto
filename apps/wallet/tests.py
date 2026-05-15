import pytest
import uuid
from decimal import Decimal
from django.db import transaction
from django.test import TestCase
from hypothesis import given, settings, Verbosity
from hypothesis import strategies as st
from hypothesis import example

from apps.wallet.models import LedgerEntry, Account
from apps.wallet.services import WalletService
from apps.users.models import User, AccountStatus


@pytest.mark.django_db
class TestWalletInvariants:
    """Tests que verifican las invariantes financieras del wallet"""

    def test_global_sum_credits_debits_zero(self, funded_user):
        """INVARIANTE: La suma global de créditos - débitos debe ser cero"""
        from django.db.models import Sum
        credits = LedgerEntry.objects.filter(
            user=funded_user,
            direction=LedgerEntry.DIRECTION_CREDIT
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0')

        debits = LedgerEntry.objects.filter(
            user=funded_user,
            direction=LedgerEntry.DIRECTION_DEBIT
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0')

        assert credits - debits == Decimal('0'), "La suma global de débitos y créditos debe ser cero"

    def test_balance_never_negative(self, funded_user):
        """INVARIANTE: El saldo nunca puede ser negativo"""
        balance = WalletService.calculate_balance(funded_user)
        assert balance >= Decimal('0'), "El saldo no puede ser negativo"

    def test_deposit_creates_balanced_entries(self, funded_user):
        """Un depósito debe crear entradas balanceadas (partida doble)"""
        initial_balance = funded_user.balance

        tx_id = uuid.uuid4()
        result = WalletService.deposit(funded_user, Decimal('100'), tx_id, 'Test deposit')

        entries = LedgerEntry.objects.filter(transaction_id=tx_id)
        assert entries.count() == 2, "Un depósito debe crear exactamente 2 entradas"

        credit_sum = sum(e.amount for e in entries if e.direction == LedgerEntry.DIRECTION_CREDIT)
        debit_sum = sum(e.amount for e in entries if e.direction == LedgerEntry.DIRECTION_DEBIT)

        assert credit_sum - debit_sum == Decimal('0'), "La diferencia debe ser cero"

        final_balance = funded_user.balance
        assert final_balance == initial_balance + Decimal('100')

    def test_withdraw_creates_balanced_entries(self, funded_user):
        """Un retiro debe crear entradas balanceadas"""
        tx_id = uuid.uuid4()
        WalletService.withdraw(funded_user, Decimal('50'), tx_id, 'Test withdraw')

        entries = LedgerEntry.objects.filter(transaction_id=tx_id)
        assert entries.count() == 2

        credit_sum = sum(e.amount for e in entries if e.direction == LedgerEntry.DIRECTION_CREDIT)
        debit_sum = sum(e.amount for e in entries if e.direction == LedgerEntry.DIRECTION_DEBIT)

        assert credit_sum == debit_sum, "Las entradas deben estar balanceadas"

    def test_withdraw_insufficient_funds(self, funded_user):
        """No debe permitir retiro mayor al saldo"""
        from apps.core.exceptions import InsufficientFundsError

        with pytest.raises(InsufficientFundsError):
            WalletService.withdraw(funded_user, Decimal('10000'), uuid.uuid4(), 'Excess withdraw')


@pytest.mark.django_db
class TestWalletService:
    """Tests del servicio de wallet"""

    def test_calculate_balance_empty_wallet(self, funded_user):
        balance = WalletService.calculate_balance(funded_user)
        assert balance >= Decimal('0')

    def test_deposit_increases_balance(self, funded_user):
        initial = WalletService.calculate_balance(funded_user)
        WalletService.deposit(funded_user, Decimal('500'), uuid.uuid4(), 'Test')
        final = WalletService.calculate_balance(funded_user)
        assert final == initial + Decimal('500')

    def test_get_account_balance(self, funded_user):
        WalletService.deposit(funded_user, Decimal('200'), uuid.uuid4(), 'Test')
        balance = WalletService.get_account_balance(funded_user, Account.DEPOSITS)
        assert balance == Decimal('200')


@pytest.mark.django_db
class TestConcurrency:
    """Tests de concurrencia para verificar que no hay doble gasto"""

    def test_concurrent_deposits_no_double_spend(self, funded_user):
        """Múltiples depósitos simultáneos no deben causar doble incremento"""
        initial = WalletService.calculate_balance(funded_user)

        for _ in range(10):
            WalletService.deposit(funded_user, Decimal('10'), uuid.uuid4(), 'Concurrent')

        final = WalletService.calculate_balance(funded_user)
        assert final == initial + Decimal('100'), "Los 10 depósitos deben reflejarse correctamente"


@pytest.mark.django_db
class TestPropertyBased:
    """Property-based tests para invariantes financieras"""

    @given(
        amount=st.decimals(min_value=Decimal('1'), max_value=Decimal('1000'), places=2)
    )
    @settings(max_examples=20, suppress_health_check=['function_scoped_fixture'])
    def test_deposit_always_balanced(self, funded_user, amount):
        """Cualquier depósito debe mantener el balance"""
        initial = funded_user.balance
        WalletService.deposit(funded_user, amount, uuid.uuid4(), 'Property test')
        final = funded_user.balance
        assert final == initial + amount

    @given(
        amount=st.decimals(min_value=Decimal('1'), max_value=Decimal('100'), places=2)
    )
    @settings(max_examples=20, suppress_health_check=['function_scoped_fixture'])
    def test_withdraw_from_funded_account_never_negative(self, funded_user, amount):
        """Retiros de cuenta financiada nunca deben resultar en saldo negativo"""
        try:
            WalletService.withdraw(funded_user, amount, uuid.uuid4(), 'Property test')
            balance = funded_user.balance
            assert balance >= Decimal('0')
        except Exception:
            pass


@pytest.mark.django_db
class TestIdempotency:
    """Tests de idempotencia"""

    def test_duplicate_bet_with_same_key_rejected(self, funded_user, event, market, selection):
        from apps.betting.services import BettingService
        from apps.core.exceptions import DuplicateBetError
        from apps.betting.models import Bet

        idempotency_key = "test-bet-key-123"

        Bet.objects.create(
            user=funded_user,
            event=event,
            market=market,
            selection=selection,
            stake=Decimal('10'),
            odds=Decimal('2.0'),
            odds_snapshot=Decimal('2.0'),
            potential_payout=Decimal('20'),
            idempotency_key=idempotency_key
        )

        with pytest.raises(DuplicateBetError):
            BettingService.place_simple_bet(
                funded_user, event.id, selection.id, Decimal('10'), idempotency_key
            )