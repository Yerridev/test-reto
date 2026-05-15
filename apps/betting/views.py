from rest_framework import status, generics
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from decimal import Decimal

from .serializers import (
    EventSerializer,
    EventListSerializer,
    PlaceBetSerializer,
    BetSerializer,
    CashoutSerializer,
    EventSettleSerializer,
    CreateEventSerializer,
    ComboBetSerializer,
    PlaceComboBetSerializer,
    ValidateSelectionSerializer
)
from .services import BettingService
from .models import Event, Bet, ComboBet
from apps.core.exceptions import OddsChangedError


class ValidateSelectionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ValidateSelectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        event_id = serializer.validated_data['event_id']
        selection_id = serializer.validated_data['selection_id']
        presented_odds = serializer.validated_data.get('presented_odds')

        validation = BettingService.validate_selection_odds(
            event_id, selection_id, presented_odds
        )

        response_data = {
            'selection_id': str(selection_id),
            'current_odds': float(validation['current_odds']),
            'odds_changed': validation['odds_changed'],
            'market_suspended': validation['market_suspended'],
            'event_status': validation['event_status']
        }

        if validation['odds_changed']:
            response_data['warning'] = 'La cuota ha cambiado. Por favor reconfirma tu apuesta.'

        return Response(response_data)


class EventListCreateView(generics.ListCreateAPIView):
    queryset = Event.objects.all()

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return CreateEventSerializer
        return EventListSerializer

    def get_permissions(self):
        if self.request.method == 'GET':
            return [AllowAny()]
        return [IsAuthenticated()]


class EventDetailView(generics.RetrieveAPIView):
    queryset = Event.objects.all()
    serializer_class = EventSerializer
    permission_classes = [AllowAny]


class LiveEventsView(generics.ListAPIView):
    queryset = Event.objects.filter(status='en_vivo')
    serializer_class = EventListSerializer
    permission_classes = [AllowAny]


class PlaceBetView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PlaceBetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        bet = BettingService.place_simple_bet(
            user=request.user,
            event_id=serializer.validated_data['event_id'],
            selection_id=serializer.validated_data['selection_id'],
            amount=serializer.validated_data['stake'],
            idempotency_key=serializer.validated_data.get('idempotency_key')
        )

        return Response(BetSerializer(bet).data, status=status.HTTP_201_CREATED)


class PlaceComboBetView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PlaceComboBetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        combo = BettingService.place_combo_bet(
            user=request.user,
            selections=serializer.validated_data['selections'],
            amount=serializer.validated_data['stake'],
            idempotency_key=serializer.validated_data.get('idempotency_key')
        )

        return Response(ComboBetSerializer(combo).data, status=status.HTTP_201_CREATED)


class MyBetsView(generics.ListAPIView):
    serializer_class = BetSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Bet.objects.filter(user=self.request.user).select_related(
            'event', 'event__home_team', 'event__away_team', 'selection'
        )


class BetDetailView(generics.RetrieveAPIView):
    serializer_class = BetSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Bet.objects.filter(user=self.request.user)


class CashoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CashoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        bet = Bet.objects.filter(
            pk=serializer.validated_data['bet_id'],
            user=request.user
        ).first()

        if not bet:
            return Response({'detail': 'Apuesta no encontrada'}, status=status.HTTP_404_NOT_FOUND)

        result = BettingService.process_cashout(bet)
        return Response(result)


class EventSettleView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        serializer = EventSettleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        results = {
            s['selection_id']: s['result']
            for s in serializer.validated_data['selections']
        }

        result = BettingService.settle_event(
            event_id=pk,
            home_score=serializer.validated_data['home_score'],
            away_score=serializer.validated_data['away_score'],
            results=results
        )

        return Response(result)


class CashoutCalculateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        bet = Bet.objects.filter(pk=pk, user=request.user).first()
        if not bet:
            return Response({'detail': 'Apuesta no encontrada'}, status=status.HTTP_404_NOT_FOUND)

        cashout_amount = BettingService.calculate_cashout(bet)
        return Response({
            'bet_id': str(bet.id),
            'cashout_amount': float(cashout_amount),
            'potential_payout': float(bet.potential_payout),
            'original_stake': float(bet.stake)
        })