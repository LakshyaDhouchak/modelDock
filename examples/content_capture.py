"""Opt in to storing prompt text. Off by default; stored redacted; deletable."""

from modeldock import ModelDock

with ModelDock(capture_content=True) as dock:
    with dock.workload("chat") as s:
        s.record_content(
            prompt="Summarise this file", response="..."
        )  # ignored when capture is off
    dock.purge_data("content")  # remove it again
