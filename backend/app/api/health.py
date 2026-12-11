from fastapi import APIRouter, Request, Response

from app.db.session import engine
from app.services.health import dependency_status


router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", responses={503: {"description": "Dependency unavailable"}})
async def ready(request: Request, response: Response) -> dict:
    dependencies = await dependency_status(engine, request.app.state.redis)
    is_ready = all(status == "ok" for status in dependencies.values())
    if not is_ready:
        response.status_code = 503
    return {"status": "ok" if is_ready else "unavailable", "dependencies": dependencies}
