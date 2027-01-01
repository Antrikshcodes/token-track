from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from tokentrack.database import database_ready

app = FastAPI(title="TokenTrack API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str | bool]:
    ready = database_ready()
    return {"status": "ok" if ready else "degraded", "database_ready": ready}
