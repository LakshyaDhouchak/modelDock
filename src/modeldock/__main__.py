"""``python -m modeldock`` starts the dashboard. The Python SDK is the primary interface."""

import argparse

from modeldock import ModelDock, __version__


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m modeldock", description="Start ModelDock.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", default=None, help="Where ModelDock keeps its data.")
    parser.add_argument("--no-open", action="store_true", help="Do not open a browser tab.")
    parser.add_argument("--version", action="version", version=f"modeldock {__version__}")
    args = parser.parse_args(argv)
    options: dict[str, object] = {"port": args.port}
    if args.data_dir:
        options["data_dir"] = args.data_dir
    dock = ModelDock(**options)  # type: ignore[arg-type]
    print(f"ModelDock {__version__} on {dock.url} (Ctrl+C to stop)")
    dock.start(open_browser=not args.no_open)


if __name__ == "__main__":
    main()
