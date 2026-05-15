import pytest
import uuid
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone
from django.db import transaction

from apps.betting.models import (
    Event, Market, Selection, Bet, Team, EventStatus, MarketType, SelectionResult, SportType
)
from apps.betting.services import BettingService
from apps.core.exceptions import (
    EventNotFoundError,
    EventAlreadyStartedError,
    InvalidMarketError,
    InsufficientFundsError,
    AccountNotVerifiedError
)


@pytest.mark.django_db
class TestBettingService:
    """Tests del servicio de betting"""

    def test_validate_bet_success(self, funded_user, event, market, selection):
        result = BettingService.validate_bet(
            funded_user, event.id, selection.id, Decimal('10')
        )
        assert result['selection'] == selection
        assert result['current_odds'] == selection.odds

    def test_validate_bet_event_not_found(self, funded_user):
        with pytest.raises(EventNotFoundError):
            BettingService.validate_bet(
                funded_user, uuid.uuid4(), uuid.uuid4(), Decimal('10')
            )

    def test_validate_bet_event_already_started(self, funded_user, event, market, selection):
        event.status = EventStatus.LIVE
        event.save()

        with pytest.raises(EventAlreadyStartedError):
            BettingService.validate_bet(
                funded_user, event.id, selection.id, Decimal('10')
            )

    def test_validate_bet_insufficient_funds(self, funded_user, event, market, selection):
        with pytest.raises(InsufficientFundsError):
            BettingService.validate_bet(
                funded_user, event.id, selection.id, Decimal('10000')
            )

    def test_validate_bet_unverified_account(self, unverified_user, event, market, selection):
        with pytest.raises(AccountNotVerifiedError):
            BettingService.validate_bet(
                unverified_user, event.id, selection.id, Decimal('10')
            )

    def test_place_simple_bet_success(self, funded_user, event, market, selection):
        initial_balance = funded_user.get_balance() if hasattr(funded_user, 'get_balance') else Decimal('0')

        bet = BettingService.place_simple_bet(
            funded_user, event.id, selection.id, Decimal('10')
        )

        assert bet.status == SelectionResult.PENDING
        assert bet.stake == Decimal('10')
        assert bet.odds == selection.odds
        assert bet.potential_payout == Decimal('10') * selection.odds


@pytest.mark.django_db
class TestOddsValidation:
    """Tests de validación de cuotas y re-cotización"""

    def test_odds_changed_detection(self, funded_user, event, market, selection):
        original_odds = selection.odds

        validation = BettingService.validate_selection_odds(
            event.id, selection.id, original_odds
        )
        assert validation['odds_changed'] == False

        selection.odds = Decimal('3.00')
        selection.save()

        validation = BettingService.validate_selection_odds(
            event.id, selection.id, original_odds
        )
        assert validation['odds_changed'] == True

    def test_market_suspended_detection(self, funded_user, event, market, selection):
        market.is_suspended = True
        market.save()

        validation = BettingService.validate_selection_odds(
            event.id, selection.id
        )
        assert validation['market_suspended'] == True


@pytest.mark.django_db
class TestSettlement:
    """Tests de liquidación de apuestas"""

    def test_settle_bet_won(self, funded_user, event, market, selection):
        from apps.wallet.services import WalletService
        from apps.wallet.models import LedgerEntry

        bet = Bet.objects.create(
            user=funded_user,
            event=event,
            market=market,
            selection=selection,
            stake=Decimal('100'),
            odds=Decimal('2.0'),
            odds_snapshot=Decimal('2.0'),
            potential_payout=Decimal('200'),
            status=SelectionResult.PENDING
        )

        WalletService.place_bet(funded_user, Decimal('100'), bet)

        result = BettingService.settle_bet(bet, won=True)

        bet.refresh_from_db()
        assert bet.status == SelectionResult.WIN

    def test_settle_bet_lost(self, funded_user, event, market, selection):
        from apps.wallet.services import WalletService

        bet = Bet.objects.create(
            user=funded_user,
            event=event,
            market=market,
            selection=selection,
            stake=Decimal('100'),
            odds=Decimal('2.0'),
            odds_snapshot=Decimal('2.0'),
            potential_payout=Decimal('200'),
            status=SelectionResult.PENDING
        )

        WalletService.place_bet(funded_user, Decimal('100'), bet)

        result = BettingService.settle_bet(bet, won=False)

        bet.refresh_from_db()
        assert bet.status == SelectionResult.LOST


