from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from src.api.router import api_router
from src.config import settings
from src.web.router import web_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    yield
    # Shutdown
    from src.db.engine import async_engine
    from src.services.cache import close_redis

    await close_redis()
    await async_engine.dispose()


app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
    lifespan=lifespan,
)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Include routers
app.include_router(api_router)
app.include_router(web_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
