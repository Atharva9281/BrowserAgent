"""
Browser Integration Nodes - Production-grade browser automation

These nodes wrap the AsyncBrowserController to integrate with LangGraph:
- browser_setup_node: Launch browser and authenticate
- extract_page_state_node: Capture current page info for AI
- browser_teardown_node: Clean up browser resources

Uses async Playwright API throughout for compatibility with LangGraph.
"""

import sys
from pathlib import Path
from typing import Any
from langsmith import traceable

# Add src/ to path so that `from browser.x import ...` and `from config import ...` work
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from browser.controller_async import AsyncBrowserController
from browser.element_detector_async import AsyncMultiViewElementDetector
from config import get_session_file
from observability.performance_monitor import get_performance_monitor


# Global browser controller instance (shared across nodes) - NOW ASYNC
_browser_controller: AsyncBrowserController | None = None
_element_detector: AsyncMultiViewElementDetector | None = None


@traceable(run_type="tool", name="browser_setup")
async def browser_setup_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    Launch browser and authenticate using existing session.
    
    This node:
    1. Initializes AsyncBrowserController
    2. Loads authentication from auth/{app}_session.json
    3. Navigates to the start_url
    4. Verifies browser is ready
    
    Args:
        state: AgentState with 'app' and 'start_url'
        
    Returns:
        Dict with browser setup results:
        - current_url: URL after navigation
        - page_title: Initial page title
        - error: Error message if setup failed
        - should_continue: False if setup failed
        
    Example:
        Input:  {"app": "linear", "start_url": "https://linear.app/login"}
        Output: {"current_url": "https://linear.app/workspace", "error": None}
    """
    global _browser_controller
    
    try:
        app = state.get("app", "linear")
        start_url = state.get("start_url", "")
        
        print(f"\n🌐 Browser Setup")
        print(f"   App: {app}")
        print(f"   URL: {start_url}")
        
        # Initialize controller (ASYNC)
        _browser_controller = AsyncBrowserController()
        
        # Setup browser with task config
        task_config = {
            "app": app,
            "start_url": start_url,
        }
        
        print("   Launching browser...")
        if not await _browser_controller.setup_browser(task_config):
            _browser_controller = None
            return {
                "error": f"Failed to setup browser for {app}",
                "should_continue": False
            }

        # Navigate to start URL
        print(f"   Navigating to {start_url}...")
        if not await _browser_controller.navigate_to_url(start_url):
            try:
                await _browser_controller.cleanup()
            except Exception:
                pass
            _browser_controller = None
            return {
                "error": f"Failed to navigate to {start_url}",
                "should_continue": False
            }
        
        # Get initial state
        current_url = _browser_controller.get_current_url()
        page_title = await _browser_controller.get_page_title()
        
        # Initialize element detector with Playwright page
        global _element_detector
        if _browser_controller.page:
            _element_detector = AsyncMultiViewElementDetector(
                page=_browser_controller.page,
                vision_client=None
            )
            print(f"   ✅ Element detector initialized")
        
        print(f"   ✅ Browser ready")
        print(f"   Current URL: {current_url}")
        print(f"   Title: {page_title}")
        
        return {
            "current_url": current_url,
            "page_title": page_title,
            "error": None
        }
        
    except Exception as e:
        print(f"   ❌ Browser setup failed: {e}")
        return {
            "error": f"Browser setup error: {str(e)}",
            "should_continue": False
        }


@traceable(run_type="tool", name="extract_page_state")
async def extract_page_state_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    Extract current page state for AI decision making.
    
    This node captures:
    1. Current URL and page title
    2. Screenshot (clean and annotated versions)
    3. Interactive elements (buttons, inputs, links) with bounding boxes
    4. Accessibility tree (future enhancement)
    
    Uses existing annotate_and_capture_clean() from BrowserController.
    
    Args:
        state: Current AgentState
        
    Returns:
        Dict with page state:
        - current_url: Current page URL
        - page_title: Page title
        - screenshot: Raw screenshot bytes (clean)
        - screenshot_b64: Base64 annotated screenshot (for AI)
        - interactive_elements: List of clickable elements
        - error: Error message if capture failed
        
    Example Output:
        {
            "current_url": "https://linear.app/workspace",
            "page_title": "My Workspace",
            "interactive_elements": [
                {"index": 0, "type": "button", "text": "Create", "x": 100, "y": 200},
                {"index": 1, "type": "link", "text": "Settings", "x": 150, "y": 50},
                ...
            ]
        }
    """
    global _browser_controller
    
    try:
        if _browser_controller is None:
            return {
                "error": "Browser not initialized - call browser_setup first",
                "should_continue": False
            }
        
        print(f"\n📸 Extracting Page State")

        monitor = get_performance_monitor()
        with monitor.time_operation('page_state_extraction'):
            # Get current page info
            current_url = _browser_controller.get_current_url()
            page_title = await _browser_controller.get_page_title()

            # GUARD: If the browser drifted to /my-issues/ while we have a known
            # team URL saved from an earlier step, silently redirect back.
            # This prevents Linear from auto-assigning the current user when
            # opening a new issue from the "My issues" context.
            linear_team_url = state.get("linear_team_url")
            if "/my-issues/" in current_url and linear_team_url:
                print(f"   ⚠️  Drifted to My Issues — redirecting to {linear_team_url}")
                await _browser_controller.page.goto(linear_team_url, wait_until="domcontentloaded")
                current_url = _browser_controller.get_current_url()
                page_title = await _browser_controller.get_page_title()

            # Remember the last team URL so we can correct drifts later
            if "/team/" in current_url:
                linear_team_url = current_url

            print(f"   URL: {current_url}")
            print(f"   Title: {page_title}")

            page = _browser_controller.page

            # Get annotated screenshot and elements (ASYNC)
            print("   Capturing screenshot and elements...")
            annotation_result = await _browser_controller.annotate_and_capture_clean()

            bboxes = annotation_result.get("bboxes", [])
            screenshot = annotation_result.get("screenshot")
            screenshot_b64 = annotation_result.get("screenshot_b64")

            print(f"   ✅ Found {len(bboxes)} interactive elements")

            # Log sample elements for debugging
            if bboxes:
                sample = bboxes[:3]  # First 3 elements
                for elem in sample:
                    elem_type = elem.get("type", "unknown")
                    elem_text = elem.get("text", "")[:30]  # First 30 chars
                    print(f"      [{elem.get('index')}] {elem_type}: {elem_text}")

            # Collect richer page context for validator/loop detection
            page_text = await _extract_page_text(page)
            modal_open = await _detect_modal_state(page)
            error_state = await _detect_page_errors(page)
            forms_info = await _detect_forms(page)

            if page_text:
                print(f"   📄 Captured {len(page_text)} characters of visible text")
            if modal_open:
                print("   🪟 Modal detected on page")
            if error_state.get("has_errors"):
                print(f"   ⚠️  Error indicators found: {error_state.get('messages', [])[:1]}")
            if forms_info.get("forms_visible"):
                print(f"   📝 Detected {forms_info.get('forms_count', 0)} form(s)")

            # DROPDOWN DETECTION: Check if any dropdowns/comboboxes are open
            dropdown_state = await _detect_open_dropdowns(page)

        return {
            "current_url": current_url,
            "page_title": page_title,
            "screenshot": screenshot,
            "screenshot_b64": screenshot_b64,
            "interactive_elements": bboxes,
            "page_text": page_text,
            "modal_open": modal_open,
            "errors_visible": error_state.get("has_errors", False),
            "error_messages": error_state.get("messages", []),
            "forms_visible": forms_info.get("forms_visible", False),
            "forms_count": forms_info.get("forms_count", 0),
            "dropdown_open": dropdown_state.get("is_open", False),
            "dropdown_options": dropdown_state.get("options", []),
            "linear_team_url": linear_team_url,
            "error": None
        }
        
    except Exception as e:
        print(f"   ❌ Page state extraction failed: {e}")
        return {
            "error": f"Failed to extract page state: {str(e)}",
            "should_continue": False
        }


