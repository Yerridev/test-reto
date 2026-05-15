from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from rest_framework.response import Response

from .models import AuditLog, AuditIntegrityCheck
from .serializers import AuditLogSerializer, AuditIntegrityCheckSerializer
from .services import AuditService


class AuditLogListView(generics.ListAPIView):
    queryset = AuditLog.objects.all()
    serializer_class = AuditLogSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = AuditLog.objects.all()

        event_type = self.request.query_params.get('event_type')
        if event_type:
            queryset = queryset.filter(event_type=event_type)

        user_id = self.request.query_params.get('user_id')
        if user_id:
            queryset = queryset.filter(user_id=user_id)

        from_date = self.request.query_params.get('from_date')
        to_date = self.request.query_params.get('to_date')
        if from_date:
            queryset = queryset.filter(created_at__gte=from_date)
        if to_date:
            queryset = queryset.filter(created_at__lte=to_date)

        return queryset[:1000]


class UserAuditView(generics.ListAPIView):
    serializer_class = AuditLogSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user_id = self.kwargs['user_id']
        return AuditLog.objects.filter(user_id=user_id).order_by('-created_at')[:100]


class AuditIntegrityCheckView(generics.CreateAPIView):
    serializer_class = AuditIntegrityCheckSerializer
    permission_classes = [IsAdminUser]

    def create(self, request, *args, **kwargs):
        check = AuditService.verify_integrity()
        serializer = self.get_serializer(check)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class AuditIntegrityStatusView(generics.RetrieveAPIView):
    serializer_class = AuditIntegrityCheckSerializer
    permission_classes = [IsAdminUser]
    queryset = AuditIntegrityCheck.objects.all()

    def get_object(self):
        return AuditIntegrityCheck.objects.order_by('-checked_at').first()