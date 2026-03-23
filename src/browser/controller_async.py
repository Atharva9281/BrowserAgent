"""
Async Browser Controller Module

Handles all browser-related operations using ASYNC Playwright to fix greenlet errors.
"""

import os
import base64
import platform
import re
from typing import Dict, List, Optional
from playwright.async_api import async_playwright, Page, Browser, BrowserContext, Playwright
from config import get_session_file

from .utils import add_boxes_to_image


class AsyncBrowserController:
    """
    Manages browser operations using ASYNC Playwright
    (Fixes greenlet threading errors when used with async LangGraph)
    """
    
    def __init__(self):
        """Initialize async browser controller"""
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
    
    def _get_screen_resolution(self) -> tuple[int, int, str]:
        """Detect current display resolution (scaled for Retina)."""
        if platform.system() == "Darwin":
            try:
                from AppKit import NSScreen
                screen = NSScreen.mainScreen()
                if screen:
                    frame = screen.frame()
                    width = int(frame.size.width)
                    height = int(frame.size.height)
                    if width > 0 and height > 0:
                        return width, height, "AppKit"
            except Exception:
                pass
        return 1512, 982, "fallback"
    
    async def setup_browser(self, task_config: Dict) -> bool:
        """
        Setup browser with authentication for the given task
        
        Args:
            task_config: Task configuration dictionary with 'app' key
            
        Returns:
            True if setup successful, False otherwise
        """
        app_name = task_config['app']
        session_file = get_session_file(app_name)
        
        # Check if session file exists
        if not os.path.exists(session_file):
            print(f"❌ No authentication found for {app_name}")
            print(f"   Expected file: {session_file}")
            print("   Please run: python src/setup_auth.py")
            return False
        
        # Verify session file is valid
        try:
            with open(session_file, 'r') as f:
                import json
                session_data = json.load(f)
                if not session_data.get('cookies'):
                    print(f"⚠️  Session file is empty or invalid: {session_file}")
                    return False
        except Exception as e:
            print(f"❌ Failed to read session file: {e}")
            return False
        
        print(f"🔐 Using session file: {session_file}")
        print(f"   Cookies found: {len(session_data.get('cookies', []))}")
        
        try:
            # Start async playwright
            self.playwright = await async_playwright().start()
            return await self._setup_with_session_file(session_file)
                
        except Exception as e:
            print(f"❌ Browser setup failed: {e}")
            await self.cleanup()
            return False
    
    async def _setup_with_session_file(self, session_file: str) -> bool:
        """Setup browser with session file using Chromium"""
        try:
            width, height, source = self._get_screen_resolution()
            print(f"\n🚀 Launching Chrome browser (resolution source={source})...")
            
            try:
                # Try Chrome first
                self.browser = await self.playwright.chromium.launch(
                    headless=False,
                    channel="chrome",
                    args=[
                        '--start-maximized',
                        '--no-sandbox',
                        '--disable-blink-features=AutomationControlled'
                    ],
                    ignore_default_args=['--enable-automation']
                )
                print("✅ Chrome browser launched successfully")
            except Exception as chrome_error:
                print(f"⚠️  Chrome launch failed. Using Chromium.")
                self.browser = await self.playwright.chromium.launch(
                    headless=False,
                    args=[
                        '--start-maximized',
                        '--no-sandbox',
                        '--disable-blink-features=AutomationControlled'
                    ],
                    ignore_default_args=['--enable-automation']
                )
                print("✅ Chromium launched")
            
            # Convert to absolute path
            abs_session_file = os.path.abspath(session_file)
            print(f"📋 Loading authentication from: {abs_session_file}")
            print(f"📐 Using resolution: {width}x{height}")
            
            # Create context with auth
            self.context = await self.browser.new_context(
                storage_state=abs_session_file,
                viewport=None,
                screen={'width': width, 'height': height},
                no_viewport=True
            )
            print("✅ Context created with storage_state")
            
            # Add anti-detection script
            print("🛡️ Adding anti-detection script...")
            await self.context.add_init_script(
                """
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                window.chrome = window.chrome || {};
                window.chrome.runtime = window.chrome.runtime || {};
                """
            )
            print("✅ Anti-detection script added")
            
            print(f"✅ Browser context created with viewport {width}x{height}")
            return await self._setup_page()
            
        except Exception as e:
            print(f"❌ Error in _setup_with_session_file: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    async def _setup_page(self) -> bool:
        """Setup the main page and close extra pages"""
        print("📄 Setting up page...")
        
        try:
            existing_pages = self.context.pages
            if existing_pages and len(existing_pages) > 0:
                print(f"   Found {len(existing_pages)} existing page(s)")
                self.page = existing_pages[0]
            else:
                print("   Creating new page...")
                self.page = await self.context.new_page()

            # Close extra pages
            all_pages = list(self.context.pages)
            if len(all_pages) > 1:
                print(f"   Closing {len(all_pages) - 1} extra page(s)...")
                for extra in all_pages:
                    if extra != self.page:
                        try:
                            await extra.close()
                        except Exception as e:
                            print(f"   ⚠️  Could not close extra page: {e}")
            
            print("✅ Page setup complete")
            return True
            
        except Exception as e:
            print(f"❌ Page setup failed: {e}")
            return False
    
    async def navigate_to_url(self, url: str) -> bool:
        """Navigate to a URL"""
        if not self.page:
            print("❌ No page available for navigation")
            return False
        
        try:
            print(f"\n🌐 Navigating to: {url}")
            print("⏳ Waiting for page to load...")
            
            await self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
            
            print("✅ Page fully loaded")
            
            # Allow time for dynamic content
            print("🕐 Allowing time for dynamic content...")
            await self.page.wait_for_timeout(500)
            
            print("✅ Navigation complete - Page is CLEAN (no visual annotations)")
            return True
            
        except Exception as e:
            print(f"❌ Navigation failed: {e}")
            return False
    
    async def annotate_and_capture_clean(self) -> Dict:
        """
        Get element data and create annotated screenshot using PIL
        WITHOUT any DOM manipulation (user sees clean page)
        
        Returns:
            Dict with bboxes, clean screenshot, and annotated screenshot
        """
        if not self.page:
            return {"bboxes": [], "screenshot": b"", "screenshot_b64": ""}
        
        try:
            print("📍 Getting elements using accessibility tree (NO JS needed)...")
            
            bboxes = await self._extract_interactive_elements()
            print(f"   Found {len(bboxes)} interactive elements (accessibility tree used by element_detector)")
            
            # Take clean screenshot (user sees this clean version)
            print("📸 Taking clean screenshot...")
            screenshot_bytes = await self.page.screenshot(full_page=False)
            
            # Add boxes to image using Python PIL (not DOM)
            print("🎨 Adding annotations to image copy (PIL)...")
            annotated_bytes = add_boxes_to_image(screenshot_bytes, bboxes)
            
            # Encode annotated version for Gemini
            screenshot_b64 = base64.b64encode(annotated_bytes).decode()
            
            print("✅ Clean annotation complete")
            print("   👀 User sees: Clean page (no boxes)")
            print("   🤖 Gemini sees: Annotated screenshot")
            
            return {
                "bboxes": bboxes,
                "screenshot": screenshot_bytes,      # Clean for saving
                "screenshot_b64": screenshot_b64     # Annotated for Gemini
            }
            
        except Exception as e:
            print(f"⚠️  Clean annotation failed: {e}")
            return {"bboxes": [], "screenshot": b"", "screenshot_b64": ""}
    
    async def _extract_interactive_elements(self) -> List[Dict]:
        """
        Extract interactive elements from accessibility tree.
        
        Returns:
            List of bbox dicts with element info
        """
        if not self.page:
            print("   ⚠️  No page object")
            return []
        
        try:
            snapshot = await self.page.accessibility.snapshot()
            if not snapshot:
                print("   ⚠️  Accessibility snapshot returned None")
                return []
            
            print(f"   📊 Got accessibility snapshot")
            bboxes = []
            index = 0
            total_nodes = 0
            matched_roles = 0
            
            def traverse(node, depth=0):
                nonlocal index, total_nodes, matched_roles
                total_nodes += 1
                if depth > 50:
                    return
                
                role = node.get('role', '').lower()
                name = node.get('name', '')
                
                if role in ['button', 'link', 'textbox', 'checkbox', 'combobox', 'menuitem', 'tab', 'searchbox', 'option']:
                    matched_roles += 1
                    if role and name:
                        # Use async locator methods
                        import asyncio
                        try:
                            locator = self.page.get_by_role(role, name=name)
                            
                            # Get count - need to run in sync context temporarily
                            # We'll collect elements and process them after traversal
                            bboxes.append({
                                'index': index,
                                'type': role,
                                'text': name,
                                'aria_label': name,
                                'role_name': (role, name),  # Store for later async lookup
                                'x': 0,
                                'y': 0,
                                'width': 100,
                                'height': 30,
                                'centerX': 50,
                                'centerY': 15,
                                'selector': f'role={role}[name={name}]'
                            })
                            index += 1
                        except Exception:
                            pass
                
                for child in node.get('children', []):
                    traverse(child, depth + 1)
            
            traverse(snapshot)
            
            # Now get real bounding boxes for collected elements
            valid_bboxes = []
            for bbox in bboxes:
                try:
                    role, name = bbox['role_name']
                    locator = self.page.get_by_role(role, name=name)
                    
                    count = await locator.count()
                    if count > 0:
                        try:
                            box = await locator.first.bounding_box()
                            if box:
                                bbox.update({
                                    'x': box['x'],
                                    'y': box['y'],
                                    'width': box['width'],
                                    'height': box['height'],
                                    'centerX': box['x'] + box['width'] / 2,
                                    'centerY': box['y'] + box['height'] / 2
                                })
                                del bbox['role_name']  # Remove temp field
                                valid_bboxes.append(bbox)
                        except Exception:
                            pass
                except Exception:
                    pass
            
            print(f"   📊 Traversed {total_nodes} nodes, {matched_roles} matched roles, {len(valid_bboxes)} visible elements")

            # Modal scoping: when a dialog is open, only keep elements whose bounding box
            # falls inside the dialog. This stops background elements (e.g., the "Change project"
            # team selector) from appearing alongside modal elements (e.g., the "Backlog" status
            # button), which was causing Gemini to target the wrong button every time.
            try:
                dialog = self.page.locator('[role="dialog"]')
                if await dialog.count() > 0:
                    modal_box = await dialog.first.bounding_box()
                    if modal_box:
                        before_count = len(valid_bboxes)
                        mx, my = modal_box['x'], modal_box['y']
                        mw, mh = modal_box['width'], modal_box['height']
                        pad = 20  # small tolerance for elements right on the border
                        valid_bboxes = [
                            b for b in valid_bboxes
                            if (b['x'] >= mx - pad
                                and b['y'] >= my - pad
                                and b['x'] + b['width'] <= mx + mw + pad
                                and b['y'] + b['height'] <= my + mh + pad)
                        ]
                        print(f"   🪟 Modal scoping: {before_count} → {len(valid_bboxes)} elements (modal-only)")
            except Exception:
                pass  # Fall back to the full unfiltered list on any error

            return valid_bboxes
            
        except Exception as e:
            print(f"   ⚠️  Element extraction failed: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def get_current_url(self) -> str:
        """Get current URL"""
        if self.page:
            return self.page.url
        return ""
    
    async def get_page_title(self) -> str:
        """Get page title"""
        if self.page:
            return await self.page.title()
        return ""
    
    async def execute_action(self, action: Dict, bboxes: List[Dict]) -> str:
        """Execute an action using Playwright - kept for compatibility"""
        # This is called by old code, redirect to actions.py if needed
        from .actions import execute_action
        return await execute_action(self.page, action, bboxes)
    
    async def cleanup(self):
        """Clean up browser resources"""
        try:
            if self.page:
                await self.page.close()
            if self.context:
                await self.context.close()
            if self.browser:
                await self.browser.close()
            if self.playwright:
                await self.playwright.stop()
        except Exception as e:
            print(f"⚠️  Cleanup warning: {e}")
