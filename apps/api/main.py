from fastapi import FastAPI, Request, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from contextlib import asynccontextmanager
import time
import traceback

from apps.core.config import get_settings
from apps.core.database import init_db
from apps.core.exceptions import OrchestratorException, to_http_exception
from apps.core.logging_config import get_logger, setup_logging
from apps import initialize_registry
from apps.workflow.contracts import NodeRegistry, ToolRegistry, LLMProviderRegistry, VectorStoreRegistry

from apps.api.v1.workflow import router as workflow_router
from apps.api.v1.knowledge import router as knowledge_router
from apps.api.v1.tools import router as tools_router
from apps.api.v1.prompts import router as prompts_router
from apps.api.v1.deployment import router as deployment_router
from apps.api.v1.observability import router as observability_router
from apps.api.v1.websocket import router as websocket_router

settings = get_settings()
setup_logging()
logger = get_logger("api.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.PROJECT_NAME} v{settings.VERSION}...")
    try:
        init_db()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise

    try:
        initialize_registry()
        logger.info(f"Registry initialized:")
        logger.info(f"  - Node types: {NodeRegistry.list_types()}")
        logger.info(f"  - Tools: {ToolRegistry.list_names()}")
        logger.info(f"  - LLM Providers: {LLMProviderRegistry.list()}")
        logger.info(f"  - Vector Stores: {VectorStoreRegistry.list()}")
    except Exception as e:
        logger.error(f"Failed to initialize registry: {e}")
        raise

    logger.info(f"Service started on {settings.HOST}:{settings.PORT}")
    yield
    logger.info("Shutting down service...")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.PROJECT_NAME,
        description="LLM 应用编排 / Agent 工作流平台后端 API",
        version=settings.VERSION,
        lifespan=lifespan,
        docs_url="/docs" if settings.ENV != "production" else None,
        redoc_url="/redoc" if settings.ENV != "production" else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_middleware(request: Request, call_next):
        start_time = time.time()
        request_id = f"req_{int(start_time * 1000)}_{id(request)}"
        request.state.request_id = request_id

        try:
            response = await call_next(request)
            process_time = (time.time() - start_time) * 1000
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Process-Time-MS"] = f"{process_time:.2f}"

            if response.status_code >= 400:
                logger.warning(
                    f"Request {request_id} {request.method} {request.url.path} "
                    f"completed with status {response.status_code} in {process_time:.2f}ms"
                )
            else:
                logger.info(
                    f"Request {request_id} {request.method} {request.url.path} "
                    f"completed in {process_time:.2f}ms"
                )
            return response

        except OrchestratorException as e:
            http_exc = to_http_exception(e)
            logger.warning(
                f"Request {request_id} {request.method} {request.url.path} "
                f"failed with {type(e).__name__}: {e}"
            )
            return JSONResponse(
                status_code=http_exc.status_code,
                content={
                    "code": e.code,
                    "message": str(e),
                    "details": e.details,
                    "request_id": request_id,
                },
            )

        except HTTPException as e:
            logger.warning(
                f"Request {request_id} {request.method} {request.url.path} "
                f"failed with HTTP {e.status_code}: {e.detail}"
            )
            return JSONResponse(
                status_code=e.status_code,
                content={
                    "code": f"HTTP_{e.status_code}",
                    "message": str(e.detail),
                    "request_id": request_id,
                },
            )

        except Exception as e:
            process_time = (time.time() - start_time) * 1000
            logger.error(
                f"Request {request_id} {request.method} {request.url.path} "
                f"failed with unhandled exception: {e}\n{traceback.format_exc()}"
            )
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected error occurred",
                    "request_id": request_id,
                },
            )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        request_id = getattr(request.state, "request_id", "unknown")
        logger.warning(f"Validation error for request {request_id}: {exc.errors()}")
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed",
                "details": exc.errors(),
                "request_id": request_id,
            },
        )

    @app.get("/health", tags=["系统"])
    async def health_check():
        return {
            "status": "healthy",
            "service": settings.PROJECT_NAME,
            "version": settings.VERSION,
            "env": settings.ENV,
            "timestamp": int(time.time()),
        }

    @app.get("/info", tags=["系统"])
    async def service_info():
        return {
            "service": settings.PROJECT_NAME,
            "version": settings.VERSION,
            "description": "LLM 应用编排 / Agent 工作流平台",
            "features": [
                "工作流编排 (DAG)",
                "7种节点类型",
                "知识库 RAG",
                "工具调用",
                "调试与单步执行",
                "应用发布与会话",
                "可观测与计费",
            ],
            "api_prefix": "/api/v1",
            "websocket_endpoints": [
                "/ws/workflow/{workflow_id}/execute",
                "/ws/debug/{execution_id}",
                "/ws/chat/{app_id}",
            ],
        }

    api_prefix = "/api/v1"
    app.include_router(workflow_router, prefix=api_prefix)
    app.include_router(knowledge_router, prefix=api_prefix)
    app.include_router(tools_router, prefix=api_prefix)
    app.include_router(prompts_router, prefix=api_prefix)
    app.include_router(deployment_router, prefix=api_prefix)
    app.include_router(observability_router, prefix=api_prefix)
    app.include_router(websocket_router)

    return app


app = create_app()
