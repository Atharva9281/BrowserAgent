from langsmith import traceable
from ..state import AgentState
from ..loop_detector import LoopDetector


_loop_detector = LoopDetector(history_size=10, loop_threshold=3)


@traceable(run_type="tool", name="check_for_loops")
def check_loop_node(state: AgentState) -> dict:
    
    actions_taken = state.get('actions_taken', [])
    if not actions_taken:
        return {'loop_detected': False}
    
    last_action = actions_taken[-1]
    
    page_state = {
        'current_url': state.get('current_url', ''),
        'page_title': state.get('page_title', ''),
        'interactive_elements': state.get('interactive_elements', []),
        'page_text': state.get('page_text', '')
    }
    
    _loop_detector.record_action(last_action, page_state)
    
    loop_info = _loop_detector.detect_loop()
    
    if loop_info:
        print(f"\n🔴 LOOP DETECTED!")
        print(f"   Type: {loop_info['type']}")
        print(f"   Details: {loop_info['message']}")
        
        suggestion = _loop_detector.get_alternative_suggestion(loop_info)
        print(f"   Suggestion: {suggestion}")
        
        return {
            'loop_detected': True,
            'loop_info': loop_info,
            'loop_breaking_suggestion': suggestion,
            'request_alternative_action': True
        }
    
    return {
        'loop_detected': False
    }


@traceable(run_type="tool", name="reset_loop_detector")
def reset_loop_detector_node(state: AgentState) -> dict:

    _loop_detector.reset()
    print("🔄 Loop detector reset")

    # Also clear error-recovery attempt counts so stale counts from a previous
    # interactive-mode run don't cause premature ABANDON on the new task.
    from .error_handler import reset_recovery_system
    reset_recovery_system()
    print("🔄 Recovery attempt counts reset")

    return {}
