from django.db import models
from django.conf import settings
from decimal import Decimal
from apps.core.models import TimeStampedModel


class Account(models.TextChoices):
    WALLET_USER = 'wallet_usuario', 'Wallet Usuario'
    HOUSE = 'casa', 'Casa (Banco)'
    PENDING_BETS = 'apuestas_pendientes', 'Apuestas Pendientes'
    BONUS = 'bonos', 'Bonos'
    DEPOSITS = 'depositos', 'Depósitos'
    WITHDRAWALS = 'retiros', 'Retiros'
    WON_BETS = 'apuestas_ganadas', 'Apuestas Ganadas'
    LOST_BETS = 'apuestas_perdidas', 'Apuestas Perdidas'


class LedgerEntry(TimeStampedModel):
    DIRECTION_DEBIT = 'DEBIT'
    DIRECTION_CREDIT = 'CREDIT'
    DIRECTION_CHOICES = [
        (DIRECTION_DEBIT, 'Débito'),
        (DIRECTION_CREDIT, 'Crédito'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ledger_entries'
    )
    account = models.CharField(max_length=30, choices=Account.choices, db_index=True)
    amount = models.DecimalField(max_digits=18, decimal_places=4)
    direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES)
    transaction_id = models.UUIDField(db_index=True)
    bet = models.ForeignKey(
        'betting.Bet',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ledger_entries'
    )
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'ledger_entries'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'account', 'created_at']),
            models.Index(fields=['transaction_id']),
            models.Index(fields=['bet']),
        ]

    def __str__(self):
        return f"{self.user.email} | {self.account} | {self.direction} {self.amount}"

    @property
    def signed_amount(self):
        return self.amount if self.direction == self.DIRECTION_CREDIT else -self.amount


class IdempotencyKey(TimeStampedModel):
    key = models.CharField(max_length=100, unique=True, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='idempotency_keys'
    )
    endpoint = models.CharField(max_length=100)
    request_hash = models.CharField(max_length=64)
    response_data = models.JSONField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'idempotency_keys'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.key} - {self.endpoint}"