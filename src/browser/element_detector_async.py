"""
Async Multi-View Element Detection - Production-Grade Element Finding

Async version to work with async Playwright and fix greenlet errors.
"""

import re
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse
from playwright.async_api import Page

# Add src/ to path so optimization and observability modules are importable
sys.path.insert(0, str(Path(__file__).parent.parent))
from optimization.cache import AgentCache, get_cache
from observability.performance_monitor import get_performance_monitor

_cache = get_cache()
_monitor = get_performance_monitor()


class DetectionStrategy(Enum):
    """Element detection strategies in priority order"""
    ACCESSIBILITY = "accessibility"
    TEXT = "text"
    ROLE = "role"


@dataclass
class DetectedElement:
    """Standardized element representation across all strategies"""
    selector: str
    role: str
    name: str
    position: dict
    visible: bool
    confidence: float
    strategy: DetectionStrategy


class AsyncMultiViewElementDetector:
    """
    Production-grade ASYNC element detection using cascading strategies.
    
    Tries multiple strategies in order of reliability:
    - Accessibility tree (semantic, reliable)
    - Text content (fast, works for labeled elements)
    - Role-based (ARIA roles)
    
    Stops at first successful detection with confidence > 0.7.
    """
    
    def __init__(self, page: Page, vision_client: Optional[Any] = None):
        """
        Args:
            page: Async Playwright page object
            vision_client: Optional vision AI client (Gemini)
        """
        self.page = page
        self.vision_client = vision_client
    
    async def find_element(
        self,
        description: str,
        strategies: Optional[list[DetectionStrategy]] = None,
        action_type: Optional[str] = None
    ) -> Optional[DetectedElement]:
        """
        Find element using cascading strategies (ASYNC).

        Results are cached by (url, description, action_type) with TTL=3s to
        avoid redundant Playwright API calls within the same page state.

        Args:
            description: Natural language description
                Examples: "Create Project button", "email input field"
            strategies: Optional list to override default order
            action_type: Type of action ('click', 'type', etc.) - helps prioritize

        Returns:
            DetectedElement if found with confidence > 0.7, else None
        """
        _parsed = urlparse(self.page.url)
        url_key = _parsed.netloc + _parsed.path
        cache_key = AgentCache.generate_key("elem", url_key, description, action_type or "")
        cached = _cache.get(cache_key)
        if cached is not None:
            _monitor.record_cache_hit()
            print(f"\n🔍 Cache HIT: '{description[:50]}'")
            return cached
        _monitor.record_cache_miss()

        result = await self._find_element_impl(description, strategies, action_type)
        if result is not None:
            _cache.set(cache_key, result, ttl=10.0)
        return result

    async def _find_element_impl(
        self,
        description: str,
        strategies: Optional[list[DetectionStrategy]] = None,
        action_type: Optional[str] = None
    ) -> Optional[DetectedElement]:
        """Internal detection logic (no caching)."""
        if strategies is None:
            strategies = [
                DetectionStrategy.ACCESSIBILITY,
                DetectionStrategy.TEXT,
                DetectionStrategy.ROLE
            ]

        print(f"\n🔍 Finding: '{description}' (action: {action_type})")

        # SPECIAL HANDLING: For 'type' actions, prioritize input fields
        if action_type == 'type':
            print("   🎯 Type action detected - prioritizing input/textbox elements")
            input_element = await self._find_input_field(description)
            if input_element:
                print(f"   ✅ Found input field: {input_element.role} - {input_element.name}")
                return input_element
            print("   ⚠️  No input field found, trying general strategies...")

        # SPECIAL HANDLING: For 'click' actions, prioritize clickable elements (buttons, links)
        if action_type == 'click':
            print("   🎯 Click action detected - prioritizing buttons/links")
            clickable_element = await self._find_clickable_element(description)
            if clickable_element:
                print(f"   ✅ Found clickable: {clickable_element.role} - {clickable_element.name}")
                return clickable_element
            print("   ⚠️  No specific clickable found, trying general strategies...")

        for strategy in strategies:
            try:
                print(f"   Trying {strategy.value}...")
                element = await self._try_strategy(strategy, description)

                if element and element.confidence > 0.7:
                    print(f"   ✅ Found with {strategy.value} (confidence: {element.confidence:.2f})")
                    print(f"      Role: {element.role}, Name: {element.name}")
                    return element
                elif element:
                    print(f"   ⚠️  Found but low confidence: {element.confidence:.2f}")

            except Exception as e:
                print(f"   ❌ {strategy.value} failed: {str(e)[:80]}")
                continue

        print(f"   ❌ Not found with any strategy")
        return None
    
    async def _try_strategy(
        self,
        strategy: DetectionStrategy,
        description: str
    ) -> Optional[DetectedElement]:
        """Execute a specific detection strategy - ASYNC"""
        if strategy == DetectionStrategy.ACCESSIBILITY:
            return await self._find_by_accessibility(description)
        elif strategy == DetectionStrategy.TEXT:
            return await self._find_by_text(description)
        elif strategy == DetectionStrategy.ROLE:
            return await self._find_by_role(description)
        return None
    
    async def _find_by_accessibility(self, description: str) -> Optional[DetectedElement]:
        """
        STRATEGY 1: Accessibility Tree (Most Reliable) - ASYNC

        Uses Playwright's accessibility snapshot to find elements
        by semantic role and accessible name.

        The snapshot is cached for 4 seconds so that multiple find_element
        calls within the same agent step (click + type) only fetch it once.
        """
        try:
            import time
            now = time.time()
            if not hasattr(self, '_a11y_cache') or (now - self._a11y_cache_time) > 15.0:
                self._a11y_cache = await self.page.accessibility.snapshot()
                self._a11y_cache_time = now
            snapshot = self._a11y_cache
            if not snapshot:
                return None
            
            role_hints, name_hints = self._parse_description(description)
            element_info = self._search_a11y_tree(snapshot, role_hints, name_hints)
            
            if not element_info:
                return None
            
            selector = self._build_selector_from_a11y(element_info)
            if not selector:
                return None
            
            locator = self.page.locator(selector).first
            
            # Check visibility - ASYNC
            is_visible = await locator.is_visible()
            if not is_visible:
                return None
            
            # Get bounding box - ASYNC
            box = await locator.bounding_box()
            if not box:
                return None
            
            return DetectedElement(
                selector=selector,
                role=element_info.get('role', 'unknown'),
                name=element_info.get('name', ''),
                position=box,
                visible=True,
                confidence=0.95,
                strategy=DetectionStrategy.ACCESSIBILITY
            )
            
        except Exception as e:
            raise Exception(f"Accessibility detection failed: {e}")
    
    def _parse_description(self, description: str) -> tuple[list[str], list[str]]:
        """
        Parse natural language into role and name hints.
        
        Examples:
            "Create Project button" -> (['button'], ['Create Project', 'Create'])
            "email input" -> (['textbox'], ['email'])
        """
        desc_lower = description.lower()
        
        role_keywords = {
            'button': ['button', 'btn'],
            'link': ['link', 'anchor'],
            'textbox': ['input', 'field', 'textbox'],
            'checkbox': ['checkbox'],
            'combobox': ['dropdown', 'select'],
            'menuitem': ['menu'],
        }
        
        role_hints = []
        for role, keywords in role_keywords.items():
            if any(kw in desc_lower for kw in keywords):
                role_hints.append(role)
        
        words = description.split()
        name_hints = []
        
        for word in words:
            is_role = any(
                word.lower() in kw
                for keywords in role_keywords.values()
                for kw in keywords
            )
            if not is_role and len(word) > 2:
                name_hints.append(word)
        
        if name_hints:
            name_hints.insert(0, ' '.join(name_hints))
        
        return role_hints, name_hints
    
    def _search_a11y_tree(
        self,
        node: dict,
        role_hints: list[str],
        name_hints: list[str],
        depth: int = 0
    ) -> Optional[dict]:
        """Recursively search accessibility tree"""
        if depth > 50:
            return None
        
        node_role = node.get('role', '').lower()
        node_name = node.get('name', '').lower()
        
        role_match = not role_hints or any(
            hint.lower() in node_role for hint in role_hints
        )
        
        name_match = any(
            hint.lower() in node_name for hint in name_hints
        )
        
        if role_match and name_match:
            return node
        
        for child in node.get('children', []):
            result = self._search_a11y_tree(child, role_hints, name_hints, depth + 1)
            if result:
                return result
        
        return None
    
    def _build_selector_from_a11y(self, element_info: dict) -> str:
        """Build Playwright selector from a11y info"""
        role = element_info.get('role', '')
        name = element_info.get('name', '')
        
        if role and name:
            safe_name = name.replace('"', '\\"')
            return f'{role}[name="{safe_name}"i]'
        elif role:
            return role
        elif name:
            safe_name = name.replace('"', '\\"')
            return f'text="{safe_name}"i'
        return ''
    
    async def _find_by_text(self, description: str) -> Optional[DetectedElement]:
        """
        STRATEGY 2: Text Content (Fast Fallback) - ASYNC
        
        Find elements by visible text content.
        Fast and works well for labeled buttons/links.
        """
        keywords = self._extract_keywords(description)
        
        for keyword in keywords:
            try:
                locator = self.page.get_by_text(keyword, exact=False)
                
                # Count - ASYNC
                count = await locator.count()
                
                if count > 0:
                    # Check visibility - ASYNC
                    is_visible = await locator.first.is_visible()
                    
                    if is_visible:
                        # Get bounding box - ASYNC
                        box = await locator.first.bounding_box()
                        
                        if box:
                            return DetectedElement(
                                selector=f'text={keyword}',
                                role='text',
                                name=keyword,
                                position=box,
                                visible=True,
                                confidence=0.85,
                                strategy=DetectionStrategy.TEXT
                            )
            except Exception:
                continue
        
        return None
    
    async def _find_by_role(self, description: str) -> Optional[DetectedElement]:
        """
        STRATEGY 3: ARIA Role Matching - ASYNC
        
        Find by role + name using Playwright's get_by_role
        """
        desc_lower = description.lower()
        
        # Map keywords to ARIA roles
        role_map = {
            'button': 'button',
            'link': 'link',
            'input': 'textbox',
            'field': 'textbox',
            'checkbox': 'checkbox',
            'dropdown': 'combobox',
            'menu': 'menuitem',
            'option': 'option'
        }
        
        for keyword, role in role_map.items():
            if keyword in desc_lower:
                # Extract potential name
                words = description.split()
                name_words = [w for w in words if w.lower() != keyword]
                name = ' '.join(name_words).strip()
                
                if name:
                    try:
                        locator = self.page.get_by_role(role, name=name)
                        
                        # Count - ASYNC
                        count = await locator.count()
                        
                        if count > 0:
                            # Check visibility - ASYNC
                            is_visible = await locator.first.is_visible()
                            
                            if is_visible:
                                # Get bounding box - ASYNC
                                box = await locator.first.bounding_box()
                                
                                if box:
                                    return DetectedElement(
                                        selector=f'role={role}[name="{name}"]',
                                        role=role,
                                        name=name,
                                        position=box,
                                        visible=True,
                                        confidence=0.90,
                                        strategy=DetectionStrategy.ROLE
                                    )
                    except Exception:
                        continue
        
        return None
    
    async def _find_input_field(self, description: str) -> Optional[DetectedElement]:
        """
        SPECIAL: Find input/textbox field specifically for typing actions.
        
        Prioritizes actual input fields over text labels.
        """
        keywords = self._extract_keywords(description)
        
        for keyword in keywords:
            # Try 1: Textbox role with matching accessible name
            try:
                locator = self.page.get_by_role('textbox', name=keyword)
                count = await locator.count()
                
                if count > 0:
                    is_visible = await locator.first.is_visible()
                    if is_visible:
                        box = await locator.first.bounding_box()
                        if box:
                            print(f"      Found via role=textbox[name={keyword}]")
                            return DetectedElement(
                                selector=f'role=textbox[name="{keyword}"]',
                                role='textbox',
                                name=keyword,
                                position=box,
                                visible=True,
                                confidence=0.95,
                                strategy=DetectionStrategy.ACCESSIBILITY
                            )
            except Exception:
                pass
            
            # Try 2: Input with placeholder matching keyword
            try:
                locator = self.page.locator(f'input[placeholder*="{keyword}" i]')
                count = await locator.count()
                
                if count > 0:
                    is_visible = await locator.first.is_visible()
                    if is_visible:
                        box = await locator.first.bounding_box()
                        if box:
                            print(f"      Found via input[placeholder*={keyword}]")
                            return DetectedElement(
                                selector=f'input[placeholder*="{keyword}" i]',
                                role='input',
                                name=keyword,
                                position=box,
                                visible=True,
                                confidence=0.90,
                                strategy=DetectionStrategy.TEXT
                            )
            except Exception:
                pass
            
            # Try 3: Any input/textarea near text containing keyword
            try:
                locator = self.page.locator(f'input:visible, textarea:visible')
                count = await locator.count()
                
                for i in range(min(count, 5)):  # Check first 5 visible inputs
                    try:
                        elem = locator.nth(i)
                        placeholder = await elem.get_attribute('placeholder') or ''
                        aria_label = await elem.get_attribute('aria-label') or ''
                        name_attr = await elem.get_attribute('name') or ''
                        
                        if (keyword.lower() in placeholder.lower() or 
                            keyword.lower() in aria_label.lower() or
                            keyword.lower() in name_attr.lower()):
                            
                            box = await elem.bounding_box()
                            if box:
                                print(f"      Found input with matching attribute")
                                return DetectedElement(
                                    selector=f'input >> nth={i}',
                                    role='input',
                                    name=keyword,
                                    position=box,
                                    visible=True,
                                    confidence=0.85,
                                    strategy=DetectionStrategy.TEXT
                                )
                    except Exception:
                        continue
            except Exception:
                pass
        
        return None
    
    async def _find_clickable_element(self, description: str) -> Optional[DetectedElement]:
        """
        SPECIAL: Find clickable elements (buttons, links) specifically for click actions.
        
        Prioritizes actual interactive elements over text labels.
        
        Strategy:
        1. Try button role with matching name (most reliable)
        2. Try link role with matching name
        3. Try button/a selectors with text content
        4. Look for elements with click handlers
        """
        keywords = self._extract_keywords(description)

        desc_lower = description.lower()

        # Try -2 (EARLIEST): Primary-keyword pre-pass.
        # Gemini appends context like "...in the left sidebar under the TrialAgent team
        # section", which _extract_keywords turns into 2-word phrases such as
        # "TrialAgent team" — tried *before* "Projects" as a button/link.
        # This pre-pass extracts the real element name (words before the first
        # positional preposition) and tries it as a link or button first, so the
        # context words can never hijack the match.
        primary = self._extract_primary_keyword(description)
        if primary and primary.lower() not in {'', desc_lower}:
            # Try as link first when the description contains the word "link"
            if 'link' in desc_lower:
                try:
                    loc = self.page.get_by_role('link', name=primary)
                    if await loc.count() > 0 and await loc.first.is_visible():
                        box = await loc.first.bounding_box()
                        if box:
                            print(f"      Found via role=link[name={primary}] (primary kw)")
                            return DetectedElement(
                                selector=f'role=link[name="{primary}"]',
                                role='link',
                                name=primary,
                                position=box,
                                visible=True,
                                confidence=0.95,
                                strategy=DetectionStrategy.ROLE
                            )
                except Exception:
                    pass
            # Also try as button
            try:
                loc = self.page.get_by_role('button', name=primary)
                if await loc.count() > 0 and await loc.first.is_visible():
                    box = await loc.first.bounding_box()
                    if box:
                        print(f"      Found via role=button[name={primary}] (primary kw)")
                        return DetectedElement(
                            selector=f'role=button[name="{primary}"]',
                            role='button',
                            name=primary,
                            position=box,
                            visible=True,
                            confidence=0.95,
                            strategy=DetectionStrategy.ROLE
                        )
            except Exception:
                pass

        # Try -1 (FIRST): Visible dropdown option / list item.
        # MUST come before the combobox pre-check: descriptions like
        # "Completed option in the status dropdown" contain "dropdown", which
        # triggers the combobox check and returns the combobox handle via partial
        # name match on "status" — making the option check below unreachable.
        # Uses [role="option"]:has-text() — same CSS proven in _detect_open_dropdowns.
        if 'option' in desc_lower:
            for keyword in keywords:
                try:
                    loc = self.page.locator(f'[role="option"]:has-text("{keyword}")')
                    if await loc.count() > 0 and await loc.first.is_visible():
                        box = await loc.first.bounding_box()
                        if box:
                            print(f"      Found via [role=option]:has-text({keyword})")
                            return DetectedElement(
                                selector=f'[role="option"]:has-text("{keyword}")',
                                role='option',
                                name=keyword,
                                position=box,
                                visible=True,
                                confidence=0.95,
                                strategy=DetectionStrategy.ROLE
                            )
                except Exception:
                    pass
                try:
                    loc = self.page.get_by_role('option', name=keyword)
                    if await loc.count() > 0 and await loc.first.is_visible():
                        box = await loc.first.bounding_box()
                        if box:
                            print(f"      Found via role=option[name={keyword}]")
                            return DetectedElement(
                                selector=f'[role="option"]:has-text("{keyword}")',
                                role='option',
                                name=keyword,
                                position=box,
                                visible=True,
                                confidence=0.95,
                                strategy=DetectionStrategy.ROLE
                            )
                except Exception:
                    pass
            # 'option' was in description but no visible option matched; fall through

        # Try 0: Combobox role FIRST — must come before button matching.
        # Comboboxes are clickable interactive elements but are NOT buttons.
        # Without this, broad button fuzzy-matching finds the wrong element
        # (e.g., "Change project teams" button instead of "Change project status" combobox).
        # Guard: skip when 'option' is in the description — the option pre-check above
        # already ran and we don't want to return the closed combobox handle here.
        if ('combobox' in desc_lower or 'dropdown' in desc_lower or 'select' in desc_lower) and 'option' not in desc_lower:
            # Build the combobox name by stripping the type hint words from the description
            combobox_name = description
            for strip_word in ['combobox', 'dropdown', 'select', 'button', 'field']:
                combobox_name = combobox_name.replace(strip_word, '').strip()
            # Strip [N] index references Gemini appends (e.g. "[105]") — these are
            # NOT part of the accessible name and cause exact-match lookups to fail.
            combobox_name = re.sub(r'\s*\[\d+\]', '', combobox_name).strip()
            # Also remove bare [N] tokens from keywords so the partial-match fallback
            # can't re-introduce a wrong short name via a number-only keyword.
            clean_keywords = [
                re.sub(r'\s*\[\d+\]', '', k).strip()
                for k in keywords
                if not re.fullmatch(r'\[\d+\]', k.strip())
            ]
            combobox_candidates = [combobox_name] + clean_keywords
            for candidate in combobox_candidates:
                if not candidate:
                    continue
                try:
                    locator = self.page.get_by_role('combobox', name=candidate)
                    count = await locator.count()
                    if count > 0:
                        is_visible = await locator.first.is_visible()
                        if is_visible:
                            box = await locator.first.bounding_box()
                            if box:
                                print(f"      Found via role=combobox[name={candidate}]")
                                return DetectedElement(
                                    selector=f'role=combobox[name="{candidate}"]',
                                    role='combobox',
                                    name=candidate,
                                    position=box,
                                    visible=True,
                                    confidence=0.95,
                                    strategy=DetectionStrategy.ROLE
                                )
                except Exception:
                    pass

        # Try 0.5: Option role — for selecting items from an open listbox/dropdown.
        # Must come before button matching so "Completed", "Backlog", etc. resolve
        # to the correct list option rather than a same-named button elsewhere.
        for keyword in keywords:
            try:
                locator = self.page.get_by_role('option', name=keyword)
                count = await locator.count()
                if count > 0:
                    is_visible = await locator.first.is_visible()
                    if is_visible:
                        box = await locator.first.bounding_box()
                        if box:
                            print(f"      Found via role=option[name={keyword}]")
                            return DetectedElement(
                                selector=f'role=option[name="{keyword}"]',
                                role='option',
                                name=keyword,
                                position=box,
                                visible=True,
                                confidence=0.95,
                                strategy=DetectionStrategy.ROLE
                            )
            except Exception:
                pass

        for keyword in keywords:
            # Try 1: Button role with matching accessible name (BEST)
            try:
                locator = self.page.get_by_role('button', name=keyword)
                count = await locator.count()

                if count > 0:
                    is_visible = await locator.first.is_visible()
                    if is_visible:
                        box = await locator.first.bounding_box()
                        if box:
                            print(f"      Found via role=button[name={keyword}]")
                            return DetectedElement(
                                selector=f'role=button[name="{keyword}"]',
                                role='button',
                                name=keyword,
                                position=box,
                                visible=True,
                                confidence=0.95,
                                strategy=DetectionStrategy.ROLE
                            )
            except Exception:
                pass

            # Try 2: Link role with matching accessible name
            try:
                locator = self.page.get_by_role('link', name=keyword)
                count = await locator.count()
                
                if count > 0:
                    is_visible = await locator.first.is_visible()
                    if is_visible:
                        box = await locator.first.bounding_box()
                        if box:
                            print(f"      Found via role=link[name={keyword}]")
                            return DetectedElement(
                                selector=f'role=link[name="{keyword}"]',
                                role='link',
                                name=keyword,
                                position=box,
                                visible=True,
                                confidence=0.95,
                                strategy=DetectionStrategy.ROLE
                            )
            except Exception:
                pass
            
            # Try 3: Button selector with text content (case-insensitive)
            try:
                locator = self.page.locator(f'button:has-text("{keyword}")')
                count = await locator.count()
                
                if count > 0:
                    is_visible = await locator.first.is_visible()
                    if is_visible:
                        box = await locator.first.bounding_box()
                        if box:
                            print(f"      Found via button:has-text({keyword})")
                            return DetectedElement(
                                selector=f'button:has-text("{keyword}")',
                                role='button',
                                name=keyword,
                                position=box,
                                visible=True,
                                confidence=0.90,
                                strategy=DetectionStrategy.TEXT
                            )
            except Exception:
                pass
            
            # Try 4: Link/anchor selector with text content
            try:
                locator = self.page.locator(f'a:has-text("{keyword}")')
                count = await locator.count()
                
                if count > 0:
                    is_visible = await locator.first.is_visible()
                    if is_visible:
                        box = await locator.first.bounding_box()
                        if box:
                            print(f"      Found via a:has-text({keyword})")
                            return DetectedElement(
                                selector=f'a:has-text("{keyword}")',
                                role='link',
                                name=keyword,
                                position=box,
                                visible=True,
                                confidence=0.90,
                                strategy=DetectionStrategy.TEXT
                            )
            except Exception:
                pass
            
            # Try 5: Any clickable element (button, a, [role=button], [role=link])
            try:
                locator = self.page.locator(f'button:has-text("{keyword}"), a:has-text("{keyword}"), [role=button]:has-text("{keyword}"), [role=link]:has-text("{keyword}")')
                count = await locator.count()
                
                if count > 0:
                    is_visible = await locator.first.is_visible()
                    if is_visible:
                        box = await locator.first.bounding_box()
                        if box:
                            print(f"      Found clickable element with text={keyword}")
                            return DetectedElement(
                                selector=f'button:has-text("{keyword}"), a:has-text("{keyword}")',
                                role='clickable',
                                name=keyword,
                                position=box,
                                visible=True,
                                confidence=0.85,
                                strategy=DetectionStrategy.TEXT
                            )
            except Exception:
                pass
        
        return None
    
    def _extract_primary_keyword(self, description: str) -> str:
        """Return the primary element name from a description.

        Strips [N] index tokens, then collects words up to the first
        positional preposition ("in", "under", "on", …).  Stop-words and
        element-type hints ("button", "link", …) are excluded so only the
        meaningful name remains.

        Examples:
            "Projects link [18] in the sidebar"   → "Projects"
            "Create project button under toolbar" → "Create project"
            "Add filter button [29]"              → "Add filter"
        """
        positional = {'in', 'under', 'on', 'at', 'near', 'of', 'from',
                      'with', 'next', 'beside', 'below', 'above', 'inside',
                      'within', 'beside'}
        type_hints = {'button', 'link', 'field', 'input', 'icon', 'the',
                      'a', 'an'}
        # Strip [N] tokens
        cleaned = re.sub(r'\s*\[\d+\]', '', description).strip()
        primary_words = []
        for word in cleaned.split():
            if word.lower() in positional:
                break
            if word.lower() not in type_hints and len(word) > 1:
                primary_words.append(word)
        return ' '.join(primary_words).strip()

    def _extract_keywords(self, description: str) -> list[str]:
        """Extract searchable keywords from description"""
        stop_words = {
            'the', 'a', 'an', 'in', 'on', 'at', 'to', 'for',
            'button', 'link', 'field', 'input'
        }
        
        words = description.split()
        keywords = []
        
        # Add 2-word phrases
        for i in range(len(words) - 1):
            phrase = f"{words[i]} {words[i+1]}"
            if all(w.lower() not in stop_words for w in [words[i], words[i+1]]):
                keywords.insert(0, phrase)
        
        # Add single words
        for word in words:
            if word.lower() not in stop_words and len(word) > 2:
                keywords.append(word)
        
        return keywords
