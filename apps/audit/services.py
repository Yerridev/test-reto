import json
import hashlib
from datetime import datetime
from django.db.models import Max
from django.utils import timezone
from typing import Dict, Any, Optional

from .models import AuditLog, AuditEventType, AuditIntegrityCheck


class AuditService:
    @staticmethod
    def log_event(
        event_type: str,
        user=None,
        entity_type: str = None,
        entity_id: str = None,
        payload: Dict[str, Any] = None,
        ip_address: str = None,
        user_agent: str = None
    ) -> AuditLog:
        return AuditLog.objects.create(
            event_type=event_type,
            user=user,
            entity_type=entity_type,
            entity_id=entity_id,
            payload=payload or {},
            ip_address=ip_address,
            user_agent=user_agent
        )

    @staticmethod
    def log_user_action(user, action: str, details: Dict[str, Any], request=None):
        ip_address = None
        user_agent = None

        if request:
            ip_address = AuditService.get_client_ip(request)
            user_agent = request.META.get('HTTP_USER_AGENT', '')[:500]

        event_type_map = {
            'register': AuditEventType.USER_REGISTERED,
            'kyc_verified': AuditEventType.USER_KYC_VERIFIED,
            'self_excluded': AuditEventType.USER_SELF_EXCLUDED,
            'deposit': AuditEventType.DEPOSIT,
            'withdraw': AuditEventType.WITHDRAWAL,
        }

        return AuditService.log_event(
            event_type=event_type_map.get(action, action),
            user=user,
            entity_type='user',
            entity_id=str(user.id) if user else None,
            payload=details,
            ip_address=ip_address,
            user_agent=user_agent
        )

    @staticmethod
    def log_bet_action(bet, action: str, details: Dict[str, Any]):
        event_type_map = {
            'placed': AuditEventType.BET_PLACED,
            'won': AuditEventType.BET_WON,
            'lost': AuditEventType.BET_LOST,
            'cashed_out': AuditEventType.BET_CASHED_OUT,
        }

        return AuditService.log_event(
            event_type=event_type_map.get(action, action),
            user=bet.user,
            entity_type='bet',
            entity_id=str(bet.id),
            payload=details
        )

    @staticmethod
    def log_odds_change(selection, old_odds, new_odds):
        return AuditService.log_event(
            event_type=AuditEventType.ODDS_CHANGED,
            entity_type='selection',
            entity_id=str(selection.id),
            payload={
                'selection_name': selection.name,
                'event': str(selection.market.event),
                'old_odds': str(old_odds),
                'new_odds': str(new_odds),
                'market_type': selection.market.market_type
            }
        )

    @staticmethod
    def get_client_ip(request) -> str:
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip

    @staticmethod
    def verify_integrity() -> AuditIntegrityCheck:
        all_logs = AuditLog.objects.all().order_by('created_at')
        total = all_logs.count()

        if total == 0:
            check = AuditIntegrityCheck.objects.create(
                checked_at=timezone.now(),
                total_entries=0,
                valid_entries=0,
                broken_chain=False,
                result={'message': 'No hay entradas de auditoría'}
            )
            return check

        valid_count = 0
        broken_at = None
        results = []

        previous_hash = None
        for log in all_logs:
            expected_previous = previous_hash if previous_hash else '0' * 64

            if log.previous_hash != expected_previous:
                broken_at = log.created_at
                results.append({
                    'log_id': str(log.id),
                    'created_at': str(log.created_at),
                    'expected_previous_hash': expected_previous,
                    'actual_previous_hash': log.previous_hash
                })
                break

            computed = log.compute_hash(log.previous_hash)
            if computed == log.hash:
                valid_count += 1
            else:
                broken_at = log.created_at
                results.append({
                    'log_id': str(log.id),
                    'created_at': str(log.created_at),
                    'expected_hash': computed,
                    'actual_hash': log.hash
                })
                break

            previous_hash = log.hash

        check = AuditIntegrityCheck.objects.create(
            checked_at=timezone.now(),
            total_entries=total,
            valid_entries=valid_count,
            broken_chain=broken_at is not None,
            first_broken_at=broken_at,
            result={'breaks': results}
        )

        return check

    @staticmethod
    def get_user_activity(user, from_date=None, to_date=None):
        queryset = AuditLog.objects.filter(user=user)

        if from_date:
            queryset = queryset.filter(created_at__gte=from_date)
        if to_date:
            queryset = queryset.filter(created_at__lte=to_date)

        return queryset.order_by('-created_at')

    @staticmethod
    def get_events_by_type(event_type: str, limit: int = 100):
        return AuditLog.objects.filter(
            event_type=event_type
        ).order_by('-created_at')[:limit]