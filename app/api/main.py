# app/api/main.py
from fastapi import FastAPI
from app.api.router import router

app = FastAPI(
    title="Automated FNOL Claims Triage API",
    description="FDE Client Integration Project 1",
    version="1.0.0"
)

app.include_router(router)

@app.get("/health", tags=["System"])
def health_check():
    return {"status": "healthy", "service": "FNOL Gateway"}