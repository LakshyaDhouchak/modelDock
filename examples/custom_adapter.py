"""Add a runtime ModelDock does not know. Declare only what it really supports."""

from datetime import datetime, timezone

from modeldock import ModelDock
from modeldock.adapters.base import Capability, RuntimeAdapter
from modeldock.core.models import ConnectionState, ModelInfo, RuntimeHealth


class MyRuntime(RuntimeAdapter):
    name = "my-runtime"
    description = "Example in-process runtime"
    capabilities = frozenset({Capability.LIST_MODELS})

    async def health(self) -> RuntimeHealth:
        return RuntimeHealth(state=ConnectionState.CONNECTED, checked_at=datetime.now(timezone.utc))

    async def list_models(self) -> list[ModelInfo]:
        return [ModelInfo(name="example", runtime=self.name, loaded=True)]


with ModelDock(discover_runtimes=False) as dock:
    dock.register_adapter(MyRuntime())
    dock.start()
