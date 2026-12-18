from app.domains.identity.schemas import WechatIdentity, WechatLoginCode
from app.infrastructure.wechat import WechatAuthProvider


class WechatIdentityService:
    def __init__(self, provider: WechatAuthProvider) -> None:
        self.provider = provider

    async def resolve_identity(self, request: WechatLoginCode) -> WechatIdentity:
        return await self.provider.exchange_code(request.code)
