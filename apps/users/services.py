from django.utils import timezone
from django.db import transaction
from datetime import timedelta
from decimal import Decimal

from apps.core.validators import validate_peruvian_dni, validate_age
from apps.core.exceptions import FairBetException
from .models import AccountStatus, SelfExclusion, DepositLimit


class KYCService:
    @staticmethod
    @transaction.atomic
    def verify_user(user, dni: str, birth_date):
        if user.account_status == AccountStatus.VERIFIED:
            raise FairBetException('El usuario ya está verificado')

        if not validate_peruvian_dni(dni):
            raise FairBetException('El DNI es inválido (dígito verificador incorrecto)')

        if not validate_age(birth_date):
            raise FairBetException('Debes ser mayor de 18 años')

        user.dni = dni
        user.birth_date = birth_date
        user.account_status = AccountStatus.VERIFIED
        user.kyc_verified_at = timezone.now()
        user.save()

        if not hasattr(user, 'deposit_limit'):
            DepositLimit.objects.create(
                user=user,
                daily_limit=Decimal('1000'),
                weekly_limit=Decimal('5000'),
                monthly_limit=Decimal('20000')
            )

        return user

    @staticmethod
    def reject_user(user, reason: str):
        user.account_status = AccountStatus.PENDING_VERIFICATION
        user.kyc_rejected_at = timezone.now()
        user.rejection_reason = reason
        user.save()

    @staticmethod
    def block_user(user, reason: str = 'Violación de términos'):
        user.account_status = AccountStatus.BLOCKED
        user.save()

    @staticmethod
    @transaction.atomic
    def request_self_exclusion(user, days: int, reason: str = 'Usuario'):
        if days not in [7, 30, 90]:
            raise FairBetException('Duración de autoexclusión no válida')

        user.account_status = AccountStatus.SELF_EXCLUDED
        user.save()

        start_date = timezone.now().date()
        end_date = start_date + timedelta(days=days)

        SelfExclusion.objects.create(
            user=user,
            start_date=start_date,
            end_date=end_date,
            reason=reason
        )

    @staticmethod
    @transaction.atomic
    def update_deposit_limits(user, daily=None, weekly=None, monthly=None):
        if not hasattr(user, 'deposit_limit'):
            raise FairBetException('El usuario no tiene límites configurados')

        limits = user.deposit_limit

        current_daily = limits.daily_limit
        new_daily = Decimal(str(daily)) if daily else None

        if new_daily and new_daily > current_daily:
            if limits.last_increase_at:
                time_since_increase = timezone.now() - limits.last_increase_at
                if time_since_increase < timedelta(hours=24):
                    raise FairBetException('Debes esperar 24 horas para aumentar tu límite de depósito')
            limits.last_increase_at = timezone.now()

        if daily:
            limits.daily_limit = Decimal(str(daily))
        if weekly:
            limits.weekly_limit = Decimal(str(weekly))
        if monthly:
            limits.monthly_limit = Decimal(str(monthly))

        limits.save()
        return limits

    @staticmethod
    def get_deposit_limits(user):
        if not hasattr(user, 'deposit_limit'):
            return {
                'daily': Decimal('1000'),
                'weekly': Decimal('5000'),
                'monthly': Decimal('20000')
            }
        return {
            'daily': user.deposit_limit.daily_limit,
            'weekly': user.deposit_limit.weekly_limit,
            'monthly': user.deposit_limit.monthly_limit
        }

    @staticmethod
    def check_deposit_limit(user, amount: Decimal):
        if not hasattr(user, 'deposit_limit'):
            return True

        from apps.wallet.models import LedgerEntry, Account
        from django.db.models import Sum
        from django.db.models.functions import Coalesce

        today = timezone.now().date()
        week_start = today - timedelta(days=today.weekday())
        month_start = today.replace(day=1)

        daily_deposits = LedgerEntry.objects.filter(
            user=user,
            account=Account.DEPOSITS,
            direction=LedgerEntry.DIRECTION_CREDIT,
            created_at__date=today
        ).aggregate(total=Coalesce(Sum('amount'), Decimal('0')))['total']

        weekly_deposits = LedgerEntry.objects.filter(
            user=user,
            account=Account.DEPOSITS,
            direction=LedgerEntry.DIRECTION_CREDIT,
            created_at__date__gte=week_start
        ).aggregate(total=Coalesce(Sum('amount'), Decimal('0')))['total']

        monthly_deposits = LedgerEntry.objects.filter(
            user=user,
            account=Account.DEPOSITS,
            direction=LedgerEntry.DIRECTION_CREDIT,
            created_at__date__gte=month_start
        ).aggregate(total=Coalesce(Sum('amount'), Decimal('0')))['total']

        limits = user.deposit_limit
        remaining_daily = limits.daily_limit - daily_deposits
        remaining_weekly = limits.weekly_limit - weekly_deposits
        remaining_monthly = limits.monthly_limit - monthly_deposits

        if amount > remaining_daily:
            return False, 'daily_limit_exceeded'
        if amount > remaining_weekly:
            return False, 'weekly_limit_exceeded'
        if amount > remaining_monthly:
            return False, 'monthly_limit_exceeded'

        return True, None