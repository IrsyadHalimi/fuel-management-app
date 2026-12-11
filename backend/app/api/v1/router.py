from fastapi import APIRouter

from app.api.v1.endpoints import auth, masters, meter_ai, rbac, reports, transactions

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(rbac.router)
api_router.include_router(masters.router)
api_router.include_router(transactions.router)
api_router.include_router(reports.router)
api_router.include_router(meter_ai.router)
