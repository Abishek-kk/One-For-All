"""Administrator website API, under /api/v1/admin.

Every route here requires an active DEPARTMENT_ADMIN or CENTRAL_ADMIN. The routes use the same
database, services and central decision agent as the rest of the API (and the mobile app);
where a feature already exists under another route, it is reused rather than duplicated (see
docs/ADMIN_BACKEND_REPORT.md for the route map).
"""

from fastapi import APIRouter

from app.api.v1.endpoints.admin import auth

router = APIRouter(prefix="/admin")
router.include_router(auth.router)
router.include_router(auth.profile_router)
