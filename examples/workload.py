"""Record a managed workload with real timings and token counts."""

from modeldock import ModelDock

with ModelDock() as dock:
    dock.start(block=False)
    with dock.workload("demo", runtime="ollama", model="your-model:tag", request_id="job-1") as s:
        s.log("starting")
        s.check_cancelled()  # call between steps so cancellation can take effect
        s.first_token()  # call when your first token arrives
        s.set_tokens(input_tokens=12, output_tokens=40)  # use your runtime's real counts
    print(dock.workloads()[-1].model_dump_json(indent=2))
