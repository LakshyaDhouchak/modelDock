"""Hardware telemetry providers.

A provider reads one kind of device. Providers are independent: one that fails reports
an error and the others keep working.
"""

from typing import Protocol

from modeldock.resources.models import GpuStats


class GpuProvider(Protocol):
    """Contract for GPU telemetry. Implement this to add another GPU vendor."""

    source: str
    error: str | None
    process_gpu_percent: dict[int, float]

    def sample(self) -> tuple[list[GpuStats], dict[int, int]]:
        """Return the GPUs and VRAM bytes by process ID. Never invent a value."""
        ...

    def close(self) -> None: ...


class HardwareRegistry:
    """The GPU providers in use, in the order their devices are numbered."""

    def __init__(self, providers: "list[GpuProvider] | None" = None) -> None:
        self._providers: list[GpuProvider] = list(providers or [])

    def register(self, provider: GpuProvider) -> None:
        if any(p.source == provider.source for p in self._providers):
            raise ValueError(f"Hardware provider already registered: {provider.source}")
        self._providers.append(provider)

    def providers(self) -> list[GpuProvider]:
        return list(self._providers)

    def sources(self) -> list[str]:
        return [p.source for p in self._providers]
