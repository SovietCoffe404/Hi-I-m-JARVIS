class EngineError(RuntimeError):
    """El motor integrado no pudo cargar o ejecutar un modelo."""


class ModelMissing(RuntimeError):
    def __init__(self, model: str, role: str = ""):
        super().__init__(model)
        self.model = model
        self.role = role


class Cancelled(RuntimeError):
    """El usuario pulsó Detener."""
