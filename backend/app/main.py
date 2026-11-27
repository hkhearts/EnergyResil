"""
AI-Powered Energy Supply Chain Resilience System
FastAPI Backend Entry Point
"""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
except ImportError:
    AsyncIOScheduler = None

IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))

from app.config import settings
from app.database import init_db
from app.services.digital_twin import digital_twin
from app.services.data_ingestion import (
    fetch_geopolitical_news,
    fetch_oil_prices,
    fetch_maritime_weather,
    generate_vessel_positions,
)
from app.services.ai_engine import analyze_news_with_ai, compute_corridor_risk_scores
from app.services.optimizer import optimize_procurement, SUPPLIER_PROFILES
from app.services.websocket_manager import ws_manager
from app.routers import auth, dashboard, corridors, suppliers, scenarios, alerts, prices, optimization

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler() if (AsyncIOScheduler and not IS_VERCEL) else None
_init_lock = asyncio.Lock()
_initialized = False


async def ensure_initialized():
    """Ensure DB, default users, and digital twin state are initialized once per process."""
    global _initialized
    if _initialized:
        return
    async with _init_lock:
        if _initialized:
            return
        await init_db()
        await seed_users()
        await refresh_digital_twin()
        _initialized = True


async def refresh_digital_twin():
    """Main data refresh cycle — runs on a schedule."""
    logger.info("🔄 Refreshing Digital Twin data...")
    try:
        # 1. Fetch raw data in parallel
        news, prices_data, weather = await asyncio.gather(
            fetch_geopolitical_news(limit=15),
            fetch_oil_prices(),
            fetch_maritime_weather(),
        )
        
        # 2. Update basic state
        digital_twin.update_prices(prices_data)
        digital_twin.update_weather(weather)
        digital_twin.update_vessels(generate_vessel_positions(15))
        
        # 3. AI analysis of news
        analyzed_events = await analyze_news_with_ai(news)
        digital_twin.add_alerts(analyzed_events)
        
        # 4. Compute corridor risk scores
        base_scores = {
            "SH": 45, "BAB": 55, "RS": 50,
            "SC": 20, "CGH": 15, "MED": 25,
            "WAFR": 30, "BRS": 60,
        }
        risk_scores = await compute_corridor_risk_scores(analyzed_events, weather, base_scores)
        digital_twin.update_corridor_risks(risk_scores)
        
        # 5. Run procurement optimization
        corridor_risks_for_opt = {
            code: {"overall_score": data.get("overall_score", 0)}
            for code, data in risk_scores.items()
        }
        procurement = optimize_procurement(corridor_risks=corridor_risks_for_opt)
        digital_twin.procurement_recommendation = procurement
        
        # 6. Update timestamp
        digital_twin.last_updated = datetime.now(timezone.utc)
        
        # 7. Broadcast to WebSocket clients
        snapshot = digital_twin.get_snapshot()
        await ws_manager.broadcast({"type": "UPDATE", "data": snapshot})
        
        logger.info(f"✅ Digital Twin refreshed. Health score: {snapshot['health_score']:.1f}")
    except Exception as e:
        logger.error(f"❌ Digital Twin refresh failed: {e}", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    logger.info("🚀 Starting Energy Supply Chain Resilience System...")
    await ensure_initialized()
    logger.info("✅ Database, users, and Digital Twin initialized")

    if scheduler is not None:
        scheduler.add_job(
            refresh_digital_twin,
            "interval",
            minutes=5,
            id="digital_twin_refresh",
        )
        scheduler.start()
        logger.info("✅ Scheduler started (5-minute refresh interval)")

    yield

    if scheduler is not None and scheduler.running:
        scheduler.shutdown()
    logger.info("👋 Server shutting down")


async def seed_users():
    """Create default admin and viewer users if they don't exist."""
    from app.database import AsyncSessionLocal
    from app.models.user import User
    from app.services.auth import get_password_hash
    from sqlalchemy import select
    
    default_users = [
        {
            "username": "admin",
            "email": "admin@energyresil.gov.in",
            "password": "Admin@123",
            "full_name": "System Administrator",
            "role": "admin",
            "department": "Ministry of Petroleum",
        },
        {
            "username": "analyst",
            "email": "analyst@energyresil.gov.in",
            "password": "Analyst@123",
            "full_name": "Energy Analyst",
            "role": "analyst",
            "department": "Risk Intelligence Unit",
        },
        {
            "username": "viewer",
            "email": "viewer@energyresil.gov.in",
            "password": "Viewer@123",
            "full_name": "Dashboard Viewer",
            "role": "viewer",
            "department": "Operations",
        },
    ]
    
    async with AsyncSessionLocal() as db:
        for u in default_users:
            result = await db.execute(select(User).where(User.username == u["username"]))
            if not result.scalar_one_or_none():
                user = User(
                    username=u["username"],
                    email=u["email"],
                    hashed_password=get_password_hash(u["password"]),
                    full_name=u["full_name"],
                    role=u["role"],
                    department=u["department"],
                )
                db.add(user)
        await db.commit()
    logger.info("✅ Default users seeded (admin/Admin@123, analyst/Analyst@123, viewer/Viewer@123)")


# ─── App Instance ──────────────────────────────────────────────────────────────

app = FastAPI(
    title="AI Energy Supply Chain Resilience System",
    description="Real-time AI-powered monitoring and optimization for India's crude oil supply chain",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def serverless_lazy_init(request: Request, call_next):
    await ensure_initialized()
    return await call_next(request)

# Routers
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(corridors.router)
app.include_router(suppliers.router)
app.include_router(scenarios.router)
app.include_router(alerts.router)
app.include_router(prices.router)
app.include_router(optimization.router)


# ─── WebSocket Endpoint ────────────────────────────────────────────────────────

@app.websocket("/ws/live")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket for live Digital Twin updates."""
    await ws_manager.connect(websocket)
    try:
        # Send current snapshot immediately on connect
        snapshot = digital_twin.get_snapshot()
        await ws_manager.send_to(websocket, {"type": "INITIAL", "data": snapshot})
        
        # Keep alive — listen for messages
        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                if data == "ping":
                    await ws_manager.send_to(websocket, {"type": "pong"})
            except asyncio.TimeoutError:
                await ws_manager.send_to(websocket, {"type": "heartbeat", "ts": datetime.now(timezone.utc).isoformat()})
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)


# ─── Health Check ──────────────────────────────────────────────────────────────

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "AI Energy Supply Chain Resilience System",
        "version": "1.0.0",
        "gemini_enabled": bool(settings.GEMINI_API_KEY),
        "news_api_enabled": bool(settings.NEWS_API_KEY),
        "weather_api_enabled": bool(settings.OPENWEATHER_API_KEY),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/")
async def root():
    return JSONResponse({
        "message": "🛢️ AI Energy Supply Chain Resilience System API",
        "docs": "/docs",
        "health": "/health",
        "websocket": "/ws/live",
    })
