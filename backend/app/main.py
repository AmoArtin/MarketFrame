import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api import router
from .config import settings
from .db import DB
from .recorder import Recorder

logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(os.path.dirname(os.path.abspath(settings.db_path)), exist_ok=True)
    db = DB(settings.db_path)
    await db.open(Path(__file__).with_name("schema.sql").read_text())
    app.state.pool = db
    app.state.rec = Recorder(db)
    await app.state.rec.start()
    yield
    await app.state.rec.stop()
    await db.close()


app = FastAPI(title="MarketFrame", lifespan=lifespan)
app.include_router(router)

dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
