"""Drives the real dashboard in Chromium against a real ModelDock server."""

import os
import re
import socket
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from modeldock import ModelDock
from modeldock.adapters.base import Capability, RuntimeAdapter
from modeldock.core.models import ConnectionState, ModelInfo, RuntimeHealth

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect


class Fake(RuntimeAdapter):
    name = "fake"
    description = "Test runtime"
    capabilities = frozenset(Capability)
    loaded = False

    async def health(self) -> RuntimeHealth:
        return RuntimeHealth(
            state=ConnectionState.CONNECTED, checked_at=datetime.now(timezone.utc), version="9.9"
        )

    async def list_models(self) -> list[ModelInfo]:
        return [
            ModelInfo(
                name="tiny-model",
                runtime="fake",
                loaded=self.loaded,
                parameter_size="1B",
                quantization="Q4",
            )
        ]

    async def load_model(self, model: str) -> None:
        self.loaded = True

    async def unload_model(self, model: str) -> None:
        self.loaded = False


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def browser() -> Iterator[Any]:
    with sync_api.sync_playwright() as p:
        path = os.environ.get("MODELDOCK_CHROMIUM")  # lets a machine reuse its own Chromium
        b = p.chromium.launch(executable_path=path) if path else p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def dock(tmp_path: Path) -> Iterator[ModelDock]:
    with ModelDock(
        data_dir=tmp_path, port=free_port(), discover_runtimes=False, monitoring_interval=0.5
    ) as d:
        d.register_adapter(Fake())
        yield d


def open_page(browser: Any, dock: ModelDock, hash_: str = "") -> tuple[Any, list[str]]:
    errors: list[str] = []
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(f"http://127.0.0.1:{dock.settings.port}/{hash_}")
    live = page.get_by_role("status").filter(has_text="Live")
    expect(live).to_be_visible()
    return page, errors


def test_first_launch_without_runtimes_is_helpful_and_honest(browser: Any, tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, port=free_port(), discover_runtimes=False) as d:
        d.start(block=False)
        page, errors = open_page(browser, d)
        expect(page.get_by_text("No models found")).to_be_visible()
        expect(page.get_by_text("Nothing is running")).to_be_visible()
        expect(page.get_by_text("GPU utilization")).to_be_visible()
        # Without telemetry the dashboard says so instead of showing zeros.
        assert "login" not in page.content().lower() and "sign in" not in page.content().lower()
        assert errors == []


def test_navigation_theme_and_settings(browser: Any, dock: ModelDock) -> None:
    dock.start(block=False)
    page, errors = open_page(browser, dock)
    nav = page.get_by_role("navigation", name="Sections")
    for tab in ("models", "workloads", "analytics", "protection", "overview"):
        nav.get_by_role("button", name=tab).click()
        expect(nav.get_by_role("button", name=tab)).to_have_attribute("aria-current", "page")
    page.get_by_role("button", name="Toggle theme").click()
    assert page.evaluate("document.documentElement.dataset.theme") == "light"
    page.reload()
    assert page.evaluate("document.documentElement.dataset.theme") == "light"
    page.get_by_role("button", name="Settings").click()
    page.get_by_label("Polling interval (seconds)").fill("3")
    page.get_by_role("button", name="Save settings").click()
    expect(page.get_by_role("status").filter(has_text="Saved.")).to_be_visible()
    assert dock.settings.monitoring_interval == 3
    assert errors == []


