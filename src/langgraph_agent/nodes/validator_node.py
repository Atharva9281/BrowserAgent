from langsmith import traceable
from ..state import AgentState
from ..validator import ActionValidator


_validator = None


@traceable(run_type="tool", name="validate_action")
async def validate_action_node(state: AgentState) -> dict:
    
    global _validator
    
    from .browser_nodes import _browser_controller
    
    if not _browser_controller or not _browser_controller.page:
        return {
            'validation_passed': False,
            'validation_message': 'Browser not available'
        }
    
    if _validator is None:
        _validator = ActionValidator(_browser_controller.page)
    
    actions_taken = state.get('actions_taken', [])
    if not actions_taken:
        return {'validation_passed': True}
    
    last_action = actions_taken[-1]
    
    before_state = state.get('before_action_state', {})
    after_state = {
        'current_url': state.get('current_url', ''),
        'page_title': state.get('page_title', ''),
        'interactive_elements': state.get('interactive_elements', []),
        'page_text': state.get('page_text', ''),
        'modal_open': state.get('modal_open', False),
        'forms_visible': state.get('forms_visible', False),
        'forms_count': state.get('forms_count', 0),
        'errors_visible': state.get('errors_visible', False),
        'dropdown_open': state.get('dropdown_open', False),
        'dropdown_options': state.get('dropdown_options', []),
        'error': state.get('error')
    }
    
    expected_outcome = last_action.get('validation_check', '')
    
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
    
    return {
        'validation_passed': validation_result['success'],
        'validation_result': validation_result,
        'validation_confidence': validation_result['confidence']
    }
