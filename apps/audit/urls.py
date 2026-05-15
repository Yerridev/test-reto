from django.urls import path
from .views import AuditLogListView, UserAuditView, AuditIntegrityCheckView, AuditIntegrityStatusView

urlpatterns = [
    path('logs/', AuditLogListView.as_view(), name='audit-logs'),
    path('logs/user/<uuid:user_id>/', UserAuditView.as_view(), name='user-audit'),
    path('integrity/check/', AuditIntegrityCheckView.as_view(), name='audit-integrity-check'),
    path('integrity/status/', AuditIntegrityStatusView.as_view(), name='audit-integrity-status'),
]