from fastapi import APIRouter
from .auth import router as auth_router
from .chat import router as chat_router
from .documents import router as doc_router
from .admin import router as admin_router
from .system import router as system_router

main_router = APIRouter()

main_router.include_router(auth_router)
main_router.include_router(chat_router)
main_router.include_router(doc_router)
main_router.include_router(admin_router)
main_router.include_router(system_router)
