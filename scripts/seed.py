import os
import sys
import django
from decimal import Decimal
from datetime import datetime, timedelta

sys.path.insert(0, '/app')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.dev')
django.setup()

from apps.betting.models import Team, Event, Market, Selection, SportType, EventStatus, MarketType
from apps.users.models import User, AccountStatus
from apps.wallet.models import LedgerEntry, Account


def create_teams():
    teams = [
        Team(name='Argentina', short_name='ARG', sport=SportType.FOOTBALL, country='Argentina'),
        Team(name='Brasil', short_name='BRA', sport=SportType.FOOTBALL, country='Brasil'),
        Team(name='Francia', short_name='FRA', sport=SportType.FOOTBALL, country='Francia'),
        Team(name='Alemania', short_name='GER', sport=SportType.FOOTBALL, country='Alemania'),
        Team(name='España', short_name='ESP', sport=SportType.FOOTBALL, country='España'),
        Team(name='Inglaterra', short_name='ENG', sport=SportType.FOOTBALL, country='Inglaterra'),
        Team(name='Portugal', short_name='POR', sport=SportType.FOOTBALL, country='Portugal'),
        Team(name='Países Bajos', short_name='NED', sport=SportType.FOOTBALL, country='Países Bajos'),
        Team(name='Italia', short_name='ITA', sport=SportType.FOOTBALL, country='Italia'),
        Team(name='Uruguay', short_name='URU', sport=SportType.FOOTBALL, country='Uruguay'),
    ]
    Team.objects.bulk_create(teams, ignore_conflicts=True)
    print(f"Created {len(teams)} teams")
    return Team.objects.all()


def create_events(teams):
    events = [
        {
            'home_team': teams[0],  # Argentina
            'away_team': teams[1],  # Brasil
            'sport': SportType.FOOTBALL,
            'status': EventStatus.SCHEDULED,
            'scheduled_start': datetime.now() + timedelta(days=2),
        },
        {
            'home_team': teams[2],  # Francia
            'away_team': teams[3],  # Alemania
            'sport': SportType.FOOTBALL,
            'status': EventStatus.SCHEDULED,
            'scheduled_start': datetime.now() + timedelta(days=3),
        },
        {
            'home_team': teams[4],  # España
            'away_team': teams[5],  # Inglaterra
            'sport': SportType.FOOTBALL,
            'status': EventStatus.SCHEDULED,
            'scheduled_start': datetime.now() + timedelta(days=1),
        },
        {
            'home_team': teams[6],  # Portugal
            'away_team': teams[7],  # Países Bajos
            'sport': SportType.FOOTBALL,
            'status': EventStatus.LIVE,
            'scheduled_start': datetime.now() - timedelta(hours=1),
        },
        {
            'home_team': teams[8],  # Italia
            'away_team': teams[9],  # Uruguay
            'sport': SportType.FOOTBALL,
            'status': EventStatus.SCHEDULED,
            'scheduled_start': datetime.now() + timedelta(days=5),
        },
    ]

    created_events = []
    for e in events:
        event, created = Event.objects.get_or_create(
            home_team=e['home_team'],
            away_team=e['away_team'],
            defaults=e
        )
        created_events.append(event)
        if created:
            print(f"Created event: {event}")

    return created_events


def create_markets(events):
    for event in events:
        if event.status == EventStatus.FINISHED:
            continue

        market, created = Market.objects.get_or_create(
            event=event,
            market_type=MarketType.WIN_1X2,
            defaults={'is_active': True}
        )
        if created:
            selections = [
                Selection(
                    market=market,
                    name=f"Gana {event.home_team.short_name}",
                    odds=Decimal('1.85'),
                    is_active=True
                ),
                Selection(
                    market=market,
                    name='Empate',
                    odds=Decimal('3.25'),
                    is_active=True
                ),
                Selection(
                    market=market,
                    name=f"Gana {event.away_team.short_name}",
                    odds=Decimal('2.10'),
                    is_active=True
                ),
            ]
            Selection.objects.bulk_create(selections)
            print(f"Created 1X2 market for {event}")


def create_test_user():
    user, created = User.objects.get_or_create(
        email='test@fairbet.com',
        defaults={
            'username': 'testuser',
            'first_name': 'Test',
            'last_name': 'User',
            'birth_date': datetime(1995, 1, 1).date(),
            'account_status': AccountStatus.VERIFIED,
            'is_staff': False,
        }
    )
    if created:
        user.set_password('testpass123')
        user.save()
        print(f"Created test user: {user.email}")

        from apps.users.services import KYCService
        KYCService.verify_user(user, '12345678', datetime(1995, 1, 1).date())

        from apps.wallet.services import WalletService
        import uuid
        WalletService.deposit(user, Decimal('5000'), uuid.uuid4(), 'Initial balance')
        print(f"Added 5000 fichas to test user")
    else:
        print(f"Test user already exists: {user.email}")
        from apps.wallet.services import WalletService
        from apps.wallet.models import LedgerEntry
        balance = WalletService.calculate_balance(user)
        if balance == 0:
            import uuid
            WalletService.deposit(user, Decimal('5000'), uuid.uuid4(), 'Initial balance')
            print(f"Added 5000 fichas to existing user")

    return user


def run_seed():
    print("Starting seed...")
    teams = create_teams()
    events = create_events(teams)
    create_markets(events)
    create_test_user()
    print("Seed completed!")


if __name__ == '__main__':
    run_seed()