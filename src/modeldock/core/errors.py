"""Public exceptions."""


class ModelDockError(Exception):
    """Base class for ModelDock errors."""


class ConfigurationError(ModelDockError):
    pass


class StartupError(ModelDockError):
    pass


class StorageError(ModelDockError):
    pass


class RuntimeOperationError(ModelDockError):
    pass


class ModelNotFoundError(RuntimeOperationError):
    pass


class WorkloadError(ModelDockError):
    pass


class QueueFullError(WorkloadError):
    pass


class WorkloadCancelled(WorkloadError):
    pass


class ResourceRejectedError(WorkloadError):
    pass
