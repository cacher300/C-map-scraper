from __future__ import annotations

from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import FileResponse, Response
from starlette.routing import Route


def create_app(dataset: Path) -> Starlette:
    tiles_root = (dataset / "tiles").resolve()

    async def tile(request: object) -> Response:
        path_params = request.path_params  # type: ignore[attr-defined]
        z = path_params["z"]
        x = path_params["x"]
        y = path_params["y"]
        target = (tiles_root / z / x / f"{y}.jpeg").resolve()
        if tiles_root not in target.parents:
            return Response("invalid path", status_code=400)
        if not target.exists():
            return Response("not found", status_code=404)
        return FileResponse(target, media_type="image/jpeg")

    app = Starlette(routes=[Route("/tiles/{z:int}/{x:int}/{y:int}.jpeg", tile)])
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    return app


def serve(dataset: Path, host: str = "127.0.0.1", port: int = 8080) -> None:
    uvicorn.run(create_app(dataset), host=host, port=port)
