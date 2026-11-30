try:
    from fastapi import APIRouter
except ImportError:
    class APIRouter:
        def __init__(self, *args, **kwargs): pass
        def get(self, *args, **kwargs): return lambda f: f
        def post(self, *args, **kwargs): return lambda f: f
        def patch(self, *args, **kwargs): return lambda f: f
        def delete(self, *args, **kwargs): return lambda f: f
        def include_router(self, *args, **kwargs): pass

from backend.api.v1.endpoints import (
    health,
    narrators,
    books,
    admin_upload,
    indexing,
    search,
    statements,
    gemini,
    auth,
    user_activity,
)

api_v1_router = APIRouter()

api_v1_router.include_router(health.router, tags=["Health"])
api_v1_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_v1_router.include_router(user_activity.router, tags=["User Activity, Bookmarks & History"])
api_v1_router.include_router(gemini.router, prefix="/gemini", tags=["Gemini AI Assistant (BYOK)"])
api_v1_router.include_router(search.router, prefix="/search", tags=["Narrator Search Engine"])
api_v1_router.include_router(statements.router, prefix="/statements", tags=["Scholarly Statements"])
api_v1_router.include_router(narrators.router, prefix="/narrators", tags=["Narrators"])
api_v1_router.include_router(books.router, prefix="/books", tags=["Books"])
api_v1_router.include_router(admin_upload.admin_router, prefix="/admin", tags=["Admin Upload & Background Jobs"])
api_v1_router.include_router(admin_upload.router, prefix="/admin/pdf", tags=["Admin PDF Upload"])
api_v1_router.include_router(indexing.router, prefix="/admin/indexing", tags=["Indexing Dashboard & Jobs"])
api_v1_router.include_router(indexing.router, prefix="/indexing", tags=["Indexing Jobs (Client)"])


