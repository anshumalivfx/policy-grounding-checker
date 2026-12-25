"""Web interface for the same checker used by the CLI."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from checker import Result, check

ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples"
app = FastAPI(title="Policy grounding checker")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


class CheckRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    policy: str = Field(min_length=1, max_length=20000)
    answer: str = Field(min_length=1, max_length=5000)


class Report(BaseModel):
    summary: str
    claims: list[Result]


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/examples")
def examples():
    names = ["mixed", "supported", "unsupported", "contradicted", "uncertain", "off-topic"]
    return {
        "policy": (EXAMPLES / "policy.txt").read_text(encoding="utf-8").strip(),
        "answers": {
            name: (EXAMPLES / f"{name}.txt").read_text(encoding="utf-8").strip()
            for name in names
        },
    }


@app.post("/api/check")
def check_answer(request: CheckRequest) -> Report:
    try:
        summary, claims = check(request.policy, request.answer)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return Report(summary=summary, claims=claims)
