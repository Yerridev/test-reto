from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from apps.core.models import TimeStampedModel


class AccountStatus(models.TextChoices):
    PENDING_VERIFICATION = 'pendiente_verificacion', 'Pendiente de Verificación'
    VERIFIED = 'verificado', 'Verificado'
    BLOCKED = 'bloqueado', 'Bloqueado'
    SELF_EXCLUDED = 'autoexcluido', 'Autoexcluído'


class User(AbstractUser, TimeStampedModel):
    email = models.EmailField(unique=True)
    dni = models.CharField(max_length=8, unique=True, null=True, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    account_status = models.CharField(
        max_length=30,
        choices=AccountStatus.choices,
        default=AccountStatus.PENDING_VERIFICATION
    )
    kyc_verified_at = models.DateTimeField(null=True, blank=True)
    kyc_rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    class Meta:
        db_table = 'users'
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'

    def __str__(self):
        return self.email

    @property
    def is_verified(self):
        return self.account_status == AccountStatus.VERIFIED

    @property
    def is_blocked(self):
        return self.account_status == AccountStatus.BLOCKED

    @property
    def is_self_excluded(self):
        if self.account_status == AccountStatus.SELF_EXCLUDED:
            exclusion = getattr(self, 'active_self_exclusion', None)
            if exclusion and exclusion.end_date > timezone.now():
                return True
        return False

    def can_bet(self):
        if not self.is_verified:
            return False, 'account_not_verified'
        if self.is_blocked:
            return False, 'account_blocked'
        if self.is_self_excluded:
            return False, 'self_excluded'
        return True, None

    @property
    def balance(self):
        from apps.wallet.services import WalletService
        return WalletService.calculate_balance(self)


class SelfExclusion(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='self_exclusions')
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.CharField(max_length=50)
    is_indefinite = models.BooleanField(default=False)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'self_exclusions'
        verbose_name = 'Autoexclusión'
        verbose_name_plural = 'Autoexclusiones'

    def __str__(self):
        return f"{self.user.email} - {self.start_date} to {self.end_date}"


class DepositLimit(TimeStampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='deposit_limit')
    daily_limit = models.DecimalField(max_digits=18, decimal_places=4, default=1000)
    weekly_limit = models.DecimalField(max_digits=18, decimal_places=4, default=5000)
    monthly_limit = models.DecimalField(max_digits=18, decimal_places=4, default=20000)
    last_increase_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'deposit_limits'
        verbose_name = 'Límite de Depósito'
        verbose_name_plural = 'Límites de Depósito'

    def __str__(self):
        return f"Límites de {self.user.email}"


class LoginAttempt(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='login_attempts')
    ip_address = models.GenericIPAddressField()
    user_agent = models.CharField(max_length=500, blank=True)
    success = models.BooleanField()
    failure_reason = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = 'login_attempts'
        verbose_name = 'Intento de Login'
        verbose_name_plural = 'Intentos de Login'