from fastapi import FastAPI, HTTPException, Request, Body
from fastapi.responses import JSONResponse
from datetime import datetime, timezone

from .schemas import PipelineRequest, PipelineResponse
from core.services import execute_pipeline

app = FastAPI(
    title="Wireframe Planner API",
    version="1.0.0",
    description=(
        "LLM-powered wireframe generator. "
        "Submit formal requirements and receive validated WireframeSpecs + SVG diagrams."
    ),
)

responses = {
    200: {"description": "Successful operation"}
}

#########################
# Exception Handling
#########################

@app.exception_handler(HTTPException)
def http_error_handler(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={
        "error_code": "HTTP_ERROR",
        "message": str(exc.detail),
        "method": request.method,
        "path": str(request.url.path),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


#########################
# API Endpoints
#########################

@app.get("/health")
def health():
    """Health check for Docker / load balancers."""
    return {"status": "ok"}


@app.post("/wireframes", response_model=PipelineResponse)
def create_wireframe(req: PipelineRequest):
    """
    Execute the full WirePlanner pipeline.

    Accepts a list of formal requirements as JSON and returns
    a summary with the run_id. Use GET /wireframes/{run_id}
    to retrieve the full results.
    """

    # --- Run the pipeline ---
    artifacts = execute_pipeline(req)
    
    return PipelineResponse(
        run_id=artifacts["run_id"],
        n_wireframes=artifacts["n_wireframes"],
        n_diagrams=artifacts["n_diagrams"],
        errors_total=artifacts["errors_total"],
        output_dir=artifacts["output_dir"]
    )
    
