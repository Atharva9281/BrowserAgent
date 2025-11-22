"""
LangGraph State Machine - Production-grade orchestration for web automation

This module defines the state graph that coordinates task execution with:
- ReAct reasoning pattern for better decision making
- Multi-step goal decomposition and tracking
- Comprehensive error handling and recovery
- Full observability via LangSmith

Graph Flow:
    parse_task → extract_page_state → decide_action → execute_action
                        ↑__________________________________|
                        (loop while should_continue=True)

Each node is async and returns state updates that get merged into AgentState.
"""

from typing import Any
from langgraph.graph import StateGraph, END
from langsmith import traceable
from .state import AgentState, append_to_scratchpad
from .nodes.browser_nodes import (
    browser_setup_node,
    extract_page_state_node, 
    browser_teardown_node
)
from .nodes.recorder import (
    start_recording,
    record_metadata,
    record_action_node,
    finalize_recording
)
from .nodes.planner import (
    decompose_goal_node,
    decide_action_react_node,
    match_element_node,
    validate_action_react_node
)
from .nodes.error_handler import handle_error_node
from .nodes.loop_prevention import check_loop_node, reset_loop_detector_node
from .nodes.validator_node import validate_action_node

# Lazy-load RAG on first use (fast startup)
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from rag.gemini_rag import load_rag
from rag.rag_selector import RAGSelector

_rag_instance = None
_selector = None
_rag_load_attempted = False

def get_rag():
    """Lazy-load RAG on first use"""
    global _rag_instance, _selector, _rag_load_attempted
    
    if _rag_load_attempted:
        return _rag_instance, _selector
    
    _rag_load_attempted = True
    
    try:
        print("🔄 Loading RAG (first use)...")
        _rag_instance = load_rag()
        if _rag_instance:
            _selector = RAGSelector(_rag_instance)
            print("✅ RAG loaded successfully")
        else:
            print("⚠️  RAG vector store not built yet")
    except Exception as e:
        print(f"⚠️  RAG loading failed: {e}")
        print(f"   Agent will work without RAG")
        _rag_instance = None
        _selector = None
    
    return _rag_instance, _selector


@traceable(run_type="tool", name="parse_task")
def parse_task_node(state: AgentState) -> dict[str, Any]:
    """
    Parse user task into structured goal with optional sub-goal decomposition.
    
    This node:
    1. Extracts the main goal from natural language task
    2. Identifies the target application
    3. (Future) Decomposes complex tasks into sub-goals
    
    Args:
        state: Current agent state with 'task' field
        
    Returns:
        Dict with 'goal' and optional 'sub_goals' to merge into state
        
    Example:
        Input:  {"task": "Create a new project called TestProject in Linear"}
        Output: {
            "goal": "Create project named TestProject",
            "sub_goals": [
                "Navigate to projects page",
                "Click create button", 
                "Fill project form",
                "Submit form"
            ]
        }
    """
    try:
        task = state["task"]
        app = state.get("app", "linear")
        
        # Simple goal extraction (v1)
        # TODO: Use LLM to parse complex tasks and extract parameters
        goal = f"Execute task: {task} in {app}"
        
        print(f"\n📋 Parsing Task")
        print(f"   Input: {task}")
        print(f"   Goal: {goal}")
        print(f"   App: {app}")
        
        # Add to scratchpad for ReAct pattern
        scratchpad_entry = f"Task: {task}\nGoal: {goal}\n"
        
        # Start dataset recording
        dataset_path = start_recording(task=task, app=app)
        if dataset_path:
            # Record initial metadata
            record_metadata(dataset_path, {
                "task": task,
                "goal": goal,
                "app": app,
                "start_url": state.get("start_url", ""),
                "max_steps": state.get("max_steps", 15)
            })
        
        # Decompose into sub-goals using AI
        decomposition = decompose_goal_node(state)
        sub_goals = decomposition.get("sub_goals", [goal])
        
        return {
            "goal": goal,
            "scratchpad": state.get("scratchpad", "") + scratchpad_entry,
            "dataset_path": dataset_path,
            "sub_goals": sub_goals,
            "current_goal_index": 0,
            "max_steps": decomposition.get("max_steps", 15)
        }
        
    except Exception as e:
        print(f"❌ Parse task error: {e}")
        return {
            "error": f"Failed to parse task: {str(e)}",
            "should_continue": False
        }




