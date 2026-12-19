import asyncio
import sqlite3


class DB:
    def __init__(self, path):
        self.path = path
        self.lock = asyncio.Lock()
        self.conn = None

    async def open(self, schema):
        def _open():
            c = sqlite3.connect(self.path, check_same_thread=False)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=NORMAL")
            c.execute("PRAGMA busy_timeout=5000")
            c.executescript(schema)
            c.commit()
            return c
        self.conn = await asyncio.to_thread(_open)

    async def _run(self, fn):
        async with self.lock:
            return await asyncio.to_thread(fn)

    async def fetch(self, sql, *a):
        return await self._run(lambda: [dict(r) for r in self.conn.execute(sql, a).fetchall()])

    async def fetchrow(self, sql, *a):
        def f():
            r = self.conn.execute(sql, a).fetchone()
            return None if r is None else dict(r)
        return await self._run(f)

    async def fetchval(self, sql, *a):
        def f():
            r = self.conn.execute(sql, a).fetchone()
            return None if r is None else r[0]
        return await self._run(f)

    async def execute(self, sql, *a):
        def f():
            cur = self.conn.execute(sql, a)
            self.conn.commit()
            return cur.lastrowid
        return await self._run(f)

    async def write_many(self, ops):
        def f():
            try:
                for sql, rows in ops:
                    self.conn.executemany(sql, rows)
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise
        await self._run(f)

    async def close(self):
        if self.conn:
            await self._run(self.conn.close)
