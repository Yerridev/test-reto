import json
import logging
from channels.generic.websocket import AsyncWebsocketConsumer, WebsocketConsumer
from channels.db import database_sync_to_async
from asgiref.sync import sync_to_async

logger = logging.getLogger(__name__)


class OddsConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.event_id = self.scope['url_route']['kwargs'].get('event_id')
        self.room_group_name = f'odds_{self.event_id}'

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        await self.accept()
        logger.info(f"WebSocket connected: event_id={self.event_id}, channel={self.channel_name}")

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )
        logger.info(f"WebSocket disconnected: event_id={self.event_id}")

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
            action = data.get('action')

            if action == 'ping':
                await self.send(text_data=json.dumps({'type': 'pong'}))
            elif action == 'subscribe_odds':
                await self.send(text_data=json.dumps({
                    'type': 'subscribed',
                    'event_id': self.event_id
                }))
        except json.JSONDecodeError:
            await self.send(text_data=json.dumps({'error': 'Invalid JSON'}))

    async def send_odds_update(self, event):
        await self.send(text_data=json.dumps(event['message']))


class LiveEventsConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.room_group_name = 'live_events'

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        await self.accept()
        logger.info("WebSocket connected to live events")

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )
        logger.info("WebSocket disconnected from live events")

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
            action = data.get('action')

            if action == 'ping':
                await self.send(text_data=json.dumps({'type': 'pong'}))
        except json.JSONDecodeError:
            pass

    async def send_event_update(self, event):
        await self.send(text_data=json.dumps(event['message']))


class AuthenticatedOddsConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope.get('user')

        if not self.user or not self.user.is_authenticated:
            await self.close()
            return

        self.event_id = self.scope['url_route']['kwargs'].get('event_id')
        self.room_group_name = f'user_odds_{self.user.id}'

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )

        await self.accept()
        logger.info(f"Authenticated WebSocket connected: user={self.user.id}, event={self.event_id}")

    async def disconnect(self, close_code):
        if hasattr(self, 'room_group_name'):
            await self.channel_layer.group_discard(
                self.room_group_name,
                self.channel_name
            )

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
            logger.debug(f"Received: {data}")
        except json.JSONDecodeError:
            pass

    async def send_odds_update(self, event):
        await self.send(text_data=json.dumps(event['message']))

    async def send_bet_update(self, event):
        await self.send(text_data=json.dumps(event['message']))