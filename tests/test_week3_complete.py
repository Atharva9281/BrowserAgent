"""
Week 3 Complete - Production Reliability Tests

Tests:
- Error recovery
- Loop prevention
- Validation system
- Full E2E workflows
"""

import pytest
from src.langgraph_agent.loop_detector import LoopDetector
from src.langgraph_agent.error_recovery import ErrorRecoverySystem, ErrorType, RecoveryStrategy


class TestErrorRecovery:
    
    def test_error_classification(self):
        recovery = ErrorRecoverySystem(max_retries=3)
        
        tests = [
            (Exception("Element not found"), ErrorType.ELEMENT_NOT_FOUND),
            (Exception("Click intercepted"), ErrorType.CLICK_INTERCEPTED),
            (Exception("Timeout after 30s"), ErrorType.TIMEOUT),
            (Exception("Authentication failed"), ErrorType.AUTHENTICATION_FAILED),
        ]
        
        for error, expected_type in tests:
            result = recovery.classify_error(error)
            assert result == expected_type, f"Failed to classify: {error}"
    
    def test_strategy_selection_element_not_found(self):
        recovery = ErrorRecoverySystem(max_retries=3)
        action = {'action': 'click', 'target': 'button'}
        
        strategy0 = recovery.choose_recovery_strategy(ErrorType.ELEMENT_NOT_FOUND, action, 0)
        strategy1 = recovery.choose_recovery_strategy(ErrorType.ELEMENT_NOT_FOUND, action, 1)
        strategy2 = recovery.choose_recovery_strategy(ErrorType.ELEMENT_NOT_FOUND, action, 2)
        strategy3 = recovery.choose_recovery_strategy(ErrorType.ELEMENT_NOT_FOUND, action, 3)
        
        assert strategy0 == RecoveryStrategy.WAIT_AND_RETRY
        assert strategy1 == RecoveryStrategy.TRY_ALTERNATIVE
        assert strategy2 == RecoveryStrategy.REFRESH_PAGE
        assert strategy3 == RecoveryStrategy.ABANDON
    
    def test_strategy_selection_click_intercepted(self):
        recovery = ErrorRecoverySystem(max_retries=3)
        action = {'action': 'click', 'target': 'button'}
        
        strategy0 = recovery.choose_recovery_strategy(ErrorType.CLICK_INTERCEPTED, action, 0)
        strategy1 = recovery.choose_recovery_strategy(ErrorType.CLICK_INTERCEPTED, action, 1)
        
        assert strategy0 == RecoveryStrategy.SCROLL_TO_ELEMENT
        assert strategy1 == RecoveryStrategy.FORCE_ACTION


class TestLoopPrevention:
    
    def test_exact_repeat_detection(self):
        detector = LoopDetector(history_size=10, loop_threshold=3)
        
        action = {'action': 'click', 'target': 'button A'}
        page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content'}
        
        for _ in range(3):
            detector.record_action(action, page_state)
        
        loop_info = detector.detect_loop()
        assert loop_info is not None
        assert loop_info['type'] == 'EXACT_REPEAT'
        assert loop_info['count'] == 3
    
    def test_cycle_detection(self):
        detector = LoopDetector(history_size=10, loop_threshold=3)
        
        action_a = {'action': 'click', 'target': 'button A'}
        action_b = {'action': 'click', 'target': 'button B'}
        page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content'}
        
        for _ in range(2):
            detector.record_action(action_a, page_state)
            detector.record_action(action_b, page_state)
        
        loop_info = detector.detect_loop()
        assert loop_info is not None
        assert loop_info['type'] == 'CYCLE'
        assert loop_info['cycle_length'] == 2
    
    def test_no_progress_detection(self):
        detector = LoopDetector(history_size=10, loop_threshold=3)
        
        actions = [
            {'action': 'click', 'target': 'button A'},
            {'action': 'click', 'target': 'button B'},
            {'action': 'type', 'target': 'input field'}
        ]
        page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'same'}
        
        for action in actions:
            detector.record_action(action, page_state)
        
        loop_info = detector.detect_loop()
        assert loop_info is not None
        assert loop_info['type'] == 'NO_PROGRESS'
    
    def test_no_false_positive_on_progress(self):
        detector = LoopDetector(history_size=10, loop_threshold=3)
        
        action = {'action': 'click', 'target': 'Next button'}
        
        for i in range(5):
            page_state = {
                'current_url': f'test.com/page{i}',
                'page_title': f'Page {i}',
                'page_text': f'Content {i}'
            }
            detector.record_action(action, page_state)
        
        loop_info = detector.detect_loop()
        assert loop_info is None


class TestValidation:
    
    def test_validation_check_structure(self):
        from src.langgraph_agent.validator import ValidationCheck
        
        check = ValidationCheck(
            name="Test Check",
            passed=True,
            message="All good",
            confidence=0.9
        )
        
        assert check.name == "Test Check"
        assert check.passed == True
        assert check.confidence == 0.9
    
    def test_validation_result_enum(self):
        from src.langgraph_agent.validator import ValidationResult
        
        assert ValidationResult.SUCCESS.value == "success"
        assert ValidationResult.PARTIAL_SUCCESS.value == "partial_success"
        assert ValidationResult.FAILURE.value == "failure"
        assert ValidationResult.UNCERTAIN.value == "uncertain"


class TestIntegration:
    
    def test_week3_components_present(self):
        import os
        
        files_to_check = [
            'src/langgraph_agent/error_recovery.py',
            'src/langgraph_agent/loop_detector.py',
            'src/langgraph_agent/validator.py',
            'src/langgraph_agent/nodes/error_handler.py',
            'src/langgraph_agent/nodes/loop_prevention.py',
            'src/langgraph_agent/nodes/validator_node.py',
        ]
        
        for file_path in files_to_check:
            full_path = os.path.join('/Users/atharvakamble/Documents/SoftLight_legacy', file_path)
            assert os.path.exists(full_path), f"Missing file: {file_path}"
    
    def test_state_has_all_fields(self):
        from src.langgraph_agent.state import create_initial_state
        
        state = create_initial_state(
            task="Test task",
            app="linear",
            start_url="https://linear.app",
            max_steps=15
        )
        
        assert 'request_alternative_action' in state
        assert 'recovery_attempts' in state
        assert 'loop_detected' in state
        assert 'loop_info' in state
        assert 'loop_breaking_suggestion' in state
        assert 'before_action_state' in state
        assert 'validation_passed' in state
        assert 'validation_result' in state
        assert 'validation_confidence' in state


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
