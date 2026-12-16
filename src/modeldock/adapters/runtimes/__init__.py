"""Built-in runtime adapters."""

from modeldock.adapters.base import RuntimeAdapter
from modeldock.adapters.runtimes.llamacpp import LlamaCppAdapter
from modeldock.adapters.runtimes.lmstudio import LMStudioAdapter
from modeldock.adapters.runtimes.ollama import OllamaAdapter
from modeldock.adapters.runtimes.transformers import TransformersAdapter
from modeldock.adapters.runtimes.vllm import VLLMAdapter

__all__ = [
    "LMStudioAdapter",
    "LlamaCppAdapter",
    "OllamaAdapter",
    "TransformersAdapter",
    "VLLMAdapter",
    "default_adapters",
]


def default_adapters() -> list[RuntimeAdapter]:
    return [
        OllamaAdapter(),
        LlamaCppAdapter(),
        LMStudioAdapter(),
        VLLMAdapter(),
        TransformersAdapter(),
    ]
