from collections.abc import Awaitable, Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute

from app.models.scenario import ScenarioRequest, ScenarioResult
from app.services.scenario import simulate_energy_scenario


class ScenarioRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError as exc:
                # Invalid inputs can contain NaN or Infinity, which JSON cannot echo.
                errors = [
                    {key: error[key] for key in ("loc", "msg", "type")}
                    for error in exc.errors()
                ]
                return JSONResponse(status_code=422, content={"detail": errors})

        return handle


router = APIRouter(route_class=ScenarioRoute)


@router.post("/scenarios", response_model=ScenarioResult)
def create_scenario(scenario: ScenarioRequest) -> ScenarioResult:
    try:
        return simulate_energy_scenario(scenario)
    except OverflowError as exc:
        raise HTTPException(
            status_code=422,
            detail=[{"loc": ["body"], "msg": str(exc), "type": "value_error"}],
        ) from exc
