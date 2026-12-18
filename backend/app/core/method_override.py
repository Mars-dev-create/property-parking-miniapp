from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

METHOD_OVERRIDE_HEADER = "X-HTTP-Method-Override"


class MethodOverrideMiddleware:
    """Allow WeChat clients to transport logical PATCH requests as POST."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        next_scope = scope
        if scope["type"] == "http" and scope["method"] == "POST":
            override = Headers(scope=scope).get(METHOD_OVERRIDE_HEADER)
            if override == "PATCH":
                next_scope = dict(scope)
                next_scope["method"] = "PATCH"

        await self.app(next_scope, receive, send)
