from rest_framework import serializers
from .models import AuditLog, AuditIntegrityCheck


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = [
            'id', 'event_type', 'user', 'entity_type', 'entity_id',
            'payload', 'previous_hash', 'hash', 'ip_address',
            'user_agent', 'created_at'
        ]
        read_only_fields = ['id', 'previous_hash', 'hash', 'created_at']


class AuditIntegrityCheckSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditIntegrityCheck
        fields = [
            'id', 'checked_at', 'total_entries', 'valid_entries',
            'broken_chain', 'first_broken_at', 'result'
        ]
        read_only_fields = fields