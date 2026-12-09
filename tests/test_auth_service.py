from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.exception.app_exception import AppException
from app.core.response.response_code import ResponseCode
from app.models.request.user_login_request import UserLoginRequest
from app.models.request.user_registration_request import UserRegistrationRequest
from app.services.auth_service import AuthService


@pytest.fixture
def auth_service():
    repo = Mock()
    repo.transactions = Mock()
    jwt = Mock()
    jwt.encode.side_effect = ["access", "refresh"]
    redis = Mock()
    service = AuthService(repo, jwt, redis)
    return service, repo, jwt, redis


def test_register_saves_user_and_returns_token_pair(auth_service):
    service, repo, _, redis = auth_service
    repo.get_user_by_email.return_value = None
    repo.get_user_by_phone_number.return_value = None
    repo.save.side_effect = lambda user: SimpleNamespace(
        id=1, email=user.email, password_hash=user.password_hash
    )

    result = service.register(
        UserRegistrationRequest(
            username="Test User",
            email="test@example.com",
            password="correct-horse-battery",
        )
    )

    assert result == {
        "access_token": "access",
        "refresh_token": "refresh",
        "token_type": "bearer",
    }
    repo.transactions.commit.assert_called_once()
    redis.set.assert_called_once()


def test_register_rejects_existing_email(auth_service):
    service, repo, _, _ = auth_service
    repo.get_user_by_email.return_value = object()

    with pytest.raises(AppException) as error:
        service.register(
            UserRegistrationRequest(
                username="Test User",
                email="test@example.com",
                password="correct-horse-battery",
            )
        )

    assert error.value.error is ResponseCode.ALREADY_EXISTS


def test_login_returns_token_pair_for_valid_credentials(auth_service):
    service, repo, _, _ = auth_service
    user = SimpleNamespace(
        id=1,
        email="test@example.com",
        password_hash=service_password_hash("correct-horse-battery"),
    )
    repo.get_user_by_email.return_value = user

    assert (
        service.login(
            UserLoginRequest(email="test@example.com", password="correct-horse-battery")
        )["token_type"]
        == "bearer"
    )


def test_login_rejects_invalid_password(auth_service):
    service, repo, _, _ = auth_service
    repo.get_user_by_email.return_value = SimpleNamespace(
        id=1,
        email="test@example.com",
        password_hash=service_password_hash("different-password"),
    )

    with pytest.raises(AppException) as error:
        service.login(
            UserLoginRequest(email="test@example.com", password="correct-horse-battery")
        )

    assert error.value.error is ResponseCode.INVALID_CREDENTIALS


def test_refresh_token_cannot_be_reused(auth_service):
    service, _, jwt, redis = auth_service
    jwt.decode.return_value = SimpleNamespace(user_id="1", jti="token-id")
    redis.delete.return_value = 0

    with pytest.raises(AppException) as error:
        service.rotate_refresh_token("already-used")

    assert error.value.error is ResponseCode.TOKEN_EXPIRED


def service_password_hash(password: str) -> str:
    from app.core.security.password_hasher import hash_password

    return hash_password(password)