@traceable(run_type="tool", name="execute_action")
async def execute_action_node(state: AgentState) -> dict[str, Any]:
    """
    Execute the decided action and observe the result.
    
    This node:
    1. Takes the action from 'next_action' field
    2. Executes it via browser controller
    3. Observes the result
    4. Updates action history
    5. Increments step count
    
    Args:
        state: Current agent state with 'next_action'
        
    Returns:
        Dict with execution results and updated state
        
    Example Output:
        {
            "step_count": 5,
            "actions_taken": [..., {"step": 5, "action": "click", "observation": "Modal opened"}],
            "scratchpad": "...\\nObservation: Modal opened with project form\\n",
            "should_continue": True
        }
    """
    action = state.get("next_action", {})
    step_count = state.get("step_count", 0) + 1
    action_type = action.get("action", "unknown")
    
    before_action_state = {
        'current_url': state.get('current_url', ''),
        'page_title': state.get('page_title', ''),
        'interactive_elements': state.get('interactive_elements', []),
        'page_text': state.get('page_text', ''),
        'modal_open': state.get('modal_open', False),
        'forms_visible': state.get('forms_visible', False),
        'forms_count': state.get('forms_count', 0),
        'dropdown_open': state.get('dropdown_open', False),
        'dropdown_options': state.get('dropdown_options', [])
    }
    
    print(f"\n🎬 Executing Action")
    print(f"   Step: {step_count}")
    print(f"   Action: {action_type}")
    
    try:
        from .nodes.browser_nodes import get_browser_controller
        browser = get_browser_controller()
        
        observation = ""
        success = True
        
        if action_type == "wait":
            import asyncio
            await asyncio.sleep(0.5)
            observation = "Waited 0.5 seconds for page to load"
            
        elif action_type == "done":
            # Check if this is the final sub-goal or entire task is done
            current_idx = state.get("current_goal_index", 0)
            sub_goals = state.get("sub_goals", [])
            
            # If this is the last sub-goal, mark task as complete
            if current_idx >= len(sub_goals) - 1:
                observation = "Task completed successfully!"
                print(f"   Result: {observation}")
                
                # SMART RAG AUTO-UPDATE: Intelligently add successful tasks to RAG
                rag_instance, selector = get_rag()
                if rag_instance and selector:
                    try:
                        dataset_path = state.get("dataset_path")
                        
                        if dataset_path and Path(dataset_path).exists():
                            dataset_dir = Path(dataset_path)
                            metadata_file = dataset_dir / "metadata.json"
                            
                            if not metadata_file.exists():
                                print(f"⚠️  metadata.json missing in {dataset_dir}")
                            else:
                                print(f"\n{'='*60}")
                                print(f"🧠 SMART RAG UPDATE")
                                print(f"{'='*60}")
                                
                                stats_payload = {
                                    "step_count": state.get("step_count", step_count),
                                    "error": state.get("error"),
                                    "validation_message": state.get("validation_message", ""),
                                    "current_url": state.get("current_url", ""),
                                    "goal": state.get("goal", ""),
                                    "task": state.get("task", ""),
                                    "page_text": state.get("page_text", ""),
                                    "sub_goals": state.get("sub_goals", []),
                                }
                                
                                finalize_recording(dataset_path, success=True, stats=stats_payload)
                                
                                decision = selector.should_add_task(str(metadata_file), verbose=True)
                                
                                if decision["should_add"]:
                                    rag_instance.add_new_task(str(metadata_file))
                                    
                                    stats = rag_instance.get_stats()
                                    print(f"\n   ✅ Task added to RAG!")
                                    print(f"   📊 Total unique tasks: {stats.get('document_count', '?')}")
                                else:
                                    print(f"\n   ⏭️  {decision['reason']}")
                                
                                print(f"{'='*60}\n")
                        else:
                            print(f"⚠️  Dataset path not found, cannot update RAG")
                    except Exception as e:
                        print(f"⚠️  RAG update error: {e}")
                
                return {
                    "step_count": step_count,
                    "scratchpad": state.get("scratchpad", "") + f"\nObservation: {observation}\n",
                    "should_continue": False,  # Stop the graph
                    "success": True
                }
            else:
                # Advance to next sub-goal
                observation = f"Sub-goal {current_idx + 1}/{len(sub_goals)} completed, moving to next"
                print(f"   Result: {observation}")
                return {
                    "step_count": step_count,
                    "current_goal_index": current_idx + 1,
                    "scratchpad": state.get("scratchpad", "") + f"\nObservation: {observation}\n",
                    "should_continue": True
                }
            
        elif action_type == "click":
            if browser:
                try:
                    found_element = action.get("found_element")
                    
                    if found_element:
                        # Use multi-view detected element
                        selector = found_element.get("selector")
                        position = found_element.get("position")
                        strategy = found_element.get("strategy", "unknown")
                        
                        print(f"     🎯 Clicking via {strategy}:")
                        print(f"        Selector: {selector}")
                        print(f"        Role: {found_element.get('role')}")
                        print(f"        Name: {found_element.get('name')}")
                        
                        # Click using selector (most reliable) - ASYNC
                        locator = browser.page.locator(selector).first
                        if await locator.is_visible():
                            await locator.click()
                            observation = f"Clicked {found_element.get('role')}: {found_element.get('name')}"
                            success = True
                        else:
                            observation = f"Element not visible: {selector}"
                            success = False
                    else:
                        # Fallback to old method
                        element_id = action.get("element_id", 0)
                        elements = state.get("interactive_elements", [])
                        action_dict = {'action': 'click', 'element_id': element_id}
                        observation = await browser.execute_action(action_dict, elements)
                        success = "Error" not in observation
                    
                    # Wait for page to settle after click - ASYNC
                    if success:
                        import asyncio
                        await asyncio.sleep(0.5)
                except Exception as e:
                    observation = f"Click failed: {e}"
                    success = False
                    import traceback
                    traceback.print_exc()
            else:
                observation = f"Browser not available"
                
        elif action_type == "type":
            # Get the actual text to type from 'value' field (not 'target' which is the element description)
            text = action.get("value", action.get("text", ""))
            found_element = action.get("found_element")
            
            if browser and browser.page:
                try:
                    if found_element and found_element.get("selector"):
                        # Use the selector from element detector (much more reliable!)
                        selector = found_element.get("selector")
                        print(f"     🎯 Typing into: {selector}")
                        
                        locator = browser.page.locator(selector).first
                        
                        # Click to focus
                        await locator.click()
                        await browser.page.wait_for_timeout(300)
                        
                        # Clear existing text
                        import platform
                        select_all = "Meta+a" if platform.system() == "Darwin" else "Control+a"
                        await browser.page.keyboard.press(select_all)
                        await browser.page.keyboard.press("Backspace")
                        
                        # Type new text
                        await locator.fill(text)  # fill() is more reliable than keyboard.type()
                        await browser.page.wait_for_timeout(500)
                        
                        observation = f"Typed '{text}' into {found_element.get('name', 'field')}"
                        success = True
                    else:
                        # Fallback to old method if no found_element
                        element_id = action.get("element_id", 0)
                        elements = state.get("interactive_elements", [])
                        action_dict = {
                            'action': 'type',
                            'element_id': element_id,
                            'text': text
                        }
                        observation = await browser.execute_action(action_dict, elements)
                        success = "Error" not in observation
                except Exception as e:
                    observation = f"Type failed: {e}"
                    success = False
                    import traceback
                    traceback.print_exc()
            else:
                observation = f"Browser not available - simulated typing: {text}"
                success = False
                
        elif action_type == "scroll":
            if browser:
                try:
                    action_dict = {
                        'action': 'scroll',
                        'direction': action.get('target', 'down')
                    }
                    observation = await browser.execute_action(action_dict, [])
                    success = True
                except Exception as e:
                    observation = f"Scroll failed: {e}"
                    success = False
            else:
                observation = "Browser not available - simulated scroll"
                
        elif action_type == "navigate":
            url = action.get("target", "")
            if browser:
                try:
                    await browser.navigate_to_url(url)
                    observation = f"Navigated to {url}"
                    success = True
                except Exception as e:
                    observation = f"Navigation failed: {e}"
                    success = False
            else:
                observation = f"Browser not available - would navigate to {url}"
                
        else:
            observation = f"Unknown action: {action_type}"
            success = False
        
        print(f"   Result: {observation}")
        
        # Update action history
        actions_taken = state.get("actions_taken", []).copy()
        actions_taken.append({
            "step": step_count,
            "action": action_type,
            "element_id": action.get("element_id"),
            "observation": observation,
            "reasoning": action.get("reasoning", ""),
            "validation_check": action.get("validation_check", ""),
            "confidence": action.get("confidence", 0.8),
            "target": action.get("target", "")
        })
        
        # Update scratchpad with observation (ReAct pattern)
        scratchpad_update = f"Observation: {observation}\n\n"
        
        # Determine if should continue
        sub_goals = state.get("sub_goals", [])
        current_idx = state.get("current_goal_index", 0)
        all_goals_complete = current_idx >= len(sub_goals)
        should_continue = not all_goals_complete
        
        # Record this action to dataset (non-blocking)
        try:
            record_action_node(state)
        except Exception as e:
            print(f"⚠️  Recording failed (non-fatal): {e}")
        
        return {
            "step_count": step_count,
            "actions_taken": actions_taken,
            "scratchpad": state.get("scratchpad", "") + scratchpad_update,
            "should_continue": should_continue,
            "before_action_state": before_action_state
        }
        
    except Exception as e:
        print(f"❌ Execute action error: {e}")
        import traceback
        traceback.print_exc()
        return {
            "error": str(e),
            "step_count": step_count,
            "actions_taken": state.get("actions_taken", []) + [{
                "step": step_count,
                "action": action_type,
                "element_id": action.get("element_id"),
                "observation": f"Error: {str(e)}",
                "reasoning": action.get("reasoning", "")
            }],
            "before_action_state": before_action_state
        }


