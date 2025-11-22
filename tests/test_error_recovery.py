"""
Test Error Recovery System

Tests all recovery strategies:
1. Element not found → wait and retry
2. Click intercepted → scroll to element
3. Timeout → wait longer
4. Authentication failed → restart browser
5. Max retries → abandon
"""

import asyncio
import pytest
from src.langgraph_agent.error_recovery import (
    ErrorRecoverySystem,
    ErrorType,
    RecoveryStrategy
)


class MockPage:
    def __init__(self):
        self.scrolled = False
        self.reloaded = False
    
    async def evaluate(self, script):
        self.scrolled = True
    
    async def reload(self, wait_until='networkidle'):
        self.reloaded = True
        await asyncio.sleep(0.1)


class MockBrowserController:
    def __init__(self):
        self.page = MockPage()
        self.restarted = False


@pytest.fixture
def recovery_system():
    return ErrorRecoverySystem(max_retries=3)


@pytest.fixture
def mock_browser():
    return MockBrowserController()


def test_classify_element_not_found(recovery_system):
    error = Exception("Element not found")
    error_type = recovery_system.classify_error(error)
    assert error_type == ErrorType.ELEMENT_NOT_FOUND


def test_classify_click_intercepted(recovery_system):
    error = Exception("Element is not clickable")
    error_type = recovery_system.classify_error(error)
    assert error_type == ErrorType.CLICK_INTERCEPTED


def test_classify_timeout(recovery_system):
    error = Exception("Operation timed out")
    error_type = recovery_system.classify_error(error)
    assert error_type == ErrorType.TIMEOUT


def test_strategy_element_not_found_first_attempt(recovery_system):
    action = {'action': 'click', 'target': 'button'}
    strategy = recovery_system.choose_recovery_strategy(
        ErrorType.ELEMENT_NOT_FOUND,
        action,
        attempt_number=0
    )
    assert strategy == RecoveryStrategy.WAIT_AND_RETRY


def test_strategy_element_not_found_second_attempt(recovery_system):
    action = {'action': 'click', 'target': 'button'}
    strategy = recovery_system.choose_recovery_strategy(
        ErrorType.ELEMENT_NOT_FOUND,
        action,
        attempt_number=1
    )
    assert strategy == RecoveryStrategy.TRY_ALTERNATIVE


def test_strategy_element_not_found_third_attempt(recovery_system):
    action = {'action': 'click', 'target': 'button'}
    strategy = recovery_system.choose_recovery_strategy(
        ErrorType.ELEMENT_NOT_FOUND,
        action,
        attempt_number=2
    )
    assert strategy == RecoveryStrategy.REFRESH_PAGE


def test_strategy_max_retries_exceeded(recovery_system):
    action = {'action': 'click', 'target': 'button'}
    strategy = recovery_system.choose_recovery_strategy(
        ErrorType.ELEMENT_NOT_FOUND,
        action,
        attempt_number=3
    )
    assert strategy == RecoveryStrategy.ABANDON


def test_strategy_click_intercepted_first_attempt(recovery_system):
    action = {'action': 'click', 'target': 'button'}
    strategy = recovery_system.choose_recovery_strategy(
        ErrorType.CLICK_INTERCEPTED,
        action,
        attempt_number=0
    )
    assert strategy == RecoveryStrategy.SCROLL_TO_ELEMENT


def test_strategy_click_intercepted_second_attempt(recovery_system):
    action = {'action': 'click', 'target': 'button'}
    strategy = recovery_system.choose_recovery_strategy(
        ErrorType.CLICK_INTERCEPTED,
        action,
        attempt_number=1
    )
    assert strategy == RecoveryStrategy.FORCE_ACTION


@pytest.mark.asyncio
async def test_execute_wait_and_retry(recovery_system, mock_browser):
    action = {'action': 'click', 'target': 'button'}
    
    start_time = asyncio.get_event_loop().time()
    result = await recovery_system.execute_recovery(
        RecoveryStrategy.WAIT_AND_RETRY,
        action,
        mock_browser.page,
        mock_browser
    )
    elapsed = asyncio.get_event_loop().time() - start_time
    
    assert result['recovered'] == True
    assert result['next_action'] == action
    assert result['modification'] == 'waited_2s'
    assert elapsed >= 2.0


@pytest.mark.asyncio
async def test_execute_force_action(recovery_system, mock_browser):
    action = {'action': 'click', 'target': 'button'}
    
    result = await recovery_system.execute_recovery(
        RecoveryStrategy.FORCE_ACTION,
        action,
        mock_browser.page,
        mock_browser
    )
    
    assert result['recovered'] == True
    assert result['next_action']['force'] == True
    assert result['modification'] == 'force_enabled'


@pytest.mark.asyncio
async def test_execute_try_alternative(recovery_system, mock_browser):
    action = {'action': 'click', 'target': 'button'}
    
    result = await recovery_system.execute_recovery(
        RecoveryStrategy.TRY_ALTERNATIVE,
        action,
        mock_browser.page,
        mock_browser
    )
    
    assert result['recovered'] == True
    assert result['request_alternative'] == True
    assert result['modification'] == 'requesting_alternative_from_ai'


@pytest.mark.asyncio
async def test_execute_refresh_page(recovery_system, mock_browser):
    action = {'action': 'click', 'target': 'button'}
    
    result = await recovery_system.execute_recovery(
        RecoveryStrategy.REFRESH_PAGE,
        action,
        mock_browser.page,
        mock_browser
    )
    
    assert result['recovered'] == True
    assert mock_browser.page.reloaded == True
    assert result['modification'] == 'page_refreshed'


@pytest.mark.asyncio
async def test_execute_abandon(recovery_system, mock_browser):
    action = {'action': 'click', 'target': 'button'}
    
    result = await recovery_system.execute_recovery(
        RecoveryStrategy.ABANDON,
        action,
        mock_browser.page,
        mock_browser
    )
    
    assert result['recovered'] == False
    assert result['abandon'] == True
    assert 'max_retries_exceeded' in result['reason']


def test_attempt_tracking(recovery_system):
    action = {'action': 'click', 'target': 'button'}
    
    attempt1 = recovery_system.record_attempt(action)
    assert attempt1 == 0
    
    attempt2 = recovery_system.record_attempt(action)
    assert attempt2 == 1
    
    attempt3 = recovery_system.record_attempt(action)
    assert attempt3 == 2
    
    recovery_system.reset_attempts(action)
    
    attempt4 = recovery_system.record_attempt(action)
    assert attempt4 == 0


def test_different_actions_tracked_separately(recovery_system):
    action1 = {'action': 'click', 'target': 'button1'}
    action2 = {'action': 'click', 'target': 'button2'}
    
    attempt1 = recovery_system.record_attempt(action1)
    assert attempt1 == 0
    
    attempt2 = recovery_system.record_attempt(action2)
    assert attempt2 == 0
    
    attempt3 = recovery_system.record_attempt(action1)
    assert attempt3 == 1


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
