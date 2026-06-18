__version__ = "0.1.0"


def initialize_registry():
    import apps.nodes
    import apps.llm
    import apps.knowledge
    import apps.tools

    return True