def route_after_error_handling(state: AgentState) -> str:
    if state.get("should_continue"):
        print("\n✅ Recovery successful, continuing...")
        return "continue"
    else:
        print("\n🛑 Recovery failed, ending")
        return "end"


def build_agent_graph() -> StateGraph:
    """
    Build and compile the production agent state graph.
    
    Graph Structure:
        START
          ↓
        parse_task (parse user input into goal)
          ↓
        browser_setup (launch browser, authenticate)
          ↓
        extract_page_state (get current page info)
          ↓
        decide_action (AI decides next action)
          ↓
        execute_action (perform the action)
          ↓
        route_after_execution?
          ├─ continue → extract_page_state (loop)
          └─ end → browser_teardown → END
    
    Returns:
        Compiled StateGraph ready for execution
        
    Usage:
        graph = build_agent_graph()
        result = await graph.ainvoke(initial_state)
    """
    # Initialize graph with AgentState type
    workflow = StateGraph(AgentState)
    
    # Add all nodes
    workflow.add_node("parse_task", parse_task_node)
    workflow.add_node("browser_setup", browser_setup_node)
    workflow.add_node("extract_page_state", extract_page_state_node)
    workflow.add_node("decide_action", decide_action_react_node)
    workflow.add_node("match_element", match_element_node)
    workflow.add_node("execute_action", execute_action_node)
    workflow.add_node("validate_action", validate_action_node)
    workflow.add_node("handle_error", handle_error_node)
    workflow.add_node("check_loop", check_loop_node)
    workflow.add_node("reset_loop", reset_loop_detector_node)
    workflow.add_node("browser_teardown", browser_teardown_node)
    
    # Define linear edges
    workflow.set_entry_point("parse_task")
    workflow.add_edge("parse_task", "reset_loop")
    workflow.add_edge("reset_loop", "browser_setup")
    workflow.add_edge("browser_setup", "extract_page_state")
    workflow.add_edge("extract_page_state", "decide_action")
    workflow.add_edge("decide_action", "match_element")
    workflow.add_edge("match_element", "execute_action")
    workflow.add_edge("execute_action", "validate_action")
    
    # Add conditional edge after validation
    def route_after_validation(state: AgentState) -> str:
        if state.get("error"):
            return "handle_error"
        next_action = state.get("next_action", {})
        if next_action.get("action") == "done" or not state.get("should_continue", True):
            print("\n✅ Agent completed task - ending execution")
            return "end"
        step_count = state.get("step_count", 0)
        max_steps = state.get("max_steps", 15)
        if step_count >= max_steps:
            print("\n⚠️  Max steps reached - ending execution")
            return "end"
        return "check_loop"
    
    workflow.add_conditional_edges(
        "validate_action",
        route_after_validation,
        {
            "handle_error": "handle_error",
            "check_loop": "check_loop",
            "end": "browser_teardown"
        }
    )
    
    # Add conditional edge after loop checking
    def route_after_loop_check(state: AgentState) -> str:
        next_action = state.get('next_action', {})
        if next_action.get('action') == 'done':
            return "end"
        
        step_count = state.get("step_count", 0)
        max_steps = state.get("max_steps", 15)
        if step_count >= max_steps:
            return "end"
        
        if not state.get("should_continue", True):
            print("\n✅ Agent signaled completion during loop check")
            return "end"
        
        if state.get('loop_detected'):
            return "continue"
        
        return "continue"
    
    workflow.add_conditional_edges(
        "check_loop",
        route_after_loop_check,
        {
            "continue": "extract_page_state",
            "end": "browser_teardown"
        }
    )
    
    # Add conditional edge after error handling
    workflow.add_conditional_edges(
        "handle_error",
        route_after_error_handling,
        {
            "continue": "extract_page_state",  # Recovery successful, loop back
            "end": "browser_teardown"           # Recovery failed, cleanup and finish
        }
    )
    
    # Final edge to END
    workflow.add_edge("browser_teardown", END)
    
    # Compile and return
    compiled_graph = workflow.compile()
    print("✅ Agent graph compiled successfully")
    
    return compiled_graph


# Convenience alias
def build_graph() -> StateGraph:
    """Alias for build_agent_graph()."""
    return build_agent_graph()
