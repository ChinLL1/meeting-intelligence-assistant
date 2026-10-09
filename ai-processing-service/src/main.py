from fastapi import FastAPI
from src.routes import router as processing_router

app = FastAPI(
    title="AI Processing Service",
    description="AI Processing Service for the Meeting Intelligence Assistant",
)

# Register all AI Processing API routes to the FastAPI application.
# This makes endpoints such as /processing/summarize, ..., /processing/process, available to the Backend service.
app.include_router(processing_router)

@app.get("/")
def root():
    return {
        "message": "AI Processing Service is running"
    }
