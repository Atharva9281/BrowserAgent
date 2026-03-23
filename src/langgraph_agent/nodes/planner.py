"""
ReAct Pattern Planner - AI Decision Making with Reasoning

This module implements the ReAct (Reason + Act) pattern for web automation:
- Think through current state
- Reason about next action
- Execute with validation
- Learn from results

Uses Claude with structured output (Pydantic) for reliability.
"""

import os
import json
import threading
import logging
from typing import Any
from langsmith import traceable
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from observability.performance_monitor import get_performance_monitor

_logger = logging.getLogger(__name__)

from ..state import AgentState
from ..models import ActionDecision, ValidationLLMResult, SubGoalDecomposition, ElementMatch
from ..prompts.react_prompts import (
    REACT_SYSTEM_PROMPT,
    GOAL_DECOMPOSITION_PROMPT,
    ACTION_DECISION_PROMPT,
    VALIDATION_PROMPT,
    get_goal_decomposition_prompt,
    get_action_decision_prompt
)

# Lazy-load RAG (fast startup)
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
_rag = None
_rag_loaded = False
_rag_lock = threading.Lock()
_LLM_CACHE: dict[str, ChatGoogleGenerativeAI] = {}
_llm_cache_lock = threading.Lock()

def get_rag():
    """Lazy-load RAG on first use (thread-safe)"""
    global _rag, _rag_loaded
    with _rag_lock:
        if not _rag_loaded:
            _rag_loaded = True
            try:
                from rag.gemini_rag import load_rag
                print("🔄 Loading RAG in planner...")
                _rag = load_rag()
                if _rag:
                    print("✅ RAG available in planner")
                else:
                    print("⚠️  RAG unavailable in planner")
            except Exception:
                _logger.exception("RAG unavailable in planner.")
        return _rag


def _get_llm(temperature: float = None) -> ChatGoogleGenerativeAI:
    """
    Get Gemini LLM instance.
    
    Args:
        temperature: Temperature for LLM (None uses agent_config default)
    
    Returns:
        Configured ChatGoogleGenerativeAI instance
    """
    from config import GEMINI_MODEL, agent_config
    if temperature is None:
        temperature = agent_config.decision_temperature
    
    cache_key = str(temperature)
    with _llm_cache_lock:
        if cache_key in _LLM_CACHE:
            return _LLM_CACHE[cache_key]

        llm = ChatGoogleGenerativeAI(
            model=GEMINI_MODEL,
            temperature=temperature,
            google_api_key=os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        )

        _LLM_CACHE[cache_key] = llm
        return llm


