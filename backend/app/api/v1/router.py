"""Version 1 API router. Each feature phase adds its endpoint module here."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    action_plans,
    admin,
    audit_logs,
    auth,
    blueprint,
    decision_agent,
    gis,
    health,
    incidents,
    intelligence,
    planned_works,
    tasks,
    urban_state,
    user_admin,
    users,
    work_conflicts,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.login_router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(tasks.workers_router)
api_router.include_router(incidents.router)
api_router.include_router(planned_works.router)
api_router.include_router(work_conflicts.router)
api_router.include_router(gis.router)
api_router.include_router(blueprint.router)
api_router.include_router(urban_state.router)
api_router.include_router(urban_state.graph_router)
api_router.include_router(intelligence.router)
api_router.include_router(decision_agent.router)
api_router.include_router(action_plans.router)
api_router.include_router(tasks.router)
api_router.include_router(audit_logs.router)
api_router.include_router(admin.router)
api_router.include_router(user_admin.account_router)
api_router.include_router(user_admin.users_router)
api_router.include_router(user_admin.departments_router)
