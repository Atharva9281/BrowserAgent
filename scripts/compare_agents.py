"""
Agent Comparison Script

Compare old agent (src/agent.py) vs new agent (src/agent_v2.py) on the same task.

Usage:
    python scripts/compare_agents.py
    python scripts/compare_agents.py --task "Create project ComparisonTest"
"""

import sys
import time
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))


def run_old_agent(task: str, app: str = "linear") -> dict:
    """
    Run the old agent from src/agent.py
    
    Returns:
        Dict with results: {success, duration, steps, error}
    """
    print(f"\n{'='*60}")
    print(f"📊 Testing OLD Agent (src/agent.py)")
    print(f"{'='*60}\n")
    
    start_time = time.time()
    
    try:
        from agent import main as old_agent_main
        
        print(f"⏳ Running old agent...")
        print(f"   Task: {task}")
        print(f"   App: {app}\n")
        
        result = old_agent_main(task_description=task, app=app)
        
        duration = time.time() - start_time
        
        if result and isinstance(result, dict):
            success = result.get('success', False)
            steps = len(result.get('actions', []))
            error = result.get('error')
        else:
            success = False
            steps = 0
            error = "Unknown result format"
        
        print(f"\n{'='*60}")
        print(f"Old Agent Result:")
        print(f"   Success: {'✅' if success else '❌'}")
        print(f"   Duration: {duration:.1f}s")
        print(f"   Steps: {steps}")
        if error:
            print(f"   Error: {error}")
        print(f"{'='*60}\n")
        
        return {
            'success': success,
            'duration': duration,
            'steps': steps,
            'error': error
        }
        
    except ImportError as e:
        print(f"⚠️  Old agent not found or incompatible: {e}")
        print(f"   Skipping old agent test\n")
        return {
            'success': False,
            'duration': 0,
            'steps': 0,
            'error': f'Import error: {e}'
        }
    except Exception as e:
        duration = time.time() - start_time
        print(f"❌ Old agent failed: {e}\n")
        return {
            'success': False,
            'duration': duration,
            'steps': 0,
            'error': str(e)
        }


def run_new_agent(task: str, app: str = "linear") -> dict:
    """
    Run the new agent from src/agent_v2.py
    
    Returns:
        Dict with results: {success, duration, steps, error}
    """
    print(f"\n{'='*60}")
    print(f"📊 Testing NEW Agent (src/agent_v2.py)")
    print(f"{'='*60}\n")
    
    start_time = time.time()
    
    try:
        from agent_v2 import run_agent
        
        print(f"⏳ Running new agent...")
        print(f"   Task: {task}")
        print(f"   App: {app}\n")
        
        result = run_agent(task=task, app=app, max_steps=15)
        
        duration = time.time() - start_time
        
        success = result.get('success', False) if result else False
        steps = result.get('step_count', 0) if result else 0
        error = result.get('error') if result else None
        
        print(f"\n{'='*60}")
        print(f"New Agent Result:")
        print(f"   Success: {'✅' if success else '❌'}")
        print(f"   Duration: {duration:.1f}s")
        print(f"   Steps: {steps}")
        if error:
            print(f"   Error: {error}")
        print(f"{'='*60}\n")
        
        return {
            'success': success,
            'duration': duration,
            'steps': steps,
            'error': error,
            'dataset_path': result.get('dataset_path') if result else None
        }
        
    except Exception as e:
        duration = time.time() - start_time
        print(f"❌ New agent failed: {e}\n")
        import traceback
        traceback.print_exc()
        return {
            'success': False,
            'duration': duration,
            'steps': 0,
            'error': str(e)
        }


def compare_results(old_result: dict, new_result: dict, task: str):
    """Print comparison table."""
    
    print(f"\n{'='*70}")
    print(f"📊 COMPARISON RESULTS")
    print(f"{'='*70}")
    print(f"Task: {task}\n")
    
    print(f"{'Metric':<25} {'Old Agent':<20} {'New Agent':<20}")
    print(f"{'-'*70}")
    
    old_success = '✅ Yes' if old_result['success'] else '❌ No'
    new_success = '✅ Yes' if new_result['success'] else '❌ No'
    print(f"{'Success':<25} {old_success:<20} {new_success:<20}")
    
    print(f"{'Duration (seconds)':<25} {old_result['duration']:<20.1f} {new_result['duration']:<20.1f}")
    
    print(f"{'Steps Taken':<25} {old_result['steps']:<20} {new_result['steps']:<20}")
    
    if old_result['error']:
        print(f"\n{'Old Agent Error:':<25} {old_result['error']}")
    
    if new_result['error']:
        print(f"\n{'New Agent Error:':<25} {new_result['error']}")
    
    if new_result.get('dataset_path'):
        print(f"\n{'Dataset Path:':<25} {new_result['dataset_path']}")
    
    print(f"\n{'='*70}")
    
    print(f"\n🏆 VERDICT:")
    
    if new_result['success'] and not old_result['success']:
        print(f"   🎉 NEW AGENT WINS!")
        print(f"   → New agent succeeded where old failed")
    elif old_result['success'] and not new_result['success']:
        print(f"   ⚠️  OLD AGENT WINS!")
        print(f"   → Old agent succeeded where new failed")
        print(f"   → New agent needs improvement")
    elif new_result['success'] and old_result['success']:
        if new_result['steps'] < old_result['steps']:
            print(f"   ✨ NEW AGENT MORE EFFICIENT!")
            print(f"   → Completed in fewer steps ({new_result['steps']} vs {old_result['steps']})")
        elif new_result['duration'] < old_result['duration']:
            print(f"   ⚡ NEW AGENT FASTER!")
            print(f"   → Completed in less time ({new_result['duration']:.1f}s vs {old_result['duration']:.1f}s)")
        else:
            print(f"   🤝 BOTH WORK!")
            print(f"   → Similar performance")
    else:
        print(f"   ❌ BOTH FAILED!")
        print(f"   → Both agents need work on this task")
    
    print(f"\n{'='*70}\n")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Compare old and new agents on the same task"
    )
    parser.add_argument(
        "--task",
        type=str,
        default="Create project AgentComparisonTest in Linear",
        help="Task to test both agents with"
    )
    parser.add_argument(
        "--app",
        type=str,
        default="linear",
        help="App to test (linear, notion)"
    )
    
    args = parser.parse_args()
    
    print("\n" + "="*70)
    print("🔬 AGENT COMPARISON TOOL")
    print("="*70)
    print(f"\nTask: {args.task}")
    print(f"App: {args.app}")
    print(f"\nThis will run BOTH agents sequentially and compare results.")
    print(f"Please wait for both to complete...\n")
    
    old_result = run_old_agent(args.task, args.app)
    
    time.sleep(2)
    
    new_result = run_new_agent(args.task, args.app)
    
    compare_results(old_result, new_result, args.task)


if __name__ == "__main__":
    main()
