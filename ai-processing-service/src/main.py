from fastapi import FastAPI

app = FastAPI(
    title="AI Processing Service",
    description="AI Processing Service for the Meeting Intelligence Assistant",
    version="1.0.0"
)

@app.get("/")
def root():
    return {
        "message": "AI Processing Service is running"
    }