from django.urls import path
from .views import (
    EventListCreateView,
    EventDetailView,
    LiveEventsView,
    PlaceBetView,
    PlaceComboBetView,
    MyBetsView,
    BetDetailView,
    CashoutView,
    EventSettleView,
    CashoutCalculateView,
    ValidateSelectionView
)

urlpatterns = [
    path('events/', EventListCreateView.as_view(), name='event-list'),
    path('events/<uuid:pk>/', EventDetailView.as_view(), name='event-detail'),
    path('events/live/', LiveEventsView.as_view(), name='live-events'),
    path('events/<uuid:pk>/settle/', EventSettleView.as_view(), name='event-settle'),

    path('validate-selection/', ValidateSelectionView.as_view(), name='validate-selection'),

    path('bets/place/', PlaceBetView.as_view(), name='place-bet'),
    path('bets/combo/', PlaceComboBetView.as_view(), name='place-combo'),
    path('bets/my/', MyBetsView.as_view(), name='my-bets'),
    path('bets/<uuid:pk>/', BetDetailView.as_view(), name='bet-detail'),
    path('bets/<uuid:pk>/cashout/', CashoutView.as_view(), name='cashout'),
    path('bets/<uuid:pk>/cashout-amount/', CashoutCalculateView.as_view(), name='cashout-amount'),
]