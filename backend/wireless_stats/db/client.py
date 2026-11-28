"""Thin async wrapper around python-thingsdb, scoped to the wireless collection."""

import asyncio

from thingsdb.client import Client

from wireless_stats.settings import settings


class ThingsDB:
    def __init__(self) -> None:
        self._client: Client | None = None
        self._lock = asyncio.Lock()

    @property
    def scope(self) -> str:
        return f"//{settings.thingsdb_collection}"

    async def client(self) -> Client:
        async with self._lock:
            if self._client is None or not self._client.is_connected():
                c = Client(auto_reconnect=True)
                await c.connect(settings.thingsdb_host, settings.thingsdb_port)
                await c.authenticate(settings.thingsdb_user, settings.thingsdb_password)
                c.set_default_scope(self.scope)
                self._client = c
            return self._client

    async def query(self, code: str, scope: str | None = None, **kwargs):
        c = await self.client()
        return await c.query(code, scope=scope or self.scope, **kwargs)

    async def run(self, procedure: str, *args):
        c = await self.client()
        return await c.run(procedure, *args, scope=self.scope)

    async def close(self) -> None:
        if self._client is not None:
            self._client.close()
            await self._client.wait_closed()
            self._client = None


db = ThingsDB()
