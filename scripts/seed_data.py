"""
scripts/seed_data.py — Database seed script.

Seeds:
  1. All roles (from RoleEnum)
  2. All permissions (from PermissionCode)
  3. Role-permission assignments (from ROLE_DEFAULT_PERMISSIONS)
  4. Departments (Maths, Physics, Chemistry, Social, Commerce)
  5. A default Admin user (password: Admin@SecurePass123)

Run: python -m scripts.seed_data
"""
import asyncio
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.domain.enums import ROLE_DEFAULT_PERMISSIONS, PermissionCode, RoleEnum
from app.domain.models.department import Department
from app.domain.models.role import Permission, Role, RolePermission, UserRole
from app.domain.models.user import User
from app.infrastructure.security.password_handler import password_handler


async def seed(session: AsyncSession) -> None:
    print("🌱 Seeding roles...")
    roles: dict[str, Role] = {}
    for role_enum in RoleEnum:
        role = Role(name=role_enum.value, description=f"System role: {role_enum.value}")
        session.add(role)
        await session.flush()
        roles[role_enum.value] = role
    print(f"  ✅ Created {len(roles)} roles")

    print("🌱 Seeding permissions...")
    perms: dict[str, Permission] = {}
    for perm_code in PermissionCode:
        perm = Permission(code=perm_code.value, description=f"Permission: {perm_code.value}")
        session.add(perm)
        await session.flush()
        perms[perm_code.value] = perm
    print(f"  ✅ Created {len(perms)} permissions")

    print("🌱 Assigning role permissions...")
    for role_enum, perm_codes in ROLE_DEFAULT_PERMISSIONS.items():
        role = roles[role_enum.value]
        for perm_code in perm_codes:
            rp = RolePermission(role_id=role.id, permission_id=perms[perm_code.value].id)
            session.add(rp)
    await session.flush()
    print("  ✅ Role-permission assignments complete")

    print("🌱 Seeding departments...")
    departments_data = [
        ("Maths", "MATH"),
        ("Physics", "PHY"),
        ("Chemistry", "CHEM"),
        ("Social", "SOC"),
        ("Commerce", "COM"),
        ("English", "ENG"),
    ]
    for name, code in departments_data:
        dept = Department(name=name, code=code)
        session.add(dept)
    await session.flush()
    print(f"  ✅ Created {len(departments_data)} departments")

    print("🌱 Creating Admin user...")
    admin_password = "Admin@SecurePass123"
    password_hash = await password_handler.hash_password(admin_password)
    admin = User(
        name="System Administrator",
        email="admin@sms.local",
        password_hash=password_hash,
        is_active=True,
        email_verified=True,
    )
    session.add(admin)
    await session.flush()

    # Assign Admin role
    admin_role = roles[RoleEnum.ADMIN.value]
    user_role = UserRole(user_id=admin.id, role_id=admin_role.id)
    session.add(user_role)
    await session.flush()

    print(f"  ✅ Admin user created: admin@sms.local / {admin_password}")

    await session.commit()
    print("\n✨ Seed complete!")


async def main():
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        await seed(session)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
