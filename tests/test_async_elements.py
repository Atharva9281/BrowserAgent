"""
Async unit tests for browser element detection layer.

Tests cover:
1. Cache hit behaviour (Fix 3)
2. Cache miss runs detection (Fix 3)
3. find_element returns None when no strategy succeeds
4. Type action prioritises input fields
5. Click action uses _find_clickable_element
6. _hash_page_state stability (Fix 4): same elements, different page_text → same hash
7. _hash_page_state sensitivity (Fix 4): different elements → different hash
"""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from langgraph_agent.loop_detector import LoopDetector
from browser.element_detector_async import (
    AsyncMultiViewElementDetector,
    DetectedElement,
    DetectionStrategy,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_page(url: str = "https://linear.app/projects") -> MagicMock:
    """Return a minimal Playwright page mock."""
    page = MagicMock()
    page.url = url
    page.accessibility = MagicMock()
    page.accessibility.snapshot = AsyncMock(return_value=None)
    return page


def _make_detector(url: str = "https://linear.app/projects") -> AsyncMultiViewElementDetector:
    return AsyncMultiViewElementDetector(page=_make_page(url), vision_client=None)


def _fake_element(role: str = "button", name: str = "Create") -> DetectedElement:
    return DetectedElement(
        selector=f'role={role}[name="{name}"]',
        role=role,
        name=name,
        position={"x": 10, "y": 10, "width": 80, "height": 30},
        visible=True,
        confidence=0.95,
        strategy=DetectionStrategy.ROLE,
    )


# ---------------------------------------------------------------------------
# Tests: LoopDetector._hash_page_state  (Fix 4)
# ---------------------------------------------------------------------------

class TestLoopDetectorHash:
    def setup_method(self):
        self.ld = LoopDetector()

    def test_hash_stable_with_different_page_text(self):
        """Same interactive elements, different dynamic page_text → same hash."""
        elements = [
            {"text": "Create Project", "role": "button"},
            {"text": "Settings", "role": "link"},
        ]
        base = {
            "current_url": "https://linear.app/projects",
            "page_title": "Projects",
            "interactive_elements": elements,
        }
        state1 = {**base, "page_text": "Updated 2 minutes ago — 42 projects total"}
        state2 = {**base, "page_text": "Updated 7 minutes ago — 43 projects total"}

        assert self.ld._hash_page_state(state1) == self.ld._hash_page_state(state2)

    def test_hash_sensitive_to_different_elements(self):
        """Different interactive element labels → different hash."""
        base = {
            "current_url": "https://linear.app/projects",
            "page_title": "Projects",
            "page_text": "some page text",
        }
        state1 = {**base, "interactive_elements": [{"text": "Create Project", "role": "button"}]}
        state2 = {**base, "interactive_elements": [{"text": "Delete Project", "role": "button"}]}

        assert self.ld._hash_page_state(state1) != self.ld._hash_page_state(state2)

    def test_hash_empty_state(self):
        """Empty state should not raise and should return a string."""
        result = self.ld._hash_page_state({})
        assert isinstance(result, str) and len(result) == 32  # md5 hex length


# ---------------------------------------------------------------------------
# Tests: AsyncMultiViewElementDetector
# ---------------------------------------------------------------------------

class TestAsyncMultiViewElementDetector:

    @pytest.mark.asyncio
    async def test_find_element_returns_none_when_nothing_found(self):
        """find_element returns None when all strategies fail."""
        detector = _make_detector()

        with (
            patch.object(detector, "_find_input_field", new=AsyncMock(return_value=None)),
            patch.object(detector, "_find_clickable_element", new=AsyncMock(return_value=None)),
            patch.object(detector, "_try_strategy", new=AsyncMock(return_value=None)),
            patch("browser.element_detector_async._cache") as mock_cache,
            patch("browser.element_detector_async._monitor") as mock_monitor,
        ):
            mock_cache.get = MagicMock(return_value=None)
            mock_cache.set = MagicMock()
            mock_monitor.record_cache_hit = MagicMock()
            mock_monitor.record_cache_miss = MagicMock()

            result = await detector.find_element("nonexistent button", action_type="click")
            assert result is None

    @pytest.mark.asyncio
    async def test_type_action_prioritises_input_field(self):
        """Type action calls _find_input_field before other strategies."""
        detector = _make_detector()
        fake = _fake_element("textbox", "Project name")

        with (
            patch.object(detector, "_find_input_field", new=AsyncMock(return_value=fake)) as mock_input,
            patch("browser.element_detector_async._cache") as mock_cache,
            patch("browser.element_detector_async._monitor") as mock_monitor,
        ):
            mock_cache.get = MagicMock(return_value=None)
            mock_cache.set = MagicMock()
            mock_monitor.record_cache_hit = MagicMock()
            mock_monitor.record_cache_miss = MagicMock()

            result = await detector.find_element("Project name field", action_type="type")
            mock_input.assert_awaited_once()
            assert result == fake

    @pytest.mark.asyncio
    async def test_click_action_uses_find_clickable(self):
        """Click action calls _find_clickable_element before other strategies."""
        detector = _make_detector()
        fake = _fake_element("button", "Create")

        with (
            patch.object(detector, "_find_clickable_element", new=AsyncMock(return_value=fake)) as mock_click,
            patch("browser.element_detector_async._cache") as mock_cache,
            patch("browser.element_detector_async._monitor") as mock_monitor,
        ):
            mock_cache.get = MagicMock(return_value=None)
            mock_cache.set = MagicMock()
            mock_monitor.record_cache_hit = MagicMock()
            mock_monitor.record_cache_miss = MagicMock()

            result = await detector.find_element("Create button", action_type="click")
            mock_click.assert_awaited_once()
            assert result == fake

    @pytest.mark.asyncio
    async def test_cache_hit_skips_detection(self):
        """A warm cache entry is returned immediately; detection is not invoked."""
        detector = _make_detector()
        cached_elem = _fake_element("button", "Create")

        with (
            patch("browser.element_detector_async._cache") as mock_cache,
            patch("browser.element_detector_async._monitor") as mock_monitor,
            patch.object(detector, "_find_clickable_element", new=AsyncMock()) as mock_click,
        ):
            mock_cache.get = MagicMock(return_value=cached_elem)
            mock_cache.set = MagicMock()
            mock_monitor.record_cache_hit = MagicMock()
            mock_monitor.record_cache_miss = MagicMock()

            result = await detector.find_element("Create button", action_type="click")

            mock_cache.get.assert_called_once()
            mock_monitor.record_cache_hit.assert_called_once()
            mock_monitor.record_cache_miss.assert_not_called()
            mock_click.assert_not_awaited()
            assert result == cached_elem

    @pytest.mark.asyncio
    async def test_cache_miss_runs_detection_and_stores_result(self):
        """A cold cache runs detection and stores the result."""
        detector = _make_detector()
        fake = _fake_element("button", "Create")

        with (
            patch("browser.element_detector_async._cache") as mock_cache,
            patch("browser.element_detector_async._monitor") as mock_monitor,
            patch.object(detector, "_find_clickable_element", new=AsyncMock(return_value=fake)),
        ):
            mock_cache.get = MagicMock(return_value=None)
            mock_cache.set = MagicMock()
            mock_monitor.record_cache_hit = MagicMock()
            mock_monitor.record_cache_miss = MagicMock()

            result = await detector.find_element("Create button", action_type="click")

            mock_monitor.record_cache_miss.assert_called_once()
            mock_monitor.record_cache_hit.assert_not_called()
            # Result should be stored in cache
            mock_cache.set.assert_called_once()
            set_args = mock_cache.set.call_args
            assert set_args[0][1] == fake  # second positional arg is the element
            assert result == fake
