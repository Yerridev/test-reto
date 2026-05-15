from rest_framework import serializers
from decimal import Decimal
from .models import Event, Market, Selection, Bet, Team, ComboBet, ComboBetSelection


class TeamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Team
        fields = ['id', 'name', 'short_name', 'sport', 'country']


class SelectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Selection
        fields = ['id', 'name', 'odds', 'original_odds', 'is_active', 'result', 'handicap']


class MarketSerializer(serializers.ModelSerializer):
    selections = SelectionSerializer(many=True, read_only=True)

    class Meta:
        model = Market
        fields = ['id', 'market_type', 'is_active', 'is_suspended', 'suspension_reason', 'selections']


class EventSerializer(serializers.ModelSerializer):
    home_team = TeamSerializer(read_only=True)
    away_team = TeamSerializer(read_only=True)
    markets = MarketSerializer(many=True, read_only=True)

    class Meta:
        model = Event
        fields = [
            'id', 'home_team', 'away_team', 'sport', 'status',
            'scheduled_start', 'actual_start', 'actual_end',
            'home_score', 'away_score', 'markets', 'metadata'
        ]


class EventListSerializer(serializers.ModelSerializer):
    home_team = serializers.StringRelatedField()
    away_team = serializers.StringRelatedField()

    class Meta:
        model = Event
        fields = [
            'id', 'home_team', 'away_team', 'sport', 'status',
            'scheduled_start', 'home_score', 'away_score'
        ]


class PlaceBetSerializer(serializers.Serializer):
    event_id = serializers.UUIDField()
    market_type = serializers.CharField()
    selection_id = serializers.UUIDField()
    stake = serializers.DecimalField(max_digits=18, decimal_places=4, min_value=Decimal('0.01'))
    idempotency_key = serializers.CharField(required=False, allow_blank=True)


class BetSerializer(serializers.ModelSerializer):
    event = EventListSerializer(read_only=True)
    selection = SelectionSerializer(read_only=True)

    class Meta:
        model = Bet
        fields = [
            'id', 'event', 'selection', 'stake', 'odds', 'odds_snapshot',
            'potential_payout', 'status', 'is_combo', 'cashout_amount',
            'cashout_odds', 'created_at', 'settled_at'
        ]


class ComboBetSerializer(serializers.ModelSerializer):
    selections = serializers.SerializerMethodField()

    class Meta:
        model = ComboBet
        fields = ['id', 'total_stake', 'total_odds', 'potential_payout', 'status', 'created_at', 'settled_at', 'selections']

    def get_selections(self, obj):
        selections = ComboBetSelection.objects.filter(combo=obj)
        return [{
            'event': f"{s.event.home_team.short_name} vs {s.event.away_team.short_name}",
            'selection': s.selection.name,
            'odds': float(s.odds),
            'status': s.status
        } for s in selections]


class PlaceComboBetSerializer(serializers.Serializer):
    selections = serializers.ListField(
        child=serializers.DictField(
            child=serializers.UUIDField()
        ),
        min_length=2,
        max_length=10
    )
    stake = serializers.DecimalField(max_digits=18, decimal_places=4, min_value=Decimal('0.01'))
    idempotency_key = serializers.CharField(required=False, allow_blank=True)


class ValidateSelectionSerializer(serializers.Serializer):
    event_id = serializers.UUIDField()
    selection_id = serializers.UUIDField()
    presented_odds = serializers.DecimalField(
        max_digits=8, decimal_places=4, required=False
    )


class CashoutSerializer(serializers.Serializer):
    bet_id = serializers.UUIDField()


class SettleMarketSerializer(serializers.Serializer):
    selection_id = serializers.UUIDField()
    result = serializers.ChoiceField(choices=['won', 'lost', 'void'])


class EventSettleSerializer(serializers.Serializer):
    home_score = serializers.IntegerField(min_value=0)
    away_score = serializers.IntegerField(min_value=0)
    selections = SettleMarketSerializer(many=True)


class CreateEventSerializer(serializers.ModelSerializer):
    home_team_id = serializers.UUIDField()
    away_team_id = serializers.UUIDField()

    class Meta:
        model = Event
        fields = ['home_team_id', 'away_team_id', 'sport', 'scheduled_start']