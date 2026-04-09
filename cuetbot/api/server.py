from __future__ import annotations

import uvicorn


def run_dev_server(host: str, port: int, reload: bool) -> None:
    uvicorn.run("cuetbot.api.web:app", host=host, port=port, reload=reload)

