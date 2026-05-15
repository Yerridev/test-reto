from django.urls import path
from .views import (
    RegisterView,
    LoginView,
    MeView,
    KYCVerifyView,
    SelfExclusionView,
    DepositLimitView
)

urlpatterns = [
    path('register/', RegisterView.as_view(), name='register'),
    path('login/', LoginView.as_view(), name='login'),
    path('me/', MeView.as_view(), name='me'),
    path('kyc/verify/', KYCVerifyView.as_view(), name='kyc-verify'),
    path('self-exclusion/', SelfExclusionView.as_view(), name='self-exclusion'),
    path('deposit-limits/', DepositLimitView.as_view(), name='deposit-limits'),
]