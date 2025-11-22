"""
Unit tests for the async multi-view element detector.

These tests focus on the strategy orchestration and text/role parsing helpers
that do not require a real Playwright browser instance.
"""

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from browser.element_detector_async import (
    AsyncMultiViewElementDetector,
    DetectionStrategy,
    DetectedElement,
)


def test_detector_initialization():
    detector = AsyncMultiViewElementDetector(page=None, vision_client=None)
    
    assert detector.page is None
    assert detector.vision_client is None


def test_parse_description_extracts_hints():
    detector = AsyncMultiViewElementDetector(page=None, vision_client=None)
    
    role_hints, name_hints = detector._parse_description("Create Project button")
    
    assert "button" in role_hints
    assert any("Create" in hint for hint in name_hints)


def test_extract_keywords_prioritizes_phrases():
    detector = AsyncMultiViewElementDetector(page=None, vision_client=None)
    
    keywords = detector._extract_keywords("Create Urgent Project button")
    
    assert any("Create Urgent" in kw for kw in keywords)
    assert "Project" in keywords


def test_build_selector_from_accessibility_node():
    detector = AsyncMultiViewElementDetector(page=None, vision_client=None)
    
    selector = detector._build_selector_from_a11y({"role": "button", "name": "Submit"})
    
    assert selector == 'button[name="Submit"i]'


def test_find_element_uses_strategies_until_success(monkeypatch):
    detector = AsyncMultiViewElementDetector(page=None, vision_client=None)
    calls = []
    
    async def fake_try(self, strategy, description):
        calls.append(strategy)
        if strategy == DetectionStrategy.TEXT:
            return DetectedElement(
                selector="text=Submit",
                role="button",
                name="Submit",
                position={"x": 0, "y": 0, "width": 10, "height": 5},
                visible=True,
                confidence=0.9,
                strategy=strategy
            )
        return None
    
    monkeypatch.setattr(
        AsyncMultiViewElementDetector,
        "_try_strategy",
        fake_try,
        raising=False
    )
    
    result = asyncio.run(detector.find_element("Submit button"))
    
    assert result is not None
    assert result.selector == "text=Submit"
    assert calls[:2] == [DetectionStrategy.ACCESSIBILITY, DetectionStrategy.TEXT]