@pytest.mark.django_db
class TestCashout:
    """Tests de cash-out"""

    def test_calculate_cashout(self, funded_user, event, market, selection):
        bet = Bet.objects.create(
            user=funded_user,
            event=event,
            market=market,
            selection=selection,
            stake=Decimal('100'),
            odds=Decimal('2.0'),
            odds_snapshot=Decimal('2.0'),
            potential_payout=Decimal('200'),
            status=SelectionResult.PENDING
        )

        cashout = BettingService.calculate_cashout(bet)

        expected = (Decimal('100') * Decimal('2.0') / Decimal('2.0')) * Decimal('0.95')
        assert cashout == expected.quantize(Decimal('0.01'))

    def test_cashout_not_available_for_settled_bet(self, funded_user, event, market, selection):
        bet = Bet.objects.create(
            user=funded_user,
            event=event,
            market=market,
            selection=selection,
            stake=Decimal('100'),
            odds=Decimal('2.0'),
            odds_snapshot=Decimal('2.0'),
            potential_payout=Decimal('200'),
            status=SelectionResult.WIN
        )

        from apps.core.exceptions import CashoutNotAvailableError
        with pytest.raises(CashoutNotAvailableError):
            BettingService.calculate_cashout(bet)


@pytest.mark.django_db
class TestComboBets:
    """Tests de apuestas combinadas"""

    def test_validate_combo_selections_different_events(self, funded_user, team_a, team_b, event, selection):
        from apps.betting.models import Event, Market, Selection, MarketType

        event2 = Event.objects.create(
            home_team=team_a,
            away_team=team_b,
            sport=SportType.FOOTBALL,
            status=EventStatus.SCHEDULED,
            scheduled_start=timezone.now() + timedelta(days=2)
        )

        market2 = Market.objects.create(
            event=event2,
            market_type=MarketType.WIN_1X2,
            is_active=True
        )

        selection2 = Selection.objects.create(
            market=market2,
            name='Gana Equipo',
            odds=Decimal('1.5'),
            is_active=True
        )

        selections_data = [
            {'event_id': str(event.id), 'selection_id': str(selection.id)},
            {'event_id': str(event2.id), 'selection_id': str(selection2.id)}
        ]

        validation = BettingService.validate_combo_selections(funded_user, selections_data)
        assert len(validation['selections']) == 2

    def test_validate_combo_same_event_rejected(self, funded_user, event, market, selection):
        from apps.betting.models import Selection

        selection2 = Selection.objects.create(
            market=market,
            name='Empate',
            odds=Decimal('3.0'),
            is_active=True
        )

        selections_data = [
            {'event_id': str(event.id), 'selection_id': str(selection.id)},
            {'event_id': str(event.id), 'selection_id': str(selection2.id)}
        ]

        with pytest.raises(Exception):
            BettingService.validate_combo_selections(funded_user, selections_data)


@pytest.mark.django_db
class TestEventStatusMachine:
    """Tests de la máquina de estados de eventos"""

    def test_event_cannot_bet_when_scheduled_but_started(self, funded_user, event, market, selection):
        event.status = EventStatus.LIVE
        event.save()

        with pytest.raises(EventAlreadyStartedError):
            BettingService.validate_bet(funded_user, event.id, selection.id, Decimal('10'))

    def test_event_can_bet_when_scheduled(self, funded_user, event, market, selection):
        event.status = EventStatus.SCHEDULED
        event.save()

        result = BettingService.validate_bet(funded_user, event.id, selection.id, Decimal('10'))
        assert result is not None

    def test_event_cannot_bet_when_finished(self, funded_user, event, market, selection):
        event.status = EventStatus.FINISHED
        event.save()

        with pytest.raises(EventAlreadyStartedError):
            BettingService.validate_bet(funded_user, event.id, selection.id, Decimal('10'))


def add_suffix_to_db_name():
    pass