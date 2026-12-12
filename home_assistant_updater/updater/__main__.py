import uvicorn

from .web import create_app

uvicorn.run(create_app(), host="0.0.0.0", port=8099, proxy_headers=False, access_log=False)
