"""
tests/integration/test_student_api.py — Integration tests for Student CRUD and RBAC/Field-Level/Subject-Level controls.
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from decimal import Decimal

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
        course="Computer Science",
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
async def test_student_creation_restrictions(client: AsyncClient, db_session: AsyncSession):
    await create_test_user(db_session, "admin_student@sms.com", RoleEnum.ADMIN)
    await create_test_user(db_session, "prof_student@sms.com", RoleEnum.PROFESSOR, "Maths")

    admin_headers = await get_auth_headers(client, "admin_student@sms.com")
    prof_headers = await get_auth_headers(client, "prof_student@sms.com")

    # 1. Admin creates student (should succeed)
    payload = {
        "student_code": "STU001",
        "name": "Alice Cooper",
        "gender": "Female",
        "blood_group": "A-",
        "course": "Maths Science",
        "year": 2024,
        "pass_fail": "Pass",
        "bank_account": "999-888-777",
        "fee": 25000.0,
        "discount": 5.0
    }
    response = await client.post("/v1/students", json=payload, headers=admin_headers)
    assert response.status_code == 201
    assert "id" in response.json()

    # 2. Professor tries to create student (should fail with 403)
    response_prof = await client.post("/v1/students", json=payload, headers=prof_headers)
    assert response_prof.status_code == 403


@pytest.mark.asyncio
async def test_student_field_level_and_subject_filtering(client: AsyncClient, db_session: AsyncSession):
    # Seed users
    await create_test_user(db_session, "admin_read@sms.com", RoleEnum.ADMIN)
    await create_test_user(db_session, "chairman_read@sms.com", RoleEnum.CHAIRMAN)
    await create_test_user(db_session, "math_prof@sms.com", RoleEnum.PROFESSOR, "Maths")
    await create_test_user(db_session, "phys_prof@sms.com", RoleEnum.PROFESSOR, "Physics")

    # Seed student with Maths subject
    math_student = await create_test_student(
        db_session, "STU_MATH", "Math Boy", "Calculus", "Maths", 95.0
    )

    admin_headers = await get_auth_headers(client, "admin_read@sms.com")
    chairman_headers = await get_auth_headers(client, "chairman_read@sms.com")
    math_prof_headers = await get_auth_headers(client, "math_prof@sms.com")
    phys_prof_headers = await get_auth_headers(client, "phys_prof@sms.com")

    # 1. Read as Admin (should see everything, including bank_account)
    res_admin = await client.get(f"/v1/students/{math_student.id}", headers=admin_headers)
    assert res_admin.status_code == 200
    data_admin = res_admin.json()
    assert data_admin["name"] == "Math Boy"
    assert data_admin["bank_account"] == "123-456-789-ACC"
    assert data_admin["blood_group"] == "O+"
    assert data_admin["fee"] == 15000.0
    assert data_admin["discount"] == 10.0

    # 2. Read as Chairman (should see everything EXCEPT bank_account)
    res_chair = await client.get(f"/v1/students/{math_student.id}", headers=chairman_headers)
    assert res_chair.status_code == 200
    data_chair = res_chair.json()
    assert data_chair["name"] == "Math Boy"
    assert "bank_account" not in data_chair or data_chair["bank_account"] is None
    assert data_chair["fee"] == 15000.0
    assert data_chair["discount"] == 10.0

    # 3. Read as Maths Professor (should succeed and see: id, name, result, subject matching Maths)
    res_math_prof = await client.get(f"/v1/students/{math_student.id}", headers=math_prof_headers)
    assert res_math_prof.status_code == 200
    data_math_prof = res_math_prof.json()
    assert data_math_prof["name"] == "Math Boy"
    assert data_math_prof["result"] == "Pass"
    # Maths Prof cannot see fee, discount, blood_group, bank_account
    assert "fee" not in data_math_prof
    assert "discount" not in data_math_prof
    assert "blood_group" not in data_math_prof
    assert "bank_account" not in data_math_prof
    # Check subjects: Maths Prof should see Calculus as matched subject
    assert data_math_prof["subject"] == "Calculus"

    # 4. Read as Physics Professor (should return 403 Subject Access Denied because department is Physics but student has Maths)
    res_phys_prof = await client.get(f"/v1/students/{math_student.id}", headers=phys_prof_headers)
    assert res_phys_prof.status_code == 403
    assert res_phys_prof.json()["error"] == "SUBJECT_ACCESS_DENIED"


@pytest.mark.asyncio
async def test_student_updating_restrictions(client: AsyncClient, db_session: AsyncSession):
    await create_test_user(db_session, "admin_update@sms.com", RoleEnum.ADMIN)
    await create_test_user(db_session, "prof_update@sms.com", RoleEnum.PROFESSOR, "Maths")

    math_student = await create_test_student(
        db_session, "STU_MATH_UP", "Math Up", "Calculus", "Maths", 95.0
    )

    admin_headers = await get_auth_headers(client, "admin_update@sms.com")
    prof_headers = await get_auth_headers(client, "prof_update@sms.com")

    # 1. Update as Admin (should succeed)
    update_payload = {"name": "Updated Math Up"}
    response = await client.put(f"/v1/students/{math_student.id}", json=update_payload, headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["name"] == "Updated Math Up"

    # 2. Update as Professor (should fail with 403)
    response_prof = await client.put(f"/v1/students/{math_student.id}", json=update_payload, headers=prof_headers)
    assert response_prof.status_code == 403


@pytest.mark.asyncio
async def test_student_deletion_restrictions(client: AsyncClient, db_session: AsyncSession):
    await create_test_user(db_session, "admin_del@sms.com", RoleEnum.ADMIN)
    await create_test_user(db_session, "prof_del@sms.com", RoleEnum.PROFESSOR, "Maths")

    math_student = await create_test_student(
        db_session, "STU_MATH_DEL", "Math Del", "Calculus", "Maths", 95.0
    )

    admin_headers = await get_auth_headers(client, "admin_del@sms.com")
    prof_headers = await get_auth_headers(client, "prof_del@sms.com")

    # 1. Delete as Professor (should fail with 403)
    response_prof = await client.delete(f"/v1/students/{math_student.id}", headers=prof_headers)
    assert response_prof.status_code == 403

    # 2. Delete as Admin (should succeed with 204)
    response = await client.delete(f"/v1/students/{math_student.id}", headers=admin_headers)
    assert response.status_code == 204
