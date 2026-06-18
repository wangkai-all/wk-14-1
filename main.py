import uvicorn
from apps.core.config import get_settings

settings = get_settings()


def main():
    print("""
╔══════════════════════════════════════════════════════════════╗
║     LLM 应用编排 / Agent 工作流平台                         ║
║     LLM Application Orchestration Platform                  ║
║                                                             ║
║     版本: {}                                            ║
║     环境: {:<10}                                       ║
║     端口: {:<5}                                           ║
╚══════════════════════════════════════════════════════════════╝
    """.format(settings.VERSION, settings.ENV, settings.PORT))

    uvicorn.run(
        "apps.api.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.ENV == "development",
        log_level=settings.LOG_LEVEL.lower(),
    )


if __name__ == "__main__":
    main()
