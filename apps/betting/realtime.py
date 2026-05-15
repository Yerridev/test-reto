import json
import asyncio
from decimal import Decimal
from django.db.models import F
from django.utils import timezone
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync


class OddsRealtimeService:
    CRITICAL_EVENT_DURATION = 60

    @staticmethod
    def broadcast_odds_update(event_id: str, market_id: str, selection_id: str, new_odds: float):
        channel_layer = get_channel_layer()
        group_name = f'odds_{event_id}'

        message = {
            'type': 'odds_update',
            'event_id': event_id,
            'market_id': market_id,
            'selection_id': selection_id,
            'new_odds': new_odds,
            'timestamp': timezone.now().isoformat()
        }

        async_to_sync(channel_layer.group_send)(group_name, {
            'type': 'send_odds_update',
            'message': message
        })

    @staticmethod
    def broadcast_event_update(event_id: str, event_data: dict):
        channel_layer = get_channel_layer()

        message = {
            'type': 'event_update',
            'event_id': event_id,
            'data': event_data,
            'timestamp': timezone.now().isoformat()
        }

        async_to_sync(channel_layer.group_send)('live_events', {
            'type': 'send_event_update',
            'message': message
        })

    @staticmethod
    def suspend_market_for_critical_event(market_id: str, reason: str = 'Evento crítico'):
        from .models import Market

        market = Market.objects.get(pk=market_id)
        market.is_suspended = True
        market.suspension_reason = reason
        market.save()

        event = market.event
        event.live_suspended_until = timezone.now() + timezone.timedelta(seconds=OddsRealtimeService.CRITICAL_EVENT_DURATION)
        event.save()

        OddsRealtimeService.broadcast_event_update(
            str(event.id),
            {
                'status': 'suspended',
                'suspended_until': event.live_suspended_until.isoformat(),
                'reason': reason
            }
        )

        return market

    @staticmethod
    def resume_market(market_id: str):
        from .models import Market

        market = Market.objects.get(pk=market_id)
        market.is_suspended = False
        market.suspension_reason = ''
        market.save()

        event = market.event
        event.live_suspended_until = None
        event.save()

        OddsRealtimeService.broadcast_event_update(
            str(event.id),
            {
                'status': 'resumed',
                'market_id': market_id
            }
        )

        return market

    @staticmethod
    def notify_critical_event(event_id: str, event_type: str):
        from .models import Event, Market

        try:
            event = Event.objects.get(pk=event_id)
        except Event.DoesNotExist:
            return

        reason = ''
        if event_type == 'goal':
            reason = 'Gol registrado - mercado temporalmente suspendido'
        elif event_type == 'red_card':
            reason = 'Tarjeta roja - mercado temporalmente suspendido'
        elif event_type == 'penalty':
            reason = 'Penalty - mercado temporalmente suspendido'

        markets = event.markets.filter(is_active=True)
        for market in markets:
            OddsRealtimeService.suspend_market_for_critical_event(str(market.id), reason)

    @staticmethod
    def simulate_odds_change(selection_id: str, min_odds: float = 1.1, max_odds: float = 5.0):
        from .models import Selection, Market

        import random
        new_odds = Decimal(str(round(random.uniform(min_odds, max_odds), 2)))

        selection = Selection.objects.select_related('market', 'market__event').get(pk=selection_id)
        selection.original_odds = selection.odds
        selection.odds = new_odds
        selection.save()

        OddsRealtimeService.broadcast_odds_update(
            str(selection.market.event.id),
            str(selection.market.id),
            str(selection.id),
            float(new_odds)
        )

        return selection