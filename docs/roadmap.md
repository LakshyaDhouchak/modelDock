# Roadmap

ModelDock 1.0 does what this documentation describes. The items below are **not implemented**
and are not claimed anywhere in the product. They are listed so you know what to expect, not as
promises with dates.

## Under consideration

| Item | Notes |
|---|---|
| AMD, Intel and Apple GPU providers | The `GpuProvider` protocol already exists; you can [add one yourself](hardware.md#adding-another-gpu-vendor) today. |
| Richer per-process GPU attribution | Limited by what each vendor's driver reports |
| Additional runtimes via a plugin entry point | Today, use `dock.register_adapter(...)` |
| Sharing one queue across several processes | Today, limits are per `ModelDock` object |
| Export of analytics as CSV | Today, use the JSON API or the chart tables |

## Deliberately out of scope

| Item | Why |
|---|---|
| Remote or multi-user access | Requires real authentication and authorisation; ModelDock is a single-user local tool. Use an SSH tunnel. |
| Killing or throttling processes ModelDock did not start | Too easy to destroy someone's work; violates "no silent action" |
| Cancelling external requests inside runtimes | Runtimes expose no safe, consistent API for it |
| Cloud sync or hosted dashboard | Conflicts with local-first |
| Usage telemetry | ModelDock will not phone home |

## Suggesting something

Open an issue describing the problem you are trying to solve, not only the feature. Proposals
that keep ModelDock local-first and honest about its data are the most likely to be accepted.