def test_runtime_and_model_controls(browser: Any, dock: ModelDock) -> None:
    dock.start(block=False)
    page, errors = open_page(browser, dock)
    page.get_by_role("button", name="models", exact=True).click()
    page.get_by_role("button", name="Test connection to fake").click()
    expect(page.get_by_text(re.compile(r"Test: OK in \d+ ms, 1 model"))).to_be_visible()
    page.get_by_role("button", name="Inspect fake capabilities").click()
    expect(page.get_by_text("load model", exact=True)).to_be_visible()
    page.keyboard.press("Escape")

    page.get_by_role("button", name="Inspect tiny-model").click()
    page.get_by_role("button", name="Load model").click()
    page.get_by_role("button", name="Unload model").click()
    page.get_by_role("button", name="Confirm unload").click()
    expect(page.get_by_role("button", name="Load model")).to_be_visible()
    page.keyboard.press("Escape")

    page.get_by_role("button", name="Disconnect fake", exact=True).click()
    expect(page.get_by_role("button", name="Inspect tiny-model")).to_have_count(0)
    page.get_by_role("button", name="Connect fake", exact=True).click()
    expect(page.get_by_role("button", name="Inspect tiny-model")).to_be_visible()
    assert errors == []


def test_protection_limits_and_admission_check(browser: Any, dock: ModelDock) -> None:
    dock.start(block=False)
    page, errors = open_page(browser, dock, "#protection")
    page.get_by_label("RAM estimate (GiB)", exact=True).fill("100000")
    page.get_by_role("button", name="Check admission").click()
    expect(page.get_by_text(re.compile("Would (be rejected|wait in the queue)"))).to_be_visible()
    page.get_by_role("button", name="Configure limits").first.click()
    ram = page.get_by_label("RAM budget (%)", exact=True)
    ram.fill("150")
    page.get_by_role("button", name="Save limits").click()
    assert page.evaluate("document.querySelector('[name=max_ram_percent]').validity.rangeOverflow")
    assert dock.settings.resource_policy.max_ram_percent != 150
    ram.fill("70")
    page.get_by_role("button", name="Save limits").click()
    expect(page.get_by_text(re.compile("Limits saved"))).to_be_visible()
    assert dock.settings.resource_policy.max_ram_percent == 70
    assert errors == []


def test_workloads_inspector_cancel_and_analytics(browser: Any, dock: ModelDock) -> None:
    with dock.workload("finished-job", model="tiny-model", runtime="fake") as s:
        s.log("done")
        s.set_tokens(5, 50)
    dock.register_workload("nightly-eval")
    dock.start(block=False)
    page, errors = open_page(browser, dock, "#workloads")
    page.get_by_role("button", name="Inspect finished-job").click()
    expect(page.get_by_text("Session inspector")).to_be_visible()
    expect(page.get_by_text("Execution timeline")).to_be_visible()
    expect(page.get_by_text("Output tokens")).to_be_visible()
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Inspect nightly-eval").click()
    page.get_by_role("button", name="Cancel workload").click()
    expect(page.get_by_role("button", name="Cancel workload")).to_have_count(0)
    page.keyboard.press("Escape")

    page.get_by_role("button", name="analytics", exact=True).click()
    expect(page.get_by_text("Success rate")).to_be_visible()
    expect(page.get_by_role("figure").first).to_be_visible()
    page.get_by_label("Filter by model").select_option("tiny-model")
    expect(page.get_by_text("Workloads", exact=True).first).to_be_visible()
    assert errors == []


def test_layout_holds_on_a_phone(browser: Any, dock: ModelDock) -> None:
    dock.start(block=False)
    page, _ = open_page(browser, dock)
    page.set_viewport_size({"width": 375, "height": 700})
    for tab in ("overview", "models", "workloads", "analytics", "protection"):
        page.evaluate(f"location.hash = '{tab}'")
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), tab


def test_dashboard_reconnects_after_the_server_restarts(browser: Any, tmp_path: Path) -> None:
    port = free_port()
    with ModelDock(data_dir=tmp_path, port=port, discover_runtimes=False) as first:
        first.start(block=False)
        page, _ = open_page(browser, first)
        first.stop()
        expect(page.get_by_role("status").filter(has_text="Disconnected")).to_be_visible(
            timeout=15000
        )
    with ModelDock(data_dir=tmp_path, port=port, discover_runtimes=False) as second:
        second.start(block=False)
        expect(page.get_by_role("status").filter(has_text="Live")).to_be_visible(timeout=30000)
