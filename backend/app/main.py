# backend/app/main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db import Base, engine
from app.routers import echeqs, health, imports, logs, reconciliation, reports


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables on startup."""
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="OdooBridge ERP & Reconciliation API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(imports.router)
app.include_router(reconciliation.router)
app.include_router(echeqs.router)
app.include_router(reports.router)
app.include_router(logs.router)
