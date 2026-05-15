import hashlib
import json
from django.db import models
from django.conf import settings
from apps.core.models import TimeStampedModel


class AuditEventType(models.TextChoices):
    USER_REGISTERED = 'user_registered', 'Usuario Registrado'
    USER_KYC_VERIFIED = 'user_kyc_verified', 'Usuario Verificado KYC'
    USER_SELF_EXCLUDED = 'user_self_excluded', 'Usuario Autoexcluído'
    DEPOSIT = 'deposit', 'Depósito'
    WITHDRAWAL = 'retiro', 'Retiro'
    BET_PLACED = 'bet_placed', 'Apuesta Colocada'
    BET_WON = 'bet_won', 'Apuesta Ganada'
    BET_LOST = 'bet_lost', 'Apuesta Perdida'
    BET_CASHED_OUT = 'bet_cashed_out', 'Cash-out Realizado'
    ODDS_CHANGED = 'odds_changed', 'Cuota Cambiada'
    MARKET_SUSPENDED = 'market_suspended', 'Mercado Suspendido'
    MARKET_RESUMED = 'market_resumed', 'Mercado Reanudado'
    EVENT_STARTED = 'event_started', 'Evento Iniciado'
    EVENT_FINISHED = 'event_finished', 'Evento Finalizado'
    LIMIT_CHANGED = 'limit_changed', 'Límite Cambiado'


class AuditLog(TimeStampedModel):
    event_type = models.CharField(max_length=50, choices=AuditEventType.choices, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs'
    )
    entity_type = models.CharField(max_length=50, blank=True)
    entity_id = models.UUIDField(null=True, blank=True)
    payload = models.JSONField()
    previous_hash = models.CharField(max_length=64, blank=True)
    hash = models.CharField(max_length=64, unique=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = 'audit_logs'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'event_type', 'created_at']),
            models.Index(fields=['entity_type', 'entity_id']),
            models.Index(fields=['event_type', 'created_at']),
        ]

    def __str__(self):
        return f"{self.event_type} - {self.created_at}"

    def compute_hash(self, previous_hash: str = None) -> str:
        payload_str = json.dumps(self.payload, sort_keys=True, default=str)
        hash_input = f"{previous_hash or ''}{self.event_type}{payload_str}{str(self.created_at)}"
        return hashlib.sha256(hash_input.encode()).hexdigest()

    def save(self, *args, **kwargs):
        if not self.previous_hash:
            last_log = AuditLog.objects.order_by('-created_at').first()
            self.previous_hash = last_log.hash if last_log else '0' * 64

        if not self.hash:
            self.hash = self.compute_hash(self.previous_hash)

        super().save(*args, **kwargs)


class AuditIntegrityCheck(TimeStampedModel):
    checked_at = models.DateTimeField()
    total_entries = models.PositiveIntegerField()
    valid_entries = models.PositiveIntegerField()
    broken_chain = models.BooleanField(default=False)
    first_broken_at = models.DateTimeField(null=True, blank=True)
    result = models.JSONField()

    class Meta:
        db_table = 'audit_integrity_checks'
        ordering = ['-checked_at']

    def __str__(self):
        return f"Integrity check {self.checked_at} - {'OK' if not self.broken_chain else 'BROKEN'}"