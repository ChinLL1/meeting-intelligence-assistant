from fastapi import FastAPI

app = FastAPI(
    title="Knowledge Assistant Service",
    description="Knowledge Assistant Service for the Meeting Intelligence Assistant",
    version="1.0.0"
)


@app.get("/")
def root():
    return {
        "message": "Knowledge Assistant Service is running"
    }