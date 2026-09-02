from fastapi import FastAPI
from src.routes import router as processing_router

app = FastAPI(
    title="AI Processing Service",
    description="AI Processing Service for the Meeting Intelligence Assistant",
    version="1.0.0"
)

app.include_router(processing_router)

@app.get("/")
def root():
    return {
        "message": "AI Processing Service is running"
    }
