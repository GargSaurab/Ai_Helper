from typing import Annotated

from fastapi import Depends

from app.core.redis.redis_dependency import RedisServiceDep
from app.core.security.auth_dependencies import JWTServiceDep
from app.db.repo_dependencies import UserRepositoryDep
from app.services.auth_service import AuthService


def get_auth_service(
    user_repo: UserRepositoryDep,
    jwt_service: JWTServiceDep,
    redis_service: RedisServiceDep,
) -> AuthService:
    return AuthService(user_repo, jwt_service, redis_service)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
