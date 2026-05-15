import uuid
from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from typing import Dict, Any, List, Optional

from .models import Event, Market, Selection, Bet, EventStatus, SelectionResult, ComboBet, ComboBetSelection
from apps.wallet.services import WalletService
from apps.users.models import AccountStatus
from apps.core.exceptions import (
    EventNotFoundError,
    EventAlreadyStartedError,
    InvalidMarketError,
    InvalidBetAmountError,
    AccountNotVerifiedError,
    AccountBlockedError,
    SelfExcludedError,
    OddsChangedError,
    DuplicateBetError,
    CashoutNotAvailableError,
    InsufficientFundsError
)


class BettingService:
    MIN_BET_AMOUNT = Decimal('1.00')
    MAX_BET_AMOUNT = Decimal('10000.00')
    CASHOUT_HOUSE_FACTOR = Decimal('0.95')
    ODDS_TOLERANCE = Decimal('0.01')

    @staticmethod
    def validate_selection_odds(event_id: uuid, selection_id: uuid, presented_odds: Decimal = None) -> Dict[str, Any]:
        try:
            event = Event.objects.get(pk=event_id)
        except Event.DoesNotExist:
            raise EventNotFoundError()

        try:
            selection = Selection.objects.select_related('market').get(
                pk=selection_id,
                market__event=event,
                is_active=True
            )
        except Selection.DoesNotExist:
            raise InvalidMarketError()

        if presented_odds is not None:
            current_odds = selection.odds
            odds_changed = abs(current_odds - presented_odds) > BettingService.ODDS_TOLERANCE

            return {
                'selection': selection,
                'current_odds': current_odds,
                'presented_odds': presented_odds,
                'odds_changed': odds_changed,
                'market_suspended': selection.market.is_suspended,
                'event_status': event.status
            }

        return {
            'selection': selection,
            'current_odds': selection.odds,
            'odds_changed': False,
            'market_suspended': selection.market.is_suspended,
            'event_status': event.status
        }

    @staticmethod
    def validate_bet(user, event_id: uuid, selection_id: uuid, amount: Decimal) -> Dict[str, Any]:
        can_bet, reason = user.can_bet()
        if not can_bet:
            if reason == 'account_not_verified':
                raise AccountNotVerifiedError()
            elif reason == 'account_blocked':
                raise AccountBlockedError()
            elif reason == 'self_excluded':
                raise SelfExcludedError()

        if amount < BettingService.MIN_BET_AMOUNT or amount > BettingService.MAX_BET_AMOUNT:
            raise InvalidBetAmountError()

        try:
            event = Event.objects.get(pk=event_id)
        except Event.DoesNotExist:
            raise EventNotFoundError()

        if event.status in [EventStatus.LIVE, EventStatus.FINISHED]:
            raise EventAlreadyStartedError()

        if event.status == EventStatus.SUSPENDED:
            raise EventNotFoundError()

        try:
            selection = Selection.objects.select_related('market').get(
                pk=selection_id,
                market__event=event,
                is_active=True
            )
        except Selection.DoesNotExist:
            raise InvalidMarketError()

        if not selection.market.is_active or selection.market.is_suspended:
            raise InvalidMarketError()

        balance = WalletService.calculate_balance(user)
        if balance < amount:
            raise InsufficientFundsError()

        return {
            'event': event,
            'market': selection.market,
            'selection': selection,
            'current_odds': selection.odds,
            'balance': balance
        }

    @staticmethod
    @transaction.atomic
    def place_simple_bet(user, event_id: uuid, selection_id: uuid, amount: Decimal, idempotency_key: str = None) -> Bet:
        validation = BettingService.validate_bet(user, event_id, selection_id, amount)
        event = validation['event']
        selection = validation['selection']

        if idempotency_key:
            existing = Bet.objects.filter(
                idempotency_key=idempotency_key,
                user=user
            ).first()
            if existing:
                raise DuplicateBetError()

        potential_payout = amount * selection.odds

        bet = Bet.objects.create(
            user=user,
            event=event,
            market=selection.market,
            selection=selection,
            stake=amount,
            odds=selection.odds,
            odds_snapshot=selection.odds,
            potential_payout=potential_payout,
            status=SelectionResult.PENDING,
            idempotency_key=idempotency_key
        )

        WalletService.place_bet(user, amount, bet, idempotency_key)

        return bet

    @staticmethod
    @transaction.atomic
    def settle_bet(bet: Bet, won: bool) -> Dict[str, Any]:
        if bet.status != SelectionResult.PENDING:
            return {'error': 'Apuesta ya liquidada'}

        if won:
            bet.status = SelectionResult.WIN
            bet.settled_at = timezone.now()
            bet.save()
            result = WalletService.settle_bet(bet, won=True, payout=bet.potential_payout)
        else:
            bet.status = SelectionResult.LOST
            bet.settled_at = timezone.now()
            bet.save()
            result = WalletService.settle_bet(bet, won=False)

        return result

    @staticmethod
    @transaction.atomic
    def settle_event(event_id: uuid, home_score: int, away_score: int, results: Dict[uuid, str]) -> Dict[str, Any]:
        try:
            event = Event.objects.get(pk=event_id)
        except Event.DoesNotExist:
            raise EventNotFoundError()

        event.home_score = home_score
        event.away_score = away_score
        event.status = EventStatus.FINISHED
        event.actual_end = timezone.now()
        event.save()

        settled_bets = []
        for selection_id, result in results.items():
            try:
                selection = Selection.objects.get(pk=selection_id)
            except Selection.DoesNotExist:
                continue

            if result == 'won':
                selection.result = SelectionResult.WIN
            elif result == 'lost':
                selection.result = SelectionResult.LOST
            elif result == 'void':
                selection.result = SelectionResult.VOID
            selection.save()

            bets = Bet.objects.filter(selection=selection, status=SelectionResult.PENDING)
            for bet in bets:
                BettingService.settle_bet(bet, result == 'won')
                settled_bets.append(str(bet.id))

        return {
            'event_id': str(event_id),
            'home_score': home_score,
            'away_score': away_score,
            'settled_bets': settled_bets
        }

    @staticmethod
    def calculate_cashout(bet: Bet) -> Decimal:
        if bet.status != SelectionResult.PENDING:
            raise CashoutNotAvailableError()

        if bet.is_combo:
            raise CashoutNotAvailableError()

        current_odds = bet.selection.odds
        original_odds = bet.odds_snapshot

        cashout = (bet.stake * original_odds / current_odds) * BettingService.CASHOUT_HOUSE_FACTOR
        return cashout.quantize(Decimal('0.01'))

    @staticmethod
    @transaction.atomic
    def process_cashout(bet: Bet) -> Dict[str, Any]:
        if bet.status != SelectionResult.PENDING:
            raise CashoutNotAvailableError()

        cashout_amount = BettingService.calculate_cashout(bet)

        bet.status = SelectionResult.CASHED_OUT
        bet.cashout_amount = cashout_amount
        bet.cashout_odds = bet.selection.odds
        bet.settled_at = timezone.now()
        bet.save()

        result = WalletService.process_cashout(bet, cashout_amount)
        return result

    @staticmethod
    def validate_combo_selections(user, selections: List[Dict]) -> Dict[str, Any]:
        if len(selections) < 2:
            raise InvalidBetAmountError()

        events_set = set()
        selections_list = []

        for sel in selections:
            event_id = sel.get('event_id')
            selection_id = sel.get('selection_id')

            if event_id in events_set:
                raise InvalidBetAmountError()
            events_set.add(event_id)

            try:
                event = Event.objects.get(pk=event_id)
            except Event.DoesNotExist:
                raise EventNotFoundError()

            if event.status != EventStatus.SCHEDULED:
                raise EventAlreadyStartedError()

            try:
                selection = Selection.objects.select_related('market').get(
                    pk=selection_id,
                    market__event=event,
                    is_active=True
                )
            except Selection.DoesNotExist:
                raise InvalidMarketError()

            selections_list.append({
                'event': event,
                'market': selection.market,
                'selection': selection
            })

        return {
            'selections': selections_list,
            'total_odds': Decimal('1.0')
        }

    @staticmethod
    @transaction.atomic
    def place_combo_bet(user, selections: List[Dict], amount: Decimal, idempotency_key: str = None) -> ComboBet:
        validation = BettingService.validate_combo_selections(user, selections)
        selections_data = validation['selections']

        can_bet, reason = user.can_bet()
        if not can_bet:
            if reason == 'account_not_verified':
                raise AccountNotVerifiedError()
            elif reason == 'account_blocked':
                raise AccountBlockedError()
            elif reason == 'self_excluded':
                raise SelfExcludedError()

        if amount < BettingService.MIN_BET_AMOUNT or amount > BettingService.MAX_BET_AMOUNT:
            raise InvalidBetAmountError()

        balance = WalletService.calculate_balance(user)
        if balance < amount:
            raise InsufficientFundsError()

        if idempotency_key:
            existing = ComboBet.objects.filter(
                idempotency_key=idempotency_key,
                user=user
            ).first()
            if existing:
                raise DuplicateBetError()

        total_odds = Decimal('1.0')
        for sel_data in selections_data:
            total_odds *= sel_data['selection'].odds

        potential_payout = amount * total_odds

        combo = ComboBet.objects.create(
            user=user,
            total_stake=amount,
            total_odds=total_odds,
            potential_payout=potential_payout,
            status=SelectionResult.PENDING,
            idempotency_key=idempotency_key
        )

        for sel_data in selections_data:
            ComboBetSelection.objects.create(
                combo=combo,
                event=sel_data['event'],
                market=sel_data['market'],
                selection=sel_data['selection'],
                stake=amount,
                odds=sel_data['selection'].odds
            )

        WalletService.place_bet(user, amount, None, idempotency_key)

        return combo

    @staticmethod
    def update_odds(selection_id: uuid, new_odds: Decimal) -> Selection:
        selection = Selection.objects.select_related('market', 'market__event').get(pk=selection_id)
        selection.original_odds = selection.odds
        selection.odds = new_odds
        selection.save()
        return selection

    @staticmethod
    def suspend_market(market_id: uuid, reason: str = None) -> Market:
        market = Market.objects.get(pk=market_id)
        market.is_suspended = True
        market.suspension_reason = reason or 'Suspensión por evento crítico'
        market.save()
        return market

    @staticmethod
    def resume_market(market_id: uuid) -> Market:
        market = Market.objects.get(pk=market_id)
        market.is_suspended = False
        market.suspension_reason = ''
        market.save()
        return market