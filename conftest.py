import pytest
import os
import sys
from decimal import Decimal
from datetime import date, timedelta

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.dev')

import django
django.setup()

from django.test.utils import get_runner
from django.conf import settings


@pytest.fixture(scope='session')
def django_db_setup():
    settings.DATABASES['default'] = {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }


@pytest.fixture
def user(db):
    from apps.users.models import User, AccountStatus
    user = User.objects.create_user(
        username='testuser',
        email='test@example.com',
        password='testpass123',
        birth_date=date.today() - timedelta(days=365*20),
        account_status=AccountStatus.VERIFIED
    )
    return user


@pytest.fixture
def verified_user(db):
    from apps.users.models import User, AccountStatus
    user = User.objects.create_user(
        username='verified',
        email='verified@example.com',
        password='testpass123',
        birth_date=date.today() - timedelta(days=365*20),
        account_status=AccountStatus.VERIFIED,
        dni='12345678',
        kyc_verified_at=django.utils.timezone.now()
    )
    return user


@pytest.fixture
def unverified_user(db):
    from apps.users.models import User, AccountStatus
    user = User.objects.create_user(
        username='unverified',
        email='unverified@example.com',
        password='testpass123',
        birth_date=date.today() - timedelta(days=365*20),
        account_status=AccountStatus.PENDING_VERIFICATION
    )
    return user


@pytest.fixture
def team_a(db):
    from apps.betting.models import Team, SportType
    return Team.objects.create(
        name='Team A',
        short_name='TA',
        sport=SportType.FOOTBALL,
        country='Test'
    )


@pytest.fixture
def team_b(db):
    from apps.betting.models import Team, SportType
    return Team.objects.create(
        name='Team B',
        short_name='TB',
        sport=SportType.FOOTBALL,
        country='Test'
    )


@pytest.fixture
def event(db, team_a, team_b):
    from apps.betting.models import Event, EventStatus
    from django.utils import timezone
    return Event.objects.create(
        home_team=team_a,
        away_team=team_b,
        sport='football',
        status=EventStatus.SCHEDULED,
        scheduled_start=timezone.now() + timedelta(days=1)
    )


@pytest.fixture
def market(db, event):
    from apps.betting.models import Market, MarketType
    return Market.objects.create(
        event=event,
        market_type=MarketType.WIN_1X2,
        is_active=True
    )


@pytest.fixture
def selection(db, market):
    from apps.betting.models import Selection
    return Selection.objects.create(
        market=market,
        name='Gana Team A',
        odds=Decimal('2.50'),
        is_active=True
    )


@pytest.fixture
def funded_user(db, verified_user):
    from apps.wallet.services import WalletService
    import uuid
    WalletService.deposit(verified_user, Decimal('1000'), uuid.uuid4(), 'Initial balance')
    return verified_user