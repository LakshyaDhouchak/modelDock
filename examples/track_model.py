"""Show a model loaded in your own process (Hugging Face Transformers)."""

from modeldock import ModelDock

# from transformers import AutoModelForCausalLM
# model = AutoModelForCausalLM.from_pretrained("your-org/your-model")
model = object()  # stand-in so this file runs without transformers installed

with ModelDock() as dock:
    dock.track_model("my-model", model)
    dock.start()
