# Critical Bugs Preventing Agent from Working

## 🔴 CRITICAL BUG #1: Element Detection Not Implemented
**File**: `src/browser/controller.py:286`
**Severity**: CRITICAL - Breaks core functionality

### Issue
The `annotate_and_capture_clean()` function hardcodes `bboxes = []` instead of extracting interactive elements from the page.

```python
# Line 286 - WRONG
bboxes = []
```

### Impact
- Agent sees "No elements detected" for every page
- AI cannot decide which elements to click
- AI marks goals as "done" immediately without taking actions
- Entire automation workflow fails

### Root Cause
The element extraction logic was never implemented. The function has a comment saying "Use accessibility tree" but just sets `bboxes` to empty list.

### Fix Required
Implement accessibility tree element extraction to populate `bboxes` with interactive elements (buttons, links, inputs):

```python
# Line 286 - CORRECT
bboxes = self._extract_interactive_elements()
```

Add method:
```python
def _extract_interactive_elements(self) -> List[Dict]:
    """Extract interactive elements from accessibility tree"""
    if not self.page:
        return []
    
    try:
        snapshot = self.page.accessibility.snapshot()
        if not snapshot:
            return []
        
        bboxes = []
        index = 0
        
        def traverse(node, depth=0):
            nonlocal index
            if depth > 50:
                return
            
            role = node.get('role', '').lower()
            name = node.get('name', '')
            
            # Interactive roles
            if role in ['button', 'link', 'textbox', 'checkbox', 'combobox', 'menuitem', 'tab']:
                # Try to get bounding box
                try:
                    if role and name:
                        selector = f'{role}[name="{name}"i]'
                        locator = self.page.locator(selector).first
                        if locator.is_visible():
                            box = locator.bounding_box()
                            if box:
                                bboxes.append({
                                    'index': index,
                                    'type': role,
                                    'text': name,
                                    'x': box['x'],
                                    'y': box['y'],
                                    'width': box['width'],
                                    'height': box['height'],
                                    'centerX': box['x'] + box['width'] / 2,
                                    'centerY': box['y'] + box['height'] / 2,
                                    'selector': selector
                                })
                                index += 1
                except:
                    pass
            
            for child in node.get('children', []):
                traverse(child, depth + 1)
        
        traverse(snapshot)
        return bboxes
        
    except Exception as e:
        print(f"Element extraction failed: {e}")
        return []
```

---

## 🟡 BUG #2: Wrong Import Path in Error Recovery
**File**: `src/langgraph_agent/error_recovery.py:117`
**Severity**: HIGH - Breaks error recovery

### Issue
```python
from src_v2.browser.element_detector import MultiViewElementDetector
```

Should be:
```python
from browser.element_detector import MultiViewElementDetector
```

### Impact
- Error recovery fails when trying to scroll to elements
- Agent cannot recover from "element not found" errors

### Fix
Change line 117 to use relative import matching the rest of the codebase.

---

## ✅ FIXED BUG #3: Wrong Import in Validator Node
**File**: `src/langgraph_agent/nodes/validator_node.py:14`
**Status**: FIXED

Changed from:
```python
from src.langgraph_agent.nodes.browser_nodes import _browser_controller
```

To:
```python
from .browser_nodes import _browser_controller
```

---

## ✅ FIXED BUG #4: Wrong Import in Error Handler
**File**: `src/langgraph_agent/nodes/error_handler.py:33`
**Status**: FIXED

Changed from:
```python
from src_v2.langgraph_agent.nodes.browser_nodes import _browser_controller
```

To:
```python
from .browser_nodes import _browser_controller
```

---

## 🔵 ARCHITECTURAL ISSUE: Greenlet Threading Errors
**Multiple Files**: Playwright/asyncio interaction
**Severity**: MEDIUM - Causes warnings but doesn't break functionality

### Issue
```
greenlet.error: cannot switch to a different thread
```

### Cause
Mixing sync Playwright API with asyncio in LangGraph nodes.

### Impact
- Warning spam in console
- Potential cleanup failures
- Navigation errors (non-critical)

### Recommendation
Either:
1. Use async Playwright API throughout (`async_playwright`)
2. OR run all browser operations in sync mode (remove async/await from nodes)

Currently mixing both which causes greenlet conflicts.

---

## Summary

### Must Fix (Blocking)
1. **Element detection** (controller.py:286) - Without this, agent cannot work at all

### Should Fix (High Priority)
2. **Error recovery import** (error_recovery.py:117) - Prevents recovery mechanisms

### Nice to Fix (Low Priority)
3. **Greenlet warnings** - Annoying but not blocking

### Test After Fixes
Run with: `python3 src/agent.py` and task "create a project named TestProject in linear"

Expected behavior:
- Agent should see 10+ interactive elements
- Agent should click "Projects" or similar navigation
- Agent should find and click "Create Project" button
- Agent should complete the task in 5-8 steps
