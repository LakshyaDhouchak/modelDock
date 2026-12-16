"""Keep your own workloads inside memory budgets, and ask what would happen first."""

from modeldock import ModelDock, ResourcePolicy

GIB = 1024**3
policy = ResourcePolicy(max_concurrent_workloads=1, max_ram_percent=75, max_vram_percent=80)

with ModelDock(resource_policy=policy, port=8765) as dock:
    dock.start(block=False)
    print(dock.check_admission(ram_estimate=2 * GIB, vram_estimate=4 * GIB))
    with dock.workload("batch-eval", vram_estimate=4 * GIB, timeout=120) as session:
        session.log("admitted")
        session.check_cancelled()
