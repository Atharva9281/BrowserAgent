"""
Test Loop Detection System

Tests all loop detection types:
1. Exact repeat - same action multiple times
2. Cycle - repeating sequence of actions
3. No progress - page state unchanged
"""

import pytest
from src.langgraph_agent.loop_detector import LoopDetector


def test_exact_repeat_detection():
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action = {'action': 'click', 'target': 'button A'}
    page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content'}
    
    for _ in range(3):
        detector.record_action(action, page_state)
    
    loop_info = detector.detect_loop()
    assert loop_info is not None
    assert loop_info['type'] == 'EXACT_REPEAT'
    assert loop_info['count'] == 3
    assert 'button A' in loop_info['message']


def test_exact_repeat_below_threshold():
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action = {'action': 'click', 'target': 'button A'}
    page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content'}
    
    for _ in range(2):
        detector.record_action(action, page_state)
    
    loop_info = detector.detect_loop()
    assert loop_info is None


def test_cycle_detection_2_actions():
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
    assert len(loop_info['actions']) == 2


def test_cycle_detection_3_actions():
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action_a = {'action': 'click', 'target': 'button A'}
    action_b = {'action': 'click', 'target': 'button B'}
    action_c = {'action': 'type', 'target': 'input field'}
    page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content'}
    
    for _ in range(2):
        detector.record_action(action_a, page_state)
        detector.record_action(action_b, page_state)
        detector.record_action(action_c, page_state)
    
    loop_info = detector.detect_loop()
    assert loop_info is not None
    assert loop_info['type'] == 'CYCLE'
    assert loop_info['cycle_length'] == 3


def test_no_progress_detection():
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    actions = [
        {'action': 'click', 'target': 'button A'},
        {'action': 'click', 'target': 'button B'},
        {'action': 'type', 'target': 'input field'}
    ]
    page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'same content'}
    
    for action in actions:
        detector.record_action(action, page_state)
    
    loop_info = detector.detect_loop()
    assert loop_info is not None
    assert loop_info['type'] == 'NO_PROGRESS'
    assert loop_info['count'] == 3
    assert len(loop_info['actions']) == 3


def test_no_false_positives_different_actions():
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    actions = [
        {'action': 'click', 'target': 'button A'},
        {'action': 'type', 'target': 'input field'},
        {'action': 'click', 'target': 'submit'}
    ]
    
    for i, action in enumerate(actions):
        page_state = {
            'current_url': 'test.com',
            'page_title': f'Page {i}',
            'page_text': f'Content {i}'
        }
        detector.record_action(action, page_state)
    
    loop_info = detector.detect_loop()
    assert loop_info is None


def test_no_false_positives_changing_page():
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action = {'action': 'click', 'target': 'next button'}
    
    for i in range(3):
        page_state = {
            'current_url': f'test.com/page{i}',
            'page_title': f'Page {i}',
            'page_text': f'Content {i}'
        }
        detector.record_action(action, page_state)
    
    loop_info = detector.detect_loop()
    assert loop_info is None


def test_alternative_suggestion_exact_repeat():
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action = {'action': 'click', 'target': 'button A'}
    page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content'}
    
    for _ in range(3):
        detector.record_action(action, page_state)
    
    loop_info = detector.detect_loop()
    suggestion = detector.get_alternative_suggestion(loop_info)
    
    assert 'DIFFERENT' in suggestion or 'different' in suggestion
    assert 'button A' in suggestion


def test_alternative_suggestion_cycle():
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action_a = {'action': 'click', 'target': 'button A'}
    action_b = {'action': 'click', 'target': 'button B'}
    page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content'}
    
    for _ in range(2):
        detector.record_action(action_a, page_state)
        detector.record_action(action_b, page_state)
    
    loop_info = detector.detect_loop()
    suggestion = detector.get_alternative_suggestion(loop_info)
    
    assert 'cycle' in suggestion.lower() or 'different' in suggestion.lower()


def test_alternative_suggestion_no_progress():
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
    suggestion = detector.get_alternative_suggestion(loop_info)
    
    assert 'wait' in suggestion.lower() or 'refresh' in suggestion.lower()


def test_reset():
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action = {'action': 'click', 'target': 'button A'}
    page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content'}
    
    for _ in range(3):
        detector.record_action(action, page_state)
    
    assert detector.detect_loop() is not None
    
    detector.reset()
    
    assert detector.detect_loop() is None
    assert len(detector.history) == 0


def test_history_size_limit():
    detector = LoopDetector(history_size=5, loop_threshold=3)
    
    action = {'action': 'click', 'target': 'button'}
    page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content'}
    
    for i in range(10):
        detector.record_action(action, page_state)
    
    assert len(detector.history) == 5


def test_page_state_hash_sensitive_to_url():
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action = {'action': 'click', 'target': 'button'}
    
    page1 = {'current_url': 'test.com/page1', 'page_title': 'Test', 'page_text': 'content'}
    page2 = {'current_url': 'test.com/page2', 'page_title': 'Test', 'page_text': 'content'}
    
    sig1 = detector.record_action(action, page1)
    sig2 = detector.record_action(action, page2)
    
    assert sig1.page_state_hash != sig2.page_state_hash


def test_page_state_hash_sensitive_to_content():
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action = {'action': 'click', 'target': 'button'}
    
    page1 = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content1'}
    page2 = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content2'}
    
    sig1 = detector.record_action(action, page1)
    sig2 = detector.record_action(action, page2)
    
    assert sig1.page_state_hash != sig2.page_state_hash


def test_configurable_threshold():
    detector = LoopDetector(history_size=10, loop_threshold=5)
    
    action = {'action': 'click', 'target': 'button'}
    page_state = {'current_url': 'test.com', 'page_title': 'Test', 'page_text': 'content'}
    
    for _ in range(4):
        detector.record_action(action, page_state)
    
    assert detector.detect_loop() is None
    
    detector.record_action(action, page_state)
    
    assert detector.detect_loop() is not None


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
