from django.db import models
from django.conf import settings
from decimal import Decimal
from apps.core.models import TimeStampedModel


class EventStatus(models.TextChoices):
    SCHEDULED = 'programado', 'Programado'
    LIVE = 'en_vivo', 'En Vivo'
    FINISHED = 'finalizado', 'Finalizado'
    SUSPENDED = 'suspendido', 'Suspendido'
    CANCELLED = 'anulado', 'Anulado'


class MarketType(models.TextChoices):
    WIN_1X2 = '1X2', '1X2 (Gana Local/Empate/Gana Visitante)'
    OVER_UNDER = 'OVER_UNDER', 'Over/Under 2.5'
    BTTS = 'BTTS', 'Ambos Equipos Anotan'
    HANDICAP = 'HANDICAP', 'Handicap Asiático'


class SelectionResult(models.TextChoices):
    PENDING = 'pending', 'Pendiente'
    WIN = 'won', 'Ganada'
    LOST = 'lost', 'Perdida'
    VOID = 'void', 'Nula'
    CANCELLED = 'cancelled', 'Cancelada'
    CASHED_OUT = 'cashed_out', 'Cash-out'


class SportType(models.TextChoices):
    FOOTBALL = 'football', 'Fútbol'
    BASKETBALL = 'basketball', 'Baloncesto'
    TENNIS = 'tennis', 'Tenis'


class Team(TimeStampedModel):
    name = models.CharField(max_length=100)
    short_name = models.CharField(max_length=10)
    sport = models.CharField(max_length=20, choices=SportType.choices)
    country = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = 'teams'

    def __str__(self):
        return self.name


class Event(TimeStampedModel):
    home_team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='home_events')
    away_team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='away_events')
    sport = models.CharField(max_length=20, choices=SportType.choices, default=SportType.FOOTBALL)
    status = models.CharField(max_length=20, choices=EventStatus.choices, default=EventStatus.SCHEDULED, db_index=True)
    scheduled_start = models.DateTimeField(db_index=True)
    actual_start = models.DateTimeField(null=True, blank=True)
    actual_end = models.DateTimeField(null=True, blank=True)
    home_score = models.PositiveIntegerField(default=0)
    away_score = models.PositiveIntegerField(default=0)
    metadata = models.JSONField(default=dict, blank=True)
    live_suspended_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'events'
        ordering = ['-scheduled_start']
        indexes = [
            models.Index(fields=['status', 'scheduled_start']),
            models.Index(fields=['home_team', 'away_team']),
        ]

    def __str__(self):
        return f"{self.home_team.short_name} vs {self.away_team.short_name}"


class Market(TimeStampedModel):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='markets')
    market_type = models.CharField(max_length=20, choices=MarketType.choices)
    is_active = models.BooleanField(default=True)
    is_suspended = models.BooleanField(default=False)
    suspension_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'markets'
        unique_together = ['event', 'market_type']

    def __str__(self):
        return f"{self.event} - {self.market_type}"


class Selection(TimeStampedModel):
    market = models.ForeignKey(Market, on_delete=models.CASCADE, related_name='selections')
    name = models.CharField(max_length=100)
    odds = models.DecimalField(max_digits=8, decimal_places=4)
    original_odds = models.DecimalField(max_digits=8, decimal_places=4, default=Decimal('1.0'))
    is_active = models.BooleanField(default=True)
    result = models.CharField(max_length=20, choices=SelectionResult.choices, default=SelectionResult.PENDING)
    handicap = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = 'selections'
        ordering = ['market', 'name']

    def __str__(self):
        return f"{self.name} @ {self.odds}"


class Bet(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='bets')
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='bets')
    market = models.ForeignKey(Market, on_delete=models.CASCADE, related_name='bets')
    selection = models.ForeignKey(Selection, on_delete=models.CASCADE, related_name='bets')
    stake = models.DecimalField(max_digits=18, decimal_places=4)
    odds = models.DecimalField(max_digits=8, decimal_places=4)
    odds_snapshot = models.DecimalField(max_digits=8, decimal_places=4)
    potential_payout = models.DecimalField(max_digits=18, decimal_places=4)
    status = models.CharField(max_length=20, choices=SelectionResult.choices, default=SelectionResult.PENDING)
    is_combo = models.BooleanField(default=False)
    combo_parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='combo_parts')
    cashout_amount = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    cashout_odds = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    settled_at = models.DateTimeField(null=True, blank=True)
    idempotency_key = models.CharField(max_length=100, null=True, blank=True, db_index=True)

    class Meta:
        db_table = 'bets'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'status']),
            models.Index(fields=['event', 'status']),
            models.Index(fields=['idempotency_key']),
        ]

    def __str__(self):
        return f"Bet #{self.id} - {self.user.email} - {self.stake} @ {self.odds}"

    def calculate_payout(self):
        return self.stake * self.odds


class ComboBet(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='combo_bets')
    total_stake = models.DecimalField(max_digits=18, decimal_places=4)
    total_odds = models.DecimalField(max_digits=8, decimal_places=4)
    potential_payout = models.DecimalField(max_digits=18, decimal_places=4)
    status = models.CharField(max_length=20, choices=SelectionResult.choices, default=SelectionResult.PENDING)
    settled_at = models.DateTimeField(null=True, blank=True)
    idempotency_key = models.CharField(max_length=100, null=True, blank=True, db_index=True)

    class Meta:
        db_table = 'combo_bets'

    def calculate_payout(self):
        return self.total_stake * self.total_odds


class ComboBetSelection(TimeStampedModel):
    combo = models.ForeignKey(ComboBet, on_delete=models.CASCADE, related_name='selections')
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    market = models.ForeignKey(Market, on_delete=models.CASCADE)
    selection = models.ForeignKey(Selection, on_delete=models.CASCADE)
    stake = models.DecimalField(max_digits=18, decimal_places=4)
    odds = models.DecimalField(max_digits=8, decimal_places=4)
    status = models.CharField(max_length=20, choices=SelectionResult.choices, default=SelectionResult.PENDING)

    class Meta:
        db_table = 'combo_bet_selections'