from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.actions import router as actions_router
from app.api.actions import start_evening_verifier
from app.api.combos import router as combos_router
from app.api.likely import router as likely_router
from app.api.model_lines import router as model_lines_router
from app.api.plan import ensure_tables as ensure_plan_tables
from app.api.plan import router as plan_router
from app.api.price_trial import router as price_trial_router
from app.api.real_odds import router as real_odds_router
from app.api.nba import router as nba_router
from app.api.predictions import router as predictions_router
from jobs.combo_update import ensure_tables as ensure_combo_tables


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_combo_tables()   # tablas de la combinada (apartado aparte)
    ensure_plan_tables()    # plan del día
    # Verificación automática antes de que se renueve la cuota (ver actions.py).
    stop = start_evening_verifier()
    yield
    stop.set()


app = FastAPI(title="Football Value Betting API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # frontend Vite
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(predictions_router)
app.include_router(actions_router)
app.include_router(nba_router)
app.include_router(combos_router)
app.include_router(likely_router)
app.include_router(real_odds_router)
app.include_router(price_trial_router)
app.include_router(model_lines_router)
app.include_router(plan_router)


@app.get("/health")
def health():
    return {"status": "ok"}
