import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from secrets import compare_digest
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import APIKeyHeader
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import Column, Float, Integer, MetaData, String, Table, create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

ROOT = Path(__file__).resolve().parent
metadata = MetaData()
readings = Table(
    "readings",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("time_utc", String(40), nullable=False),
    Column("temperature_c", Float, nullable=False),
    Column("simulated", Integer, nullable=False, index=True),
)
Source = Literal["all", "real", "simulated"]
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


class ReadingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    temperature_c: Annotated[float, Field(strict=True, ge=-55, le=125, allow_inf_nan=False)]
    simulated: StrictBool = False


class ReadingOut(ReadingIn):
    id: int
    time_utc: datetime


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_url = os.getenv("DATABASE_URL")
    app.state.device_api_key = os.getenv("DEVICE_API_KEY", "")
    app.state.allow_simulated = os.getenv("ALLOW_SIMULATED") == "1"
    if os.getenv("RENDER") and (not database_url or not app.state.device_api_key):
        raise RuntimeError("Configure DATABASE_URL e DEVICE_API_KEY no Render.")

    if database_url:
        url = make_url(database_url)
        if url.drivername in {"postgres", "postgresql"}:
            url = url.set(drivername="postgresql+psycopg")
    else:
        db_path = Path(os.getenv("DATABASE_PATH", str(ROOT / "thermosense.db")))
        db_path.parent.mkdir(parents=True, exist_ok=True)
        url = make_url("sqlite:///").set(database=str(db_path))

    if os.getenv("RENDER") and url.get_backend_name() != "postgresql":
        raise RuntimeError("Use PostgreSQL no Render.")
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
    try:
        metadata.create_all(engine)
        app.state.engine = engine
        yield
    finally:
        engine.dispose()


app = FastAPI(title="ThermoSense IC", version="2.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, exc: RequestValidationError):
    details = [
        {field: error[field] for field in ("loc", "msg", "type")}
        for error in exc.errors()
    ]
    return JSONResponse({"detail": details}, status_code=422)


def authorize_device(request: Request, key: Annotated[str | None, Security(api_key_header)]):
    configured_key = request.app.state.device_api_key
    if not configured_key:
        raise HTTPException(503, "Envio desativado. Configure DEVICE_API_KEY.")
    if not key or not compare_digest(key.encode("utf-8"), configured_key.encode("utf-8")):
        raise HTTPException(401, "Chave do dispositivo inválida.")


def format_reading(row) -> ReadingOut:
    return ReadingOut(
        id=row.id,
        temperature_c=row.temperature_c,
        time_utc=row.time_utc,
        simulated=bool(row.simulated),
    )


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/health")
def health(request: Request):
    try:
        with request.app.state.engine.connect() as connection:
            connection.execute(select(readings.c.id).limit(1))
    except SQLAlchemyError:
        raise HTTPException(503, "Banco de dados indisponível.") from None
    return {"status": "online"}


@app.get("/api/status")
def status(request: Request):
    query = select(readings.c.simulated, func.count()).group_by(readings.c.simulated)
    with request.app.state.engine.connect() as connection:
        counts = dict(connection.execute(query).all())
    return {
        "project": "ThermoSense IC",
        "status": "online",
        "readings": sum(counts.values()),
        "real": counts.get(0, 0),
        "simulated": counts.get(1, 0),
    }


@app.get("/api/readings", response_model=list[ReadingOut])
def history(request: Request, source: Source = "all", limit: int = Query(120, ge=1, le=1000)):
    query = select(readings).order_by(readings.c.id.desc()).limit(limit)
    if source != "all":
        query = query.where(readings.c.simulated == int(source == "simulated"))
    with request.app.state.engine.connect() as connection:
        rows = connection.execute(query).all()
    return [format_reading(row) for row in reversed(rows)]


@app.post("/api/readings", response_model=ReadingOut, status_code=201, dependencies=[Depends(authorize_device)])
def add_reading(reading: ReadingIn, request: Request):
    if reading.simulated and not request.app.state.allow_simulated:
        raise HTTPException(403, "Envio de simulações desativado.")
    received_at = datetime.now(timezone.utc)
    with request.app.state.engine.begin() as connection:
        result = connection.execute(
            readings.insert().values(
                temperature_c=reading.temperature_c,
                simulated=int(reading.simulated),
                time_utc=received_at.isoformat(),
            )
        )
        reading_id = result.inserted_primary_key[0]
    return ReadingOut(id=reading_id, time_utc=received_at, **reading.model_dump())
