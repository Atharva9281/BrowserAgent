import sys
import threading
from pathlib import Path
from langsmith import traceable
from ..state import AgentState
from ..validator import ActionValidator

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from observability.performance_monitor import get_performance_monitor


_validator = None
_validator_lock = threading.Lock()


@traceable(run_type="tool", name="validate_action")
async def validate_action_node(state: AgentState) -> dict:

    global _validator

    from .browser_nodes import _browser_controller

    if not _browser_controller or not _browser_controller.page:
        return {
            'validation_passed': False,
            'validation_message': 'Browser not available',
            'error': 'Browser not available',
            'should_continue': False
        }

    with _validator_lock:
        if _validator is None:
            _validator = ActionValidator(_browser_controller.page)

    actions_taken = state.get('actions_taken', [])
    if not actions_taken:
        return {'validation_passed': True}

    last_action = actions_taken[-1]

    before_state = state.get('before_action_state', {})

    # Read live state from the browser so _check_state_changed can detect changes
    # (URL, title, modal) that happened after execute_action_node ran.
    live_url = _browser_controller.page.url
    try:
        live_title = await _browser_controller.page.title()
    except Exception:
        live_title = state.get('page_title', '')

    # Detect modal/dialog state live from the DOM — the LangGraph state value is
    # stale because extract_page_state_node hasn't run yet after this action.
    try:
        live_modal_open = await _browser_controller.page.evaluate(
            "() => document.querySelector('[role=\"dialog\"]') !== null"
        )
    except Exception:
        live_modal_open = state.get('modal_open', False)

    after_state = {
        'current_url': live_url,
        'page_title': live_title,
        'interactive_elements': state.get('interactive_elements', []),
        'page_text': state.get('page_text', ''),
        'modal_open': live_modal_open,
        'forms_visible': state.get('forms_visible', False),
        'forms_count': state.get('forms_count', 0),
        'errors_visible': state.get('errors_visible', False),
        'dropdown_open': state.get('dropdown_open', False),
        'dropdown_options': state.get('dropdown_options', []),
        'error': state.get('error'),
        'task': state.get('task', '')
    }
    
    expected_outcome = last_action.get('validation_check', '')

    _monitor = get_performance_monitor()
    with _monitor.time_operation('validation'):
        validation_result = await _validator.validate_action(
            last_action,
            before_state,
            after_state,
            expected_outcome
        )
    
    print(f"\n📋 VALIDATION: {validation_result['message']}")
    print(f"   Confidence: {validation_result['confidence']:.2f}")
    
    for check in validation_result['checks']:
        status = "✓" if check['passed'] else "✗"
        print(f"   {status} {check['name']}: {check['message']}")
    
    updates = {
        'validation_passed': validation_result['success'],
        'validation_result': validation_result,
        'validation_confidence': validation_result['confidence']
    }

    # Advance the sub-goal index here — after validation — so that we know
    # the action actually produced the expected change.  A bare Playwright
    # click success (no exception thrown) is NOT sufficient: the click could
    # land on the wrong element and the URL / page state stays the same.
    # Threshold: confidence >= 0.6 (step 1 navigation failure gave 0.48;
    # successful modal opens give 0.86+).
    next_action = state.get("next_action", {})
    action_type_for_adv = next_action.get("action", "")
    # task_complete / done / finish already advance (or terminate) in execute_action_node.
    # Don't touch the index here for those actions — it would cause a double-step.
    if (action_type_for_adv not in ("task_complete", "done", "finish")
            and validation_result['confidence'] >= 0.6
            and next_action.get("sub_goal_complete")):
        sub_goals = state.get("sub_goals", [])
        current_idx = state.get("current_goal_index", 0)
        next_idx = current_idx + 1
        updates["current_goal_index"] = next_idx
        print(f"   ✅ Sub-goal {current_idx + 1} complete → advancing to {next_idx + 1}/{len(sub_goals)}")

    # Bubble validation failures to the router for recovery
    if not validation_result['success']:
        updates['error'] = validation_result['message']
        updates['should_continue'] = False

    return updates
