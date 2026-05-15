from django.urls import re_path
from .consumers import OddsConsumer, LiveEventsConsumer, AuthenticatedOddsConsumer

websocket_urlpatterns = [
    re_path(r'ws/odds/(?P<event_id>[^/]+)/$', OddsConsumer.as_asgi()),
    re_path(r'ws/live/$', LiveEventsConsumer.as_asgi()),
    re_path(r'ws/auth/odds/(?P<event_id>[^/]+)/$', AuthenticatedOddsConsumer.as_asgi()),
]