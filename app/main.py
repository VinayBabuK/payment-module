from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import logging

from app.api.v1 import api_router
from app.core.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Payment Module API...")
    yield
    logger.info("Shutting down Payment Module API...")


app = FastAPI(
    title="Payment Module API",
    description=(
        "A robust payment processing backend built with FastAPI and PostgreSQL.\n\n"
        "## Features\n"
        "- **Idempotent** payment creation (replay-safe)\n"
        "- **Duplicate-order guard** (one successful payment per order)\n"
        "- **Strict status transitions** (PENDING → SUCCESS/FAILED → REFUNDED)\n"
        "- **Concurrency-safe** via DB-level partial unique index\n"
        "- **(Bonus)** Refund endpoint\n"
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "code": "INTERNAL_ERROR"},
    )


# Include routers
app.include_router(api_router)


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "service": "payment-module"}


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "Payment Module API",
        "docs": "/docs",
        "version": "1.0.0",
    }
