def __getattr__(name):
    if name == "api_v1_router":
        from backend.api.v1.router import api_v1_router
        return api_v1_router
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")

__all__ = ["api_v1_router"]