@traceable(run_type="tool", name="browser_teardown")
async def browser_teardown_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    Clean up browser resources gracefully.
    
    This node:
    1. Closes browser safely
    2. Cleans up Playwright resources
    3. Handles any cleanup errors gracefully
    4. Sets success status based on overall execution
    
    Args:
        state: Current AgentState
        
    Returns:
        Dict with teardown results:
        - success: Whether task completed successfully
        - validation_message: Final status message
        
    Example Output:
        {
            "success": True,
            "validation_message": "Task completed in 5 steps"
        }
    """
    global _browser_controller
    
    try:
        print(f"\n🧹 Browser Teardown")
        
        # Close browser if it's running
        if _browser_controller:
            print("   Closing browser...")
            await _browser_controller.cleanup()
            _browser_controller = None
            print("   ✅ Browser closed")
        else:
            print("   (Browser already closed)")
        
        # Determine final success status
        has_error = state.get("error") is not None
        step_count = state.get("step_count", 0)
        max_steps = state.get("max_steps", 15)
        
        if has_error:
            success = False
            message = f"Failed: {state.get('error')}"
        elif step_count >= max_steps:
            success = False
            message = f"Timeout: reached max {max_steps} steps"
        else:
            success = True
            message = f"Task completed successfully in {step_count} steps"
        
        print(f"   Status: {'✅ Success' if success else '❌ Failed'}")
        print(f"   {message}")

        # Emit performance report for this task run
        monitor = get_performance_monitor()
        monitor.end_task()
        monitor.print_report()

        # Finalize dataset recording
        dataset_path = state.get("dataset_path")
        if dataset_path:
            from .recorder import finalize_recording
            finalize_recording(
                dataset_path=dataset_path,
                success=success,
                stats={
                    "step_count": step_count,
                    "error": state.get("error"),
                    "validation_message": message,
                    "current_url": state.get("current_url", ""),
                    "goal": state.get("goal", ""),
                    "task": state.get("task", ""),
                    "page_text": state.get("page_text", "")
                }
            )
        
        return {
            "success": success,
            "validation_message": message
        }
        
    except Exception as e:
        print(f"   ⚠️  Teardown error (non-fatal): {e}")
        # Don't fail the whole task due to cleanup error
        return {
            "success": state.get("error") is None,
            "validation_message": "Task complete (cleanup had minor issues)"
        }


def get_browser_controller() -> AsyncBrowserController | None:
    """
    Get the current browser controller instance (ASYNC).
    
    Useful for other nodes that need direct browser access.
    
    Returns:
        Current async browser controller or None if not initialized
    """
    return _browser_controller


def is_browser_ready() -> bool:
    """
    Check if browser is initialized and ready.
    
    Returns:
        True if browser is ready, False otherwise
    """
    return _browser_controller is not None


def get_element_detector() -> AsyncMultiViewElementDetector | None:
    """
    Get the current element detector instance (ASYNC).
    
    Returns:
        Current async element detector or None if not initialized
    """
    return _element_detector


async def _extract_page_text(page) -> str:
    """Safely extract visible body text for validation + reasoning."""
    if not page:
        return ""
    try:
        script = """
            () => {
                try {
                    const body = document.body;
                    if (!body) {
                        return "";
                    }
                    const clone = body.cloneNode(true);
                    clone.querySelectorAll('script, style, noscript').forEach(el => el.remove());
                    return clone.innerText || clone.textContent || "";
                } catch (err) {
                    return "";
                }
            }
        """
        text = await page.evaluate(script)
        return text.strip() if text else ""
    except Exception as e:
        print(f"   ⚠️  Page text extraction failed: {e}")
        return ""


async def _detect_modal_state(page) -> bool:
    """Detect whether modals/dialogs are currently visible."""
    if not page:
        return False
    try:
        script = """
            () => {
                const selectors = [
                    '[role="dialog"]',
                    '[role="alertdialog"]',
                    '.modal',
                    '[class*="modal"]'
                ];
                return selectors.some(selector => {
                    const nodes = document.querySelectorAll(selector);
                    return Array.from(nodes).some(node => node.offsetParent !== null);
                });
            }
        """
        return await page.evaluate(script)
    except Exception as e:
        print(f"   ⚠️  Modal detection failed: {e}")
        return False


async def _detect_page_errors(page) -> dict[str, Any]:
    """Return whether visible error indicators exist."""
    if not page:
        return {"has_errors": False, "messages": []}
    try:
        script = """
            () => {
                const selectors = [
                    '[role="alert"]',
                    '.error',
                    '[class*="error"]',
                    '[aria-invalid="true"]',
                    '[data-error]'
                ];
                const messages = [];
                selectors.forEach(selector => {
                    document.querySelectorAll(selector).forEach(node => {
                        const text = node.innerText || node.textContent;
                        if (node.offsetParent !== null && text) {
                            messages.push(text.trim());
                        }
                    });
                });
                return { has_errors: messages.length > 0, messages };
            }
        """
        return await page.evaluate(script)
    except Exception as e:
        print(f"   ⚠️  Error detection failed: {e}")
        return {"has_errors": False, "messages": []}


async def _detect_forms(page) -> dict[str, Any]:
    """Count visible forms on the page."""
    if not page:
        return {"forms_visible": False, "forms_count": 0}
    try:
        script = """
            () => {
                const nodes = document.querySelectorAll('form, [role="form"]');
                const visible = Array.from(nodes).filter(node => node.offsetParent !== null);
                return { forms_visible: visible.length > 0, forms_count: visible.length };
            }
        """
        return await page.evaluate(script)
    except Exception as e:
        print(f"   ⚠️  Form detection failed: {e}")
        return {"forms_visible": False, "forms_count": 0}


async def _detect_open_dropdowns(page) -> dict[str, Any]:
    """
    Detect if any dropdowns/comboboxes are currently open and extract options.
    
    Detection strategies:
    1. Visible <select> dropdowns with :focus
    2. ARIA combobox with expanded=true
    3. Visible option lists (role=listbox, role=menu)
    4. Common dropdown UI patterns (divs with visible options)
    
    Returns:
        Dict with:
        - is_open: bool
        - options: list[str] (visible option texts)
        - dropdown_type: str (select, combobox, menu, etc.)
    """
    try:
        # Strategy 1: Check for ARIA expanded comboboxes/menus.
        # Restrict to comboboxes and non-nav buttons to avoid false positives from
        # sidebar/nav items that always have aria-expanded="true" in Linear/Notion.
        expanded_elements = await page.locator(
            '[role="combobox"][aria-expanded="true"], '
            '[role="button"][aria-expanded="true"]:not(nav [aria-expanded="true"])'
        ).all()
        
        if expanded_elements:
            print(f"   🔽 Detected {len(expanded_elements)} expanded dropdown(s)")
            
            # Extract visible options from listbox/menu
            options = []
            
            # Try role=option
            option_elements = await page.locator('role=option').all()
            for opt in option_elements:
                if await opt.is_visible():
                    text = await opt.inner_text()
                    if text and text.strip():
                        options.append(text.strip())
            
            # Try role=menuitem if no options found
            if not options:
                menu_items = await page.locator('role=menuitem').all()
                for item in menu_items:
                    if await item.is_visible():
                        text = await item.inner_text()
                        if text and text.strip():
                            options.append(text.strip())
            
            if options:
                print(f"      Options: {options[:5]}{'...' if len(options) > 5 else ''}")
                return {
                    "is_open": True,
                    "options": options,
                    "dropdown_type": "combobox"
                }
        
        # Strategy 2: Check for visible listbox/menu (might be open without aria-expanded)
        listbox = page.locator('role=listbox').first
        if await listbox.is_visible():
            print("   🔽 Detected visible listbox")
            options = []
            option_elements = await page.locator('role=option').all()
            for opt in option_elements:
                if await opt.is_visible():
                    text = await opt.inner_text()
                    if text and text.strip():
                        options.append(text.strip())
            
            if options:
                print(f"      Options: {options[:5]}{'...' if len(options) > 5 else ''}")
                return {
                    "is_open": True,
                    "options": options,
                    "dropdown_type": "listbox"
                }
        
        # Strategy 3: Check for visible menu
        menu = page.locator('role=menu').first
        if await menu.is_visible():
            print("   🔽 Detected visible menu")
            options = []
            menu_items = await page.locator('role=menuitem').all()
            for item in menu_items:
                if await item.is_visible():
                    text = await item.inner_text()
                    if text and text.strip():
                        options.append(text.strip())
            
            if options:
                print(f"      Options: {options[:5]}{'...' if len(options) > 5 else ''}")
                return {
                    "is_open": True,
                    "options": options,
                    "dropdown_type": "menu"
                }
        
        # No dropdown detected
        return {
            "is_open": False,
            "options": [],
            "dropdown_type": None
        }
        
    except Exception as e:
        print(f"   ⚠️  Dropdown detection failed: {e}")
        return {
            "is_open": False,
            "options": [],
            "dropdown_type": None
        }
