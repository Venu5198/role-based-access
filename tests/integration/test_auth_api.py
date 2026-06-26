"""
tests/integration/test_auth_api.py — Integration tests for Authentication APIs.
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.domain.models.user import User
from app.domain.models.role import Role, UserRole
from app.domain.enums import RoleEnum


async def _assign_role(db_session: AsyncSession, email: str, role_enum: RoleEnum):
    user_stmt = select(User).where(User.email == email)
    user_res = await db_session.execute(user_stmt)
    user = user_res.scalar_one()

    role_stmt = select(Role).where(Role.name == role_enum.value)
    role_res = await db_session.execute(role_stmt)
    role = role_res.scalar_one()

    user_role = UserRole(user_id=user.id, role_id=role.id)
    db_session.add(user_role)
    await db_session.commit()


@pytest.mark.asyncio
async def test_full_auth_registration_and_login_flow(client: AsyncClient, email_spy, db_session: AsyncSession):
    # 1. Register a new user
    register_payload = {
        "name": "Integration Test User",
        "email": "test_integration@sms.com",
        "password": "Password@123456",
        "confirm_password": "Password@123456"
    }
    response = await client.post("/v1/register", json=register_payload)
    assert response.status_code == 201
    assert "Registration successful" in response.json()["message"]

    # Assign role
    await _assign_role(db_session, "test_integration@sms.com", RoleEnum.PROFESSOR)

    # 2. Try to login before verifying email (should fail with 403 or 401/403)
    login_payload = {
        "email": "test_integration@sms.com",
        "password": "Password@123456"
    }
    response = await client.post("/v1/login", json=login_payload)
    assert response.status_code == 403
    assert "verify" in response.json()["message"].lower()

    # 3. Verify the email using the captured token from email spy
    verification_token = email_spy.verification_token
    assert verification_token is not None
    
    verify_response = await client.post("/v1/verify-email", json={"token": verification_token})
    assert verify_response.status_code == 200
    assert "verified successfully" in verify_response.json()["message"]

    # 4. Login with verified account
    login_response = await client.post("/v1/login", json=login_payload)
    assert login_response.status_code == 200
    tokens = login_response.json()
    assert "access_token" in tokens
    assert "refresh_token" in tokens
    assert tokens["token_type"] == "bearer"

    # 5. Access profile /me
    access_token = tokens["access_token"]
    headers = {"Authorization": f"Bearer {access_token}"}
    me_response = await client.get("/v1/me", headers=headers)
    assert me_response.status_code == 200
    profile = me_response.json()
    assert profile["email"] == "test_integration@sms.com"
    assert profile["is_active"] is True


@pytest.mark.asyncio
async def test_duplicate_registration_fails(client: AsyncClient):
    # Register first user
    register_payload = {
        "name": "User One",
        "email": "dup@sms.com",
        "password": "Password@123456",
        "confirm_password": "Password@123456"
    }
    response = await client.post("/v1/register", json=register_payload)
    assert response.status_code == 201

    # Try registering again with the same email
    response2 = await client.post("/v1/register", json=register_payload)
    assert response2.status_code == 409
    assert response2.json()["error"] == "EMAIL_ALREADY_EXISTS"


@pytest.mark.asyncio
async def test_invalid_password_policy_registration_fails(client: AsyncClient):
    register_payload = {
        "name": "Weak Pass User",
        "email": "weak@sms.com",
        "password": "simplepassword",  # No numbers/caps/symbols, too short
        "confirm_password": "simplepassword"
    }
    response = await client.post("/v1/register", json=register_payload)
    assert response.status_code == 400
    assert response.json()["error"] == "PASSWORD_POLICY_VIOLATION"


@pytest.mark.asyncio
async def test_account_lockout_after_multiple_failures(client: AsyncClient, email_spy, db_session: AsyncSession):
    # Register and verify user
    register_payload = {
        "name": "Lock User",
        "email": "lock@sms.com",
        "password": "Password@123456",
        "confirm_password": "Password@123456"
    }
    await client.post("/v1/register", json=register_payload)
    await _assign_role(db_session, "lock@sms.com", RoleEnum.PROFESSOR)
    await client.post("/v1/verify-email", json={"token": email_spy.verification_token})

    # Failed login attempts
    login_payload = {
        "email": "lock@sms.com",
        "password": "WrongPassword@1"
    }
    for _ in range(5):
        response = await client.post("/v1/login", json=login_payload)
        assert response.status_code == 401

    # 6th attempt should return 423 Locked
    locked_response = await client.post("/v1/login", json=login_payload)
    assert locked_response.status_code == 423
    assert locked_response.json()["error"] == "ACCOUNT_LOCKED"


@pytest.mark.asyncio
async def test_token_refresh_and_rotation_flow(client: AsyncClient, email_spy, db_session: AsyncSession):
    # Register, verify and login
    register_payload = {
        "name": "Refresh User",
        "email": "refresh@sms.com",
        "password": "Password@123456",
        "confirm_password": "Password@123456"
    }
    await client.post("/v1/register", json=register_payload)
    await _assign_role(db_session, "refresh@sms.com", RoleEnum.PROFESSOR)
    await client.post("/v1/verify-email", json={"token": email_spy.verification_token})

    login_res = await client.post("/v1/login", json={
        "email": "refresh@sms.com",
        "password": "Password@123456"
    })
    tokens = login_res.json()
    refresh_token = tokens["refresh_token"]

    # Refresh the token
    refresh_res = await client.post("/v1/token/refresh", json={"refresh_token": refresh_token})
    assert refresh_res.status_code == 200
    new_tokens = refresh_res.json()
    assert "access_token" in new_tokens
    assert "refresh_token" in new_tokens
    assert new_tokens["refresh_token"] != refresh_token  # Enforced rotation

    # Reusing the old refresh token should fail (revoked/rotated)
    reuse_res = await client.post("/v1/token/refresh", json={"refresh_token": refresh_token})
    assert reuse_res.status_code == 401


@pytest.mark.asyncio
async def test_logout_blacklists_access_token(client: AsyncClient, email_spy, db_session: AsyncSession):
    # Register, verify and login
    register_payload = {
        "name": "Logout User",
        "email": "logout@sms.com",
        "password": "Password@123456",
        "confirm_password": "Password@123456"
    }
    await client.post("/v1/register", json=register_payload)
    await _assign_role(db_session, "logout@sms.com", RoleEnum.PROFESSOR)
    await client.post("/v1/verify-email", json={"token": email_spy.verification_token})

    login_res = await client.post("/v1/login", json={
        "email": "logout@sms.com",
        "password": "Password@123456"
    })
    tokens = login_res.json()
    access_token = tokens["access_token"]
    refresh_token = tokens["refresh_token"]

    # Access endpoint before logout (OK)
    me_res = await client.get("/v1/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me_res.status_code == 200

    # Logout
    logout_res = await client.post(
        "/v1/logout",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"refresh_token": refresh_token}
    )
    assert logout_res.status_code == 200

    # Access endpoint after logout (should fail with 401 due to blacklisted token)
    me_res_after = await client.get("/v1/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me_res_after.status_code == 401
    assert me_res_after.json()["error"] == "TOKEN_REVOKED"


@pytest.mark.asyncio
async def test_forgot_and_reset_password_flow(client: AsyncClient, email_spy, db_session: AsyncSession):
    # Register and verify
    register_payload = {
        "name": "Reset User",
        "email": "reset@sms.com",
        "password": "Password@123456",
        "confirm_password": "Password@123456"
    }
    await client.post("/v1/register", json=register_payload)
    await _assign_role(db_session, "reset@sms.com", RoleEnum.PROFESSOR)
    await client.post("/v1/verify-email", json={"token": email_spy.verification_token})

    # Forgot password
    forgot_res = await client.post("/v1/forgot-password", json={"email": "reset@sms.com"})
    assert forgot_res.status_code == 200

    # Get reset token
    reset_token = email_spy.reset_token
    assert reset_token is not None

    # Reset password
    reset_payload = {
        "token": reset_token,
        "new_password": "NewPassword@9876",
        "confirm_password": "NewPassword@9876"
    }
    reset_res = await client.post("/v1/reset-password", json=reset_payload)
    assert reset_res.status_code == 200

    # Login with new password
    login_res = await client.post("/v1/login", json={
        "email": "reset@sms.com",
        "password": "NewPassword@9876"
    })
    assert login_res.status_code == 200


@pytest.mark.asyncio
async def test_change_password_flow(client: AsyncClient, email_spy, db_session: AsyncSession):
    # Register, verify and login
    register_payload = {
        "name": "Change User",
        "email": "change@sms.com",
        "password": "Password@123456",
        "confirm_password": "Password@123456"
    }
    await client.post("/v1/register", json=register_payload)
    await _assign_role(db_session, "change@sms.com", RoleEnum.PROFESSOR)
    await client.post("/v1/verify-email", json={"token": email_spy.verification_token})

    login_res = await client.post("/v1/login", json={
        "email": "change@sms.com",
        "password": "Password@123456"
    })
    access_token = login_res.json()["access_token"]

    # Change password
    change_payload = {
        "current_password": "Password@123456",
        "new_password": "NewPassword@123456",
        "confirm_password": "NewPassword@123456"
    }
    change_res = await client.post(
        "/v1/change-password",
        headers={"Authorization": f"Bearer {access_token}"},
        json=change_payload
    )
    assert change_res.status_code == 200

    # Login with old password should fail
    login_fail_res = await client.post("/v1/login", json={
        "email": "change@sms.com",
        "password": "Password@123456"
    })
    assert login_fail_res.status_code == 401

    # Login with new password should succeed
    login_success_res = await client.post("/v1/login", json={
        "email": "change@sms.com",
        "password": "NewPassword@123456"
    })
    assert login_success_res.status_code == 200