@traceable(run_type="llm", name="decompose_goal")
def decompose_goal_node(state: AgentState) -> dict[str, Any]:
    """
    Break down main task into sequential sub-goals.
    
    This helps the agent tackle complex tasks step-by-step.
    
    Args:
        state: Current agent state with 'task' and 'app'
        
    Returns:
        Dict with 'sub_goals' list and metadata
    """
    try:
        task = state.get("task", "")
        app = state.get("app", "linear")
        
        print(f"\n📋 Decomposing Goal")
        print(f"   Task: {task}")
        print(f"   App: {app}")
        
        prompt = get_goal_decomposition_prompt(app).format(
            task=task,
            app=app
        )
        
        llm = _get_llm(temperature=0.0)
        structured_llm = llm.with_structured_output(SubGoalDecomposition)
        
        result = structured_llm.invoke([
            {"role": "system", "content": REACT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ])
        
        print(f"\n📊 Sub-Goals ({result.complexity} complexity, ~{result.estimated_steps} steps):")
        for i, goal in enumerate(result.sub_goals, 1):
            print(f"   {i}. {goal}")
        
        return {
            "sub_goals": result.sub_goals,
            "current_goal_index": 0,
            "max_steps": result.estimated_steps + 5
        }
        
    except Exception as e:
        print(f"   ⚠️  Goal decomposition failed: {e}")
        return {
            "sub_goals": [state.get("goal", "Complete the task")],
            "current_goal_index": 0
        }


@traceable(run_type="llm", name="decide_action_react")
def decide_action_react_node(state: AgentState) -> dict[str, Any]:
    """
    Decide next action using ReAct pattern with structured output.
    
    This node:
    1. Analyzes current page state
    2. Thinks through options (THOUGHT)
    3. Explains reasoning (REASONING)
    4. Chooses action (ACTION)
    5. Defines validation (VALIDATION)
    
    Args:
        state: Current agent state
        
    Returns:
        Dict with 'next_action' and updated 'scratchpad'
    """
    try:
        goal = state.get("goal", "")
        app = state.get("app", "linear")
        sub_goals = state.get("sub_goals", [""])
        current_idx = state.get("current_goal_index", 0)
        current_sub_goal = sub_goals[current_idx] if current_idx < len(sub_goals) else ""
        
        elements = state.get("interactive_elements", [])
        # Show ALL elements to AI (not just first 10) - FIXED BUG #1
        all_elements_list = "\n".join([
            f"[{e.get('index')}] {e.get('type', 'unknown')}: {e.get('text', '')[:50]}"
            for e in elements  # Removed [:10] - now shows all elements!
        ])

        # Debug: print full element list when modal is open so we can verify
        # which elements Gemini actually sees (helps diagnose wrong-button issues)
        if state.get("modal_open"):
            print(f"   📋 MODAL ELEMENT LIST ({len(elements)} elements):")
            for e in elements:
                print(f"      [{e.get('index')}] {e.get('type', '?')}: {e.get('text', '')[:60]}")
        
        loop_breaking_suggestion = state.get('loop_breaking_suggestion', '')
        request_alternative = state.get('request_alternative_action', False)
        
        # Prepare dropdown info
        dropdown_open = state.get("dropdown_open", False)
        dropdown_options = state.get("dropdown_options", [])
        dropdown_info = ""
        if dropdown_open and dropdown_options:
            dropdown_info = f"Available Options:\n"
            for i, opt in enumerate(dropdown_options[:10], 1):
                dropdown_info += f"  {i}. {opt}\n"
            if len(dropdown_options) > 10:
                dropdown_info += f"  ... and {len(dropdown_options) - 10} more\n"
        
        print(f"\n🤔 Deciding Action (Sub-Goal {current_idx + 1}/{len(sub_goals)})")
        print(f"   Goal: {current_sub_goal}")
        if request_alternative:
            print(f"   🔴 LOOP BREAKING MODE: Generating alternative")
        if dropdown_open:
            print(f"   🔽 Dropdown is OPEN with {len(dropdown_options)} options")
        
        prompt = get_action_decision_prompt(app).format(
            goal=goal,
            current_sub_goal=current_sub_goal,
            progress=current_idx + 1,
            total_sub_goals=len(sub_goals),
            current_url=state.get("current_url", ""),
            page_title=state.get("page_title", ""),
            num_elements=len(elements),
            modals_open=state.get("modal_open", False),
            forms_visible=state.get("forms_visible", 0),
            dropdown_open=dropdown_open,
            dropdown_info=dropdown_info,
            visible_text=state.get("page_text", "")[:500],
            sample_elements=all_elements_list or "No elements detected",  # Now shows ALL elements
            scratchpad=state.get("scratchpad", "No previous actions")
        )
        
        # RAG INTEGRATION: Add workflow hints from past successful tasks
        rag = get_rag()
        if rag:
            task = state.get("task", "")
            app = state.get("app", "")
            
            try:
                print(f"   🧠 RAG: Retrieving workflow hints...")
                workflow_hint = rag.get_workflow_hint(task, app)

                # Add to prompt
                prompt += f"""

🧠 KNOWLEDGE FROM PAST SUCCESSFUL TASKS:
{workflow_hint}

IMPORTANT: Use this knowledge to inform your decision, but adapt to the current page state.
If the hint mentions specific buttons or elements, look for them in the current elements list.
"""
                print(f"   💡 RAG: Added workflow hint to prompt")

            except Exception:
                # Embedding model unavailable — disable RAG for rest of session to avoid
                # repeated 50-line tracebacks on every step.
                global _rag
                _rag = None
                print(f"   ⚠️  RAG embedding unavailable, disabling for this session.")
        
        if request_alternative and loop_breaking_suggestion:
            prompt += f"\n\n⚠️ CRITICAL: LOOP DETECTED!\n"
            prompt += f"You have been repeating actions without progress.\n"
            prompt += f"Suggestion: {loop_breaking_suggestion}\n\n"
            prompt += f"YOU MUST try a DIFFERENT approach. Do NOT repeat previous actions.\n"
            prompt += f"Think creatively about alternative ways to achieve the goal.\n"
        
        from config import agent_config
        temperature = agent_config.loop_breaking_temperature if request_alternative else agent_config.decision_temperature
        llm = _get_llm(temperature=temperature)
        structured_llm = llm.with_structured_output(ActionDecision)
        
        # FIXED BUG #2: Add vision capability - send screenshot to Gemini
        screenshot_b64 = state.get("screenshot_b64", "")
        print(f"   📸 Screenshot available: {len(screenshot_b64) > 0} ({len(screenshot_b64)} chars)")
        
        _monitor = get_performance_monitor()
        with _monitor.time_operation('llm_decision'):
            if screenshot_b64:
                # Send prompt WITH screenshot for vision analysis
                print("   🎨 Sending screenshot to Gemini for vision analysis")

                messages = [
                    SystemMessage(content=REACT_SYSTEM_PROMPT),
                    HumanMessage(
                        content=[
                            {
                                "type": "text",
                                "text": prompt
                            },
                            {
                                "type": "image_url",
                                "image_url": f"data:image/png;base64,{screenshot_b64}"
                            }
                        ]
                    )
                ]

                decision = structured_llm.invoke(messages)
            else:
                # Fallback: text-only if no screenshot available
                print("   ⚠️  No screenshot available, using text-only mode")
                decision = structured_llm.invoke([
                    {"role": "system", "content": REACT_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt}
                ])
        
        print(f"\n💭 THOUGHT: {decision.thought[:100]}...")
        print(f"📝 REASONING: {decision.reasoning[:100]}...")
        print(f"⚡ ACTION: {decision.action} -> {decision.target[:50]}")
        if decision.value:
            print(f"📝 VALUE: {decision.value[:50]}")
        print(f"✅ VALIDATION: {decision.validation_check[:80]}...")
        print(f"📊 CONFIDENCE: {decision.confidence:.2f}")
        
        # (RAG failure-check call removed — it duplicated the workflow-hint call
        #  and added 1-2 s of latency per step with minimal benefit.)

        new_scratchpad = state.get("scratchpad", "")
        new_scratchpad += f"\n\n--- Step {state.get('step_count', 0) + 1} ---\n"
        new_scratchpad += f"Thought: {decision.thought}\n"
        new_scratchpad += f"Reasoning: {decision.reasoning}\n"
        new_scratchpad += f"Action: {decision.action}({decision.target})\n"
        
        # sub_goal_complete is stored inside next_action so that validate_action_node
        # can advance current_goal_index ONLY after validation confidence >= 0.6.
        # DO NOT advance the index here — the action hasn't run or been validated yet.
        return {
            "next_action": decision.model_dump(),
            "scratchpad": new_scratchpad,
            "request_alternative_action": False,
            "loop_breaking_suggestion": ""
        }
        
    except Exception as e:
        print(f"   ❌ Error in decision making: {e}")
        import traceback
        traceback.print_exc()
        return {
            "error": f"Failed to decide action: {e}",
            "should_continue": False
        }


@traceable(run_type="tool", name="match_element")
async def match_element_node(state: AgentState) -> dict[str, Any]:
    """
    Find element using multi-view cascading detection (ASYNC).
    
    Uses AsyncMultiViewElementDetector for 95%+ accuracy.
    
    Args:
        state: Current state with next_action
        
    Returns:
        Dict with found_element and updated next_action
    """
    try:
        from ..nodes.browser_nodes import get_element_detector
        
        next_action = state.get("next_action", {})
        target = next_action.get("target", "")
        action_type = next_action.get("action", "")
        
        # Only need to find elements for click/type actions
        if action_type not in ["click", "type"]:
            return {}
        
        detector = get_element_detector()
        if not detector:
            print(f"   ⚠️  Element detector not initialized")
            return {}
        
        # Use multi-view detection with action type - ASYNC
        _monitor = get_performance_monitor()
        with _monitor.time_operation('element_finding'):
            element = await detector.find_element(target, action_type=action_type)

        if element:
            _monitor.record_element_strategy(element.strategy.value)
            # Store found element
            updated_action = next_action.copy()
            updated_action["found_element"] = {
                "selector": element.selector,
                "role": element.role,
                "name": element.name,
                "position": element.position,
                "confidence": element.confidence,
                "strategy": element.strategy.value
            }

            return {
                "next_action": updated_action,
                "found_element": updated_action["found_element"]
            }
        else:
            print(f"   ❌ Element not found: {target}")
            return {
                "error": f"Could not find element: {target}",
                "should_continue": False
            }
        
    except Exception as e:
        print(f"   ❌ Element matching failed: {e}")
        import traceback
        traceback.print_exc()
        return {}


@traceable(run_type="llm", name="validate_action_react")
def validate_action_react_node(state: AgentState) -> dict[str, Any]:
    """
    Validate that the action succeeded using ReAct pattern.
    
    Args:
        state: Current state after action execution
        
    Returns:
        Dict with validation result
    """
    try:
        actions_taken = state.get("actions_taken", [])
        if not actions_taken:
            return {}
        
        last_action = actions_taken[-1]
        
        print(f"\n🔍 Validating Action")
        
        prompt = VALIDATION_PROMPT.format(
            action_type=last_action.get("action", "unknown"),
            action_target=last_action.get("target", "unknown"),
            validation_check=last_action.get("validation_check", "unknown"),
            current_url=state.get("current_url", ""),
            page_title=state.get("page_title", ""),
            modals_open=state.get("modal_open", False),
            errors_visible=state.get("errors_visible", False),
            visible_text=state.get("page_text", "")[:500]
        )
        
        llm = _get_llm(temperature=0.0)
        structured_llm = llm.with_structured_output(ValidationLLMResult)

        validation = structured_llm.invoke([
            {"role": "system", "content": REACT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ])
        
        print(f"   {'✅ SUCCESS' if validation.success else '❌ FAILED'}")
        print(f"   👀 {validation.observation[:100]}...")
        print(f"   ➡️  Next: {validation.next_step_suggestion[:80]}...")
        
        scratchpad = state.get("scratchpad", "")
        scratchpad += f"Observation: {validation.observation}\n"
        
        if not validation.success:
            print(f"   ⚠️  Action failed - will try different approach")
        
        return {
            "validation_result": validation.model_dump(),
            "scratchpad": scratchpad,
            "action_validated": True
        }
        
    except Exception as e:
        print(f"   ⚠️  Validation failed: {e}")
        return {
            "action_validated": True
        }
