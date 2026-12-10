from fastapi import FastAPI

app = FastAPI(
    title="Feature Flag Service",
    description="Feature Flag Service with percentage rollouts and targeting rules",
    version="1.0",
)


@app.get("/health", tags=["ops"])
def health() -> dict[str, str]:
    return {"status": "ok"}
