
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="HeatHarvest API",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {
        "message": "Welcome to HeatHarvest API"
    }


@app.get("/health")
def health():
    return {
        "status": "ok"
    }


@app.get("/facilities")
def get_facilities():
    return {
        "facilities": []
    }
