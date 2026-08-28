from fastapi import FastAPI

app = FastAPI(
    title="Backend API",
    description="Backend API for the Meeting Intelligence Assistant",
    version="1.0.0"
)


@app.get("/")
def root():
    return {
        "message": "Backend is running"
    }