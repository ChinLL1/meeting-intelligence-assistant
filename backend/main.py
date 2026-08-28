from fastapi import FastAPI

app = FastAPI(
    title="Meeting Intelligence Assistant API",
    description="Backend API for the Meeting Intelligence Assistant",
    version="1.0.0"
)


@app.get("/")
def root():
    return {
        "message": "Meeting Intelligence Assistant API is running"
    }