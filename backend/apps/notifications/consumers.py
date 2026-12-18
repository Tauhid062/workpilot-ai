"""Live notifications over a websocket.

The client opens /ws/notifications/?ticket=<one-use ticket from
POST .../notifications/socket-ticket/>. The ticket is used up on the first
try, names one person in one workspace, and the membership is checked again
here. The socket only receives; it accepts no commands."""
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.core.cache import cache

from .services import group_name


def _take_ticket(ticket: str):
    if not ticket or len(ticket) > 100:
        return None
    key = f"wsticket:{ticket}"
    data = cache.get(key)
    cache.delete(key)
    return data


@database_sync_to_async
def _check(data):
    from apps.organizations.models import OrganizationMembership

    return OrganizationMembership.objects.filter(
        user_id=data["user"], organization_id=data["org"], status=OrganizationMembership.Status.ACTIVE, user__is_active=True
    ).exists()


class NotificationConsumer(AsyncJsonWebsocketConsumer):
    group = None

    async def connect(self):
        query = parse_qs(self.scope.get("query_string", b"").decode())
        data = await database_sync_to_async(_take_ticket)((query.get("ticket") or [""])[0])
        if not data or not await _check(data):
            await self.close(code=4401)
            return
        self.group = group_name(data["user"], data["org"])
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        await self.send_json({"type": "ready"})

    async def disconnect(self, code):
        if self.group:
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def receive_json(self, content, **kwargs):
        # Receive-only socket. Anything sent is ignored.
        return

    async def notify_message(self, event):
        await self.send_json({k: event[k] for k in ("id", "kind", "title", "body", "link")} | {"type": "notification"})
