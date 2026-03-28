from fastapi import FastAPI

from app.routers import auth, cases, messages


def create_app() -> FastAPI:
    app = FastAPI(
        title="调解员与律师协作平台",
        description="一个用于调解员与律师之间协作的最小可行 FastAPI 示例应用。",
        version="0.1.0",
    )

    app.include_router(auth.router, prefix="/auth", tags=["auth"])
    app.include_router(cases.router, prefix="/cases", tags=["cases"])
    app.include_router(messages.router, prefix="/cases", tags=["messages"])

    return app


app = create_app()
