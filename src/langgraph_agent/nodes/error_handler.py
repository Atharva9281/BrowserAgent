from langsmith import traceable
from ..state import AgentState
from ..error_recovery import ErrorRecoverySystem, ErrorType, RecoveryStrategy


_recovery_system = ErrorRecoverySystem(max_retries=3)


def reset_recovery_system():
    """Reset per-action attempt counters. Call at the start of each new task run."""
    _recovery_system.reset_all_attempts()


@traceable(run_type="tool", name="handle_error")
async def handle_error_node(state: AgentState) -> dict:
    
    error = state.get('error')
    last_action = state.get('actions_taken', [{}])[-1] if state.get('actions_taken') else {}
    
    if not error:
        return {'should_continue': True}
    
    print(f"\n❌ ERROR: {error}")
    
    error_type = _recovery_system.classify_error(Exception(error))
    print(f"📋 Error type: {error_type.value}")
    
    attempt_num = _recovery_system.record_attempt(last_action)
    print(f"🔢 Attempt number: {attempt_num + 1}")
    
    strategy = _recovery_system.choose_recovery_strategy(
        error_type,
        last_action,
        attempt_num
    )
    print(f"🎯 Recovery strategy: {strategy.value}")
    
    from .browser_nodes import _browser_controller
    
    if not _browser_controller or not _browser_controller.page:
        return {
            'error': 'Browser not available for recovery',
            'should_continue': False
        }
    
    recovery_result = await _recovery_system.execute_recovery(
        strategy,
        last_action,
        _browser_controller.page,
        _browser_controller
    )
    
    if recovery_result.get('recovered'):
        print("✅ Recovery successful!")
        
        updates = {
            'error': None,
            'should_continue': True
        }
        
        if recovery_result.get('request_alternative'):
            updates['request_alternative_action'] = True
        elif recovery_result.get('next_action'):
            updates['next_action'] = recovery_result['next_action']
        
        return updates
    else:
        print("❌ Recovery failed")
        
        if recovery_result.get('abandon'):
            return {
                'error': 'Abandoned after max retries',
                'should_continue': False
            }
        elif recovery_result.get('escalate'):
            return {
                'error': 'Human intervention needed',
                'should_continue': False
            }
        else:
            return {
                'error': f"Recovery failed: {recovery_result.get('reason', 'unknown')}",
                'should_continue': False
            }
