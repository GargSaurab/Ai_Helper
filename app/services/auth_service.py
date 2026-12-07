import uuid

from app.core.exception.app_exception import AppException
from app.core.response.response_code import ResponseCode
from app.core.logging.logger import get_logger
from app.core.security.password_hasher import hash_password, verify_password
from app.core.security.token_data import TokenData
from app.db.repositories.user_repository import UserRepository
from app.db.schema.user_schema import User
from app.models.request.user_login_request import UserLoginRequest
from app.models.request.user_registration_request import UserRegistrationRequest
from app.core.security.jwt_service import JWTService
from app.core.redis.redis_service import RedisService
from app.core.config import settings

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

LOG = get_logger(__name__)
DUMMY_PASSWORD_HASH = hash_password("invalid-user-timing-check")
UNIQUE_VIOLATION_SQLSTATE = "23505"


class AuthService:
    def __init__(
        self,
        user_repo: UserRepository,
        jwt_service: JWTService,
        redis_service: RedisService,
    ):
        self.user_repo = user_repo
        self.jwt_service = jwt_service
        self.redis_service = redis_service

    access_token_expire_minutes: int = settings.ACCESS_TOKEN_EXPIRE_MINUTES
    refresh_token_expire_minutes: int = settings.REFRESH_TOKEN_EXPIRE_MINUTES

    def register(self, request: UserRegistrationRequest) -> dict:

        LOG.info("Registration requested")

        if self.user_repo.get_user_by_email(request.email):
            raise AppException(ResponseCode.ALREADY_EXISTS, "Email already exists")

        if request.phone_number and self.user_repo.get_user_by_phone_number(
            request.phone_number
        ):
            raise AppException(ResponseCode.ALREADY_EXISTS, "Phone number already exists")

        user = User(
            name=request.username,
            email=request.email,
            password_hash=hash_password(request.password),
            phone_number=request.phone_number,
        )

        try:
            saved_user = self.user_repo.save(user)
            self.user_repo.transactions.commit()

        except IntegrityError as ex:
            self.user_repo.transactions.rollback()
            sqlstate = getattr(ex.orig, "sqlstate", None) or getattr(
                ex.orig, "pgcode", None
            )
            if sqlstate == UNIQUE_VIOLATION_SQLSTATE:
                raise AppException(ResponseCode.ALREADY_EXISTS) from ex
            raise AppException(ResponseCode.DATABASE_ERROR) from ex
        except SQLAlchemyError as ex:
            self.user_repo.transactions.rollback()
            raise AppException(ResponseCode.DATABASE_ERROR) from ex

        LOG.info(
            "User registered successfully. User ID: %s",
            saved_user.id,
        )

        return self._generate_token_dict(saved_user)

    def login(self, request: UserLoginRequest) -> dict[str, str]:

        LOG.info("Login requested")

        user: User | None = self.user_repo.get_user_by_email(request.email)

        password_hash = user.password_hash if user else DUMMY_PASSWORD_HASH
        password_valid = verify_password(request.password, password_hash)
        if user is None or not password_valid:
            raise AppException(ResponseCode.INVALID_CREDENTIALS)

        LOG.info(
            "User logged in successfully. User ID: %s",
            user.id,
        )

        return self._generate_token_dict(user)

    def _generate_token_dict(self, user: User) -> dict[str, str]:

        refresh_jti = str(uuid.uuid4())

        access_token = self.jwt_service.encode(
            TokenData(user_id=str(user.id), type="access"),
            expiry_time=self.access_token_expire_minutes,
        )

        refresh_token = self.jwt_service.encode(
            TokenData(
                user_id=str(user.id),
                email=user.email,
                type="refresh",
            ),
            expiry_time=self.refresh_token_expire_minutes,
            extra_claims={"jti": refresh_jti},
        )

        redis_key = f"refresh_token:{user.id}:{refresh_jti}"
        self.redis_service.set(
            key=redis_key,
            value="active",
            ttl_seconds=settings.refresh_token_expire_seconds,
        )

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }

    def rotate_refresh_token(self, refresh_token_str: str) -> dict[str, str]:
        LOG.info("Refresh token rotation requested")

        # 1. Decode refresh token claims
        claims = self.jwt_service.decode(refresh_token_str, expected_type="refresh")

        if claims.user_id is None:
            raise AppException(ResponseCode.INVALID_TOKEN)
        try:
            user_id = int(claims.user_id)
        except ValueError as ex:
            raise AppException(ResponseCode.INVALID_TOKEN) from ex

        redis_key = f"refresh_token:{user_id}:{claims.jti}"

        # 2. Atomically consume the token. Only one concurrent request can succeed.
        deleted_count = self.redis_service.delete(redis_key)
        if deleted_count == 0:
            LOG.warning(
                "Refresh token not found or already revoked for user_id: %s, jti: %s",
                claims.user_id,
                claims.jti,
            )
            raise AppException(
                ResponseCode.TOKEN_EXPIRED, "Refresh token expired or revoked"
            )

        # 3. Single-Use Rotation: Invalidate previous refresh token
        LOG.info(
            "Previous refresh token revoked for user_id: %s, jti: %s",
            claims.user_id,
            claims.jti,
        )

        # 4. Fetch user
        user = self.user_repo.get_user_by_id(user_id)
        if not user:
            LOG.error(
                "User associated with valid token no longer exists in DB: user_id=%s",
                claims.user_id,
            )
            raise AppException(ResponseCode.NOT_FOUND)

        LOG.info("New token pair successfully minted for user_id: %s", user.id)
        return self._generate_token_dict(user)

    def logout_current_session(self, refresh_token_str: str) -> None:
        """Revokes the specific refresh token session presented by the client."""
        LOG.info("Single device logout requested")
        claims = self.jwt_service.decode(refresh_token_str, expected_type="refresh")

        redis_key = f"refresh_token:{claims.user_id}:{claims.jti}"
        deleted_count = self.redis_service.delete(redis_key)

        LOG.info(
            "Session revoked for user_id: %s, jti: %s (keys removed: %d)",
            claims.user_id,
            claims.jti,
            deleted_count,
        )

    def logout_all_devices(self, user_id: str) -> None:
        """Invalidates all active refresh token sessions for a user across all devices."""
        LOG.info("Global logout requested for all devices: user_id=%s", user_id)
        pattern = f"refresh_token:{user_id}:*"
        deleted_count = self.redis_service.delete_pattern(pattern)
        LOG.info(
            "All sessions revoked for user_id: %s (total keys cleared: %d)",
            user_id,
            deleted_count,
        )
