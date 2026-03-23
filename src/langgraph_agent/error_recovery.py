from enum import Enum
from typing import Optional
import asyncio


class ErrorType(Enum):
    ELEMENT_NOT_FOUND = "element_not_found"
    CLICK_INTERCEPTED = "click_intercepted"
    TIMEOUT = "timeout"
    AUTHENTICATION_FAILED = "auth_failed"
    PAGE_LOAD_FAILED = "page_load_failed"
    ACTION_NO_EFFECT = "action_no_effect"
    UNKNOWN = "unknown"


class RecoveryStrategy(Enum):
    WAIT_AND_RETRY = "wait_retry"
    SCROLL_TO_ELEMENT = "scroll"
    FORCE_ACTION = "force"
    TRY_ALTERNATIVE = "alternative"
    REFRESH_PAGE = "refresh"
    RESTART_BROWSER = "restart"
    ESCALATE = "escalate"
    ABANDON = "abandon"


class ErrorRecoverySystem:
    
    def __init__(self, max_retries: int = None):
        from config import agent_config
        self.max_retries = max_retries or agent_config.max_recovery_attempts
        self.attempt_counts = {}
    
    def classify_error(self, error: Exception) -> ErrorType:
        error_str = str(error).lower()
        
        if 'not found' in error_str or 'no element' in error_str:
            return ErrorType.ELEMENT_NOT_FOUND
        elif 'intercepted' in error_str or 'not clickable' in error_str:
            return ErrorType.CLICK_INTERCEPTED
        elif 'timeout' in error_str or 'timed out' in error_str:
            return ErrorType.TIMEOUT
        elif 'auth' in error_str or 'login' in error_str:
            return ErrorType.AUTHENTICATION_FAILED
        elif 'load' in error_str or 'navigation' in error_str:
            return ErrorType.PAGE_LOAD_FAILED
        else:
            return ErrorType.UNKNOWN
    
    def choose_recovery_strategy(
        self, 
        error_type: ErrorType,
        action: dict,
        attempt_number: int
    ) -> RecoveryStrategy:
        
        if attempt_number >= self.max_retries:
            return RecoveryStrategy.ABANDON
        
        if error_type == ErrorType.AUTHENTICATION_FAILED:
            # Browser restart requires re-running setup_auth.py; escalate to human.
            return RecoveryStrategy.ESCALATE
        
        if error_type == ErrorType.ELEMENT_NOT_FOUND:
            if attempt_number == 0:
                return RecoveryStrategy.WAIT_AND_RETRY
            elif attempt_number == 1:
                return RecoveryStrategy.TRY_ALTERNATIVE
            else:
                return RecoveryStrategy.REFRESH_PAGE
        
        if error_type == ErrorType.CLICK_INTERCEPTED:
            if attempt_number == 0:
                return RecoveryStrategy.SCROLL_TO_ELEMENT
            elif attempt_number == 1:
                return RecoveryStrategy.FORCE_ACTION
            else:
                return RecoveryStrategy.TRY_ALTERNATIVE
        
        if error_type == ErrorType.TIMEOUT:
            if attempt_number == 0:
                return RecoveryStrategy.WAIT_AND_RETRY
            else:
                return RecoveryStrategy.REFRESH_PAGE
        
        if error_type == ErrorType.PAGE_LOAD_FAILED:
            if attempt_number == 0:
                return RecoveryStrategy.WAIT_AND_RETRY
            else:
                return RecoveryStrategy.REFRESH_PAGE
        
        return RecoveryStrategy.TRY_ALTERNATIVE
    
    async def execute_recovery(
        self,
        strategy: RecoveryStrategy,
        action: dict,
        page,
        browser_controller
    ) -> dict:
        
        print(f"\n🔧 RECOVERY: Trying {strategy.value}")
        
        try:
            if strategy == RecoveryStrategy.WAIT_AND_RETRY:
                await asyncio.sleep(0.15)
                print("   Waited 0.15 seconds, retrying same action")
                return {
                    'recovered': True,
                    'next_action': action,
                    'modification': 'waited_0_5s'
                }
            
            elif strategy == RecoveryStrategy.SCROLL_TO_ELEMENT:
                target = action.get('target', '')
                print(f"   Scrolling to: {target}")
                
                try:
                    from browser.element_detector_async import AsyncMultiViewElementDetector
                    detector = AsyncMultiViewElementDetector(page)
                    element = await detector.find_element(target)
                    
                    if element:
                        await page.evaluate(
                            f"window.scrollTo(0, {element.position['y'] - 100})"
                        )
                        await asyncio.sleep(0.15)

                        print("   Scrolled element into view")
                        return {
                            'recovered': True,
                            'next_action': action,
                            'modification': 'scrolled_to_element'
                        }
                except Exception as e:
                    print(f"   Scroll failed: {e}")
                    return {'recovered': False}
            
            elif strategy == RecoveryStrategy.FORCE_ACTION:
                print("   Retrying with force: True")
                modified_action = action.copy()
                modified_action['force'] = True
                return {
                    'recovered': True,
                    'next_action': modified_action,
                    'modification': 'force_enabled'
                }
            
            elif strategy == RecoveryStrategy.TRY_ALTERNATIVE:
                print("   Generating alternative action")
                return {
                    'recovered': True,
                    'request_alternative': True,
                    'modification': 'requesting_alternative_from_ai'
                }
            
            elif strategy == RecoveryStrategy.REFRESH_PAGE:
                print("   Refreshing page")
                await page.reload(wait_until='domcontentloaded')
                await asyncio.sleep(0.3)
                return {
                    'recovered': True,
                    'next_action': action,
                    'modification': 'page_refreshed'
                }
            
            elif strategy == RecoveryStrategy.RESTART_BROWSER:
                # Full browser restart requires tearing down the current context and
                # re-running browser_setup_node. This is handled by escalating to the
                # user instead (choose_recovery_strategy no longer routes here).
                print("   Browser restart not supported mid-run — escalating")
                return {'recovered': False, 'escalate': True, 'reason': 'browser_restart_requires_human'}
            
            elif strategy == RecoveryStrategy.ESCALATE:
                print("   Escalating to human")
                return {
                    'recovered': False,
                    'escalate': True,
                    'reason': 'human_intervention_needed'
                }
            
            elif strategy == RecoveryStrategy.ABANDON:
                print("   Abandoning sub-goal after max attempts")
                return {
                    'recovered': False,
                    'abandon': True,
                    'reason': f'max_retries_exceeded ({self.max_retries})'
                }
        
        except Exception as e:
            print(f"   ❌ Recovery strategy failed: {e}")
            return {'recovered': False, 'error': str(e)}
    
    def get_action_signature(self, action: dict) -> str:
        return f"{action.get('action')}_{action.get('target', '')}"
    
    def record_attempt(self, action: dict) -> int:
        """Increment attempt counter and return the 0-based attempt number BEFORE this increment.
        First call returns 0 (attempt #1), second call returns 1 (attempt #2), etc.
        Callers that want a human-readable count should add 1 to the result.
        """
        sig = self.get_action_signature(action)
        self.attempt_counts[sig] = self.attempt_counts.get(sig, 0) + 1
        return self.attempt_counts[sig] - 1
    
    def reset_attempts(self, action: dict):
        sig = self.get_action_signature(action)
        if sig in self.attempt_counts:
            del self.attempt_counts[sig]

    def reset_all_attempts(self):
        """Clear all attempt counts. Call at the start of each new task run."""
        self.attempt_counts.clear()
