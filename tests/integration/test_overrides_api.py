"""
tests/integration/test_overrides_api.py — Integration tests for Access Overrides.
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from decimal import Decimal
from datetime import datetime, UTC, timedelta

from app.domain.models.user import User
from app.domain.models.role import Role, UserRole
from app.domain.models.department import Department, UserDepartment
from app.domain.models.student import Student, Subject, StudentSubject
from app.domain.enums import RoleEnum
from app.infrastructure.security.password_handler import password_handler
from app.infrastructure.security.field_encryption import field_encryption


async def create_test_user(
    db_session: AsyncSession,
    email: str,
    role_enum: RoleEnum,
    dept_name: str | None = None
) -> User:
    pw_hash = await password_handler.hash_password("Password@123456")
    user = User(
        name=f"Test {role_enum.value}",
        email=email.lower(),
        password_hash=pw_hash,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.flush()

    # Assign role
    role_stmt = select(Role).where(Role.name == role_enum.value)
    role_res = await db_session.execute(role_stmt)
    role = role_res.scalar_one()

    user_role = UserRole(user_id=user.id, role_id=role.id)
    db_session.add(user_role)

    # Assign department if specified
    if dept_name:
        dept_stmt = select(Department).where(Department.name == dept_name)
        dept_res = await db_session.execute(dept_stmt)
        dept = dept_res.scalar_one()

        user_dept = UserDepartment(user_id=user.id, department_id=dept.id)
        db_session.add(user_dept)

    await db_session.commit()
    return user


async def create_test_student(
    db_session: AsyncSession,
    student_code: str,
    name: str,
    subject_name: str,
    dept_name: str,
    marks: float = 85.0
) -> Student:
    # Find department
    dept_stmt = select(Department).where(Department.name == dept_name)
    dept_res = await db_session.execute(dept_stmt)
    dept = dept_res.scalar_one()

    # Create subject if not exists
    subj_stmt = select(Subject).where(Subject.name == subject_name, Subject.department_id == dept.id)
    subj_res = await db_session.execute(subj_stmt)
    subject = subj_res.scalar_one_or_none()
    if not subject:
        subject = Subject(name=subject_name, department_id=dept.id)
        db_session.add(subject)
        await db_session.flush()

    # Create student
    bank_enc = field_encryption.encrypt("123-456-789-ACC")
    student = Student(
        student_code=student_code,
        name=name,
        gender="Male",
        blood_group="O+",
        course="Physics Science",
        year=2024,
        pass_fail="Pass",
        bank_account_encrypted=bank_enc,
        fee=Decimal("15000.00"),
        discount=Decimal("10.00")
    )
    db_session.add(student)
    await db_session.flush()

    # Link subject
    ss = StudentSubject(student_id=student.id, subject_id=subject.id, marks=Decimal(str(marks)))
    db_session.add(ss)
    await db_session.commit()
    
    return student


async def get_auth_headers(client: AsyncClient, email: str) -> dict[str, str]:
    login_res = await client.post("/v1/login", json={"email": email, "password": "Password@123456"})
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_access_overrides_flow(client: AsyncClient, db_session: AsyncSession):
    # 1. Seed users and student
    admin = await create_test_user(db_session, "admin_override@sms.com", RoleEnum.ADMIN)
    prof = await create_test_user(db_session, "math_prof_override@sms.com", RoleEnum.PROFESSOR, "Maths")
    
    # Student is in the Physics department (Physics)
    physics_student = await create_test_student(
        db_session, "STU_PHYS", "Physics Boy", "Electromagnetism", "Physics", 90.0
    )

    admin_headers = await get_auth_headers(client, "admin_override@sms.com")
    prof_headers = await get_auth_headers(client, "math_prof_override@sms.com")

    # 2. Professor (Maths) tries to read student (Physics) -> should receive 403 Subject Access Denied
    denied_res = await client.get(f"/v1/students/{physics_student.id}", headers=prof_headers)
    assert denied_res.status_code == 403
    assert denied_res.json()["error"] == "SUBJECT_ACCESS_DENIED"

    # 3. Admin creates an access override for this Professor and Student
    expiry = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    override_payload = {
        "professor_id": str(prof.id),
        "student_id": str(physics_student.id),
        "reason": "Need to check electromagnetism grades for Maths analysis.",
        "expiry_date": expiry
    }
    create_res = await client.post("/v1/access-overrides", json=override_payload, headers=admin_headers)
    assert create_res.status_code == 201
    override_data = create_res.json()
    assert override_data["is_active"] is True
    override_id = override_data["id"]

    # 4. Professor (Maths) tries to read student (Physics) again -> should succeed (200) because of the active override
    allowed_res = await client.get(f"/v1/students/{physics_student.id}", headers=prof_headers)
    assert allowed_res.status_code == 200
    student_data = allowed_res.json()
    assert student_data["name"] == "Physics Boy"
    assert student_data["subject"] is None
    assert student_data["result"] == "Pass"

    # 5. Admin deletes/revokes the override
    delete_res = await client.delete(f"/v1/access-overrides/{override_id}", headers=admin_headers)
    assert delete_res.status_code == 204

    # 6. Professor tries to read student (Physics) again -> should receive 403 again
    denied_again_res = await client.get(f"/v1/students/{physics_student.id}", headers=prof_headers)
    assert denied_again_res.status_code == 403
    assert denied_again_res.json()["error"] == "SUBJECT_ACCESS_DENIED"
