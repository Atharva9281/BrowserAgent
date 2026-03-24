# SoftLight - Production Web Automation Agent

## Overview
A production-grade web automation agent using Gemini 2.5 Flash vision AI and LangGraph for reliable task execution on Linear and Notion.

## Tech Stack
- **Language**: Python 3.12
- **Orchestration**: LangGraph (state machine)
- **Browser**: Playwright (Chrome channel, fallback to Chromium)
- **Vision AI**: Google Gemini 2.5 Flash (via LangChain wrapper → Google SDK → Gemini API)
- **Reasoning**: ReAct pattern (Reasoning + Acting)
- **Monitoring**: LangSmith tracing

## Quick Start

### Installation
```bash
pip install -r requirements.txt
playwright install chromium
```

### Configuration
```bash
cp .env.example .env
# Add GEMINI_API_KEY to .env
```

### Authentication
```bash
python3 src/setup_auth.py
```

### Run
```bash
python3 src/agent.py
```

## Architecture

### Core Components

1. **LangGraph Agent** (`src/langgraph_agent/`)
   - `graph.py` - Agent workflow state machine; wires `PerformanceMonitor.start_task()` / action timing
   - `state.py` - Agent state management
   - `error_recovery.py` - 8 recovery strategies
   - `loop_detector.py` - 3 loop detection types; hash uses stable element-label set (not raw page text)
   - `validator.py` - **6-check** validation system (5 standard + goal-keyword soft check on task_complete)
   - `nodes/` - LangGraph nodes (planner, executor, validator, error handler)
   - `prompts/` - ReAct prompts for LLM (`ELEMENT_MATCHING_PROMPT` removed — was dead code)

2. **Browser Automation** (`src/browser/`)
   - `controller_async.py` - Async browser controller with clean annotation
   - `element_detector_async.py` - Multi-view element detection (95% accuracy); results cached with 3s TTL; a11y snapshot cached with 4s TTL
   - `actions.py` - Action execution (click, type, scroll)
   - `utils.py` - Browser utilities

3. **Performance** (`src/optimization/`, `src/observability/`)
   - `cache.py` - TTL-based caching; now active in `element_detector_async.py`
   - `performance_monitor.py` - Metrics tracking; now wired into all 5 node phases (page-state, llm-decision, element-finding, action-execution, validation)
   - `langsmith_helper.py` - LangSmith integration

## Production Features

### Week 3: Reliability (Days 15-21)
- **Error Recovery**: 8 strategies, progressive escalation, max 3 retries
- **Loop Prevention**: 3 detection types; page-state hash uses stable element-label fingerprint
- **Validation**: 6 checks per action — 5 standard + 1 soft goal-keyword check on task_complete

### Week 4: Performance (Days 22-23)
- **Element Cache**: 3s TTL keyed on `(url, description, action_type)` — avoids redundant detection within a step
- **A11y Snapshot Cache**: 4s TTL on detector instance — one CDP round-trip per step instead of per call
- **Monitoring**: `PerformanceMonitor` now active — per-phase timings, cache hit rate, bottleneck report printed at teardown

## Project Structure

```
src/
├── agent.py                # Main entrypoint
├── setup_auth.py           # Authentication
├── config.py               # Config utilities
├── browser/                # Browser automation
├── langgraph_agent/        # LangGraph orchestration
│   ├── nodes/              # State machine nodes
│   └── prompts/            # LLM prompts
├── observability/          # Monitoring
└── optimization/           # Performance
```

## Key Concepts

**ReAct Pattern**: Reasoning (analyze page) + Acting (execute action)

**LangGraph**: State machine for reliable multi-step task execution

**Error Recovery**: Progressive escalation from cheap (wait) to expensive (refresh) to abandon

**Loop Detection**: Prevents infinite loops with page state hashing

**Validation**: 6-check system ensures every action succeeds before proceeding (5 standard + 1 soft goal-keyword check on task_complete)

**Sub-goal Advancement**: Gated on `validation_confidence >= 0.6` inside `validate_action_node` — not on bare Playwright click success

**task_complete Always Terminates**: Signals the entire task is done and halts execution immediately — never advances a sub-goal index

## Testing

```bash
# Run all tests
PYTHONPATH=. pytest tests/ -v

# Run specific test
PYTHONPATH=. pytest tests/test_week3_complete.py -v

# Run async unit tests (element detector cache + loop hash — no browser required)
PYTHONPATH=. pytest tests/test_async_elements.py -v

# Demo loop prevention
PYTHONPATH=. python3 scripts/test_loop_prevention.py
```

## Development Notes

- Browser sessions saved to `auth/linear_session.json` and `auth/notion_session.json`
- Screenshots and action recordings saved to `dataset/`
- All operations traced in LangSmith for debugging
- Agent uses Gemini 2.5 Flash for both vision and reasoning (configured in `src/config.py`)
- LLM calls use LangChain wrappers (`langchain-google-genai`) for structured output and tracing

---

## Debugging History & Known Pitfalls

This section records hard-won lessons from real bug-fixing sessions. Read before touching element detection or click execution code.

### Pitfall 1 — `locator()` exact match vs `get_by_role()` partial match (CRITICAL)

Playwright has two fundamentally different matching modes:
- `page.locator('role=combobox[name="project status"]')` — **exact** accessible name match. "project status" ≠ "Change project status" → count=0 → timeout.
- `page.get_by_role('combobox', name='project status')` — **partial/substring** match. "project status" matches "Change project status" → found.

**Rule:** Always use `get_by_role()` in both detection and execution. The `_make_locator()` helper in `graph.py` enforces this for all ARIA roles. Never write `locator('role=X[name="Y"]')` for ARIA elements.

### Pitfall 2 — Combobox pre-check traps option clicks (CRITICAL)

In `element_detector_async.py:_find_clickable_element`, a pre-check fires when the description contains `"combobox"`, `"dropdown"`, or `"select"`. This pre-check tries `get_by_role('combobox', ...)` with all keywords.

**Problem:** Gemini describes option clicks as `"Completed option in the status dropdown"`. The word `"dropdown"` triggers the combobox pre-check, which partial-matches `"status"` → `"Change project status"` → returns the combobox **handle** (not the option) → click fails because the handle is behind the open dropdown portal.

**Rule:** The option detection (`role=option`) block MUST run before the combobox pre-check. The combobox pre-check is guarded with `and 'option' not in desc_lower` to prevent this trap.

### Pitfall 3 — React portal dropdown options are OUTSIDE `[role="dialog"]` (CRITICAL)

Linear (and most React apps) render dropdown popups via React portals attached to `document.body`. They appear visually inside the modal but are DOM siblings of the dialog, not children.

**Problem:** When `modal_open=True`, the click code scopes to `dialog.first`. `dialog.first.get_by_role('option', name='Completed')` returns count=0 (option is outside the dialog) → 3s timeout → then fallback to full page.

**Rule:** When `elem_role == 'option'`, always use `browser.page` (full page), never `dialog.first`. This is hardcoded in `execute_action_node` with `if elem_role == 'option': all_locators = _make_locator(browser.page, ...)`.

### Pitfall 4 — `page.locator('role=option')` is the proven selector for Linear options

`browser_nodes.py:_detect_open_dropdowns()` successfully finds all dropdown options using `page.locator('role=option').all()`. This is the CSS attribute selector, not `get_by_role`. Both work, but the CSS form `[role="option"]:has-text("Completed")` is more precise when matching a specific option by text.

### Pitfall 5 — "Try 0.5" after combobox pre-check is unreachable

In session 2, an option detection block was added as "Try 0.5" — but placed AFTER the combobox pre-check. The combobox pre-check always returns early for descriptions containing "dropdown", making "Try 0.5" dead code. Placement order in `_find_clickable_element` is critical.

### Pitfall 6 — Open dropdown state persists across sub-goal transitions

When the status dropdown is open and the agent fails to select an option, the sub-goal counter advances to the next sub-goal (e.g., "set priority"). But the dropdown is still open. Gemini sees the open dropdown and overrides the sub-goal, re-attempting to click "Completed" — creating a permanent loop that bypasses loop detection (each attempt looks slightly different to the state hasher).

**Implication:** Fixing option click selection is the only real solution. Workarounds like loop detection tuning don't address the root cause.

### Pitfall 7 — `with_structured_output()` requires Pydantic BaseModel, not Enum

`llm.with_structured_output(SomeClass)` only works if `SomeClass` is a Pydantic `BaseModel`. Python `Enum` classes will throw `TypeError` at runtime. Always define a `BaseModel` with typed fields when using structured output.

### Pitfall 8 — Gemini descriptions include positional context that hijacks element matching (CRITICAL)

Gemini describes elements with trailing context: *"Projects link [18] in the left sidebar under the TrialAgent team section"*. The original `_extract_keywords` function generated multi-word phrases from this full string, so "TrialAgent team" became a 2-word keyword that matched `role=button[name="TrialAgent team"]` before "Projects" was ever tried as a link.

**Fix:** `_extract_primary_keyword()` in `element_detector_async.py` strips `[N]` index tokens and stops at the first positional preposition (`in`, `under`, `on`, `at`, `near`, etc.). This gives just `"Projects"` as the primary match target.

**Rule:** The `_extract_primary_keyword` pre-pass ("Try -2") runs at the very top of `_find_clickable_element`, before any keyword-based tries. Do not remove it or reorder it below keyword tries.

### Pitfall 9 — Sub-goal advancement must be gated on validation confidence (CRITICAL)

The original `execute_action_node` advanced `current_goal_index` as soon as a Playwright click did not throw an exception. This is insufficient — a click on the wrong element does not throw; it just leaves the page state unchanged. The validator then validated the unchanged state and (correctly) reported low confidence, but the index had already advanced.

**Fix:** Sub-goal advancement was moved entirely to `validate_action_node`. It only fires when `validation_result['confidence'] >= 0.6` AND `next_action['sub_goal_complete']` is set. The threshold 0.6 was chosen because failed navigations score ~0.48 and successful modal opens score 0.86+.

**Rule:** Never add sub-goal advancement back to `execute_action_node`. Always advance in `validate_action_node` only.

### Pitfall 10 — `task_complete` must always terminate, never advance a sub-goal

The original `task_complete` handler checked if `current_idx >= len(sub_goals) - 1`. If the agent fired `task_complete` before reaching the last sub-goal index, the else-branch advanced the index and set `should_continue=True`, keeping the loop alive. This caused the agent to reopen a new project modal after the task was already done.

**Fix:** The if/else index check was removed. `task_complete` (and `done`, `finish`) now always sets `should_continue=False` and `success=True` and returns immediately. The `validate_action_node` excludes these action types from sub-goal advancement to prevent a double-step.

**Rule:** Never re-add the else-branch or any index check to `task_complete`. It is a terminal signal only.

### Code locations to check when debugging element clicks

| What                              | File                                              | Line area |
|-----------------------------------|---------------------------------------------------|-----------|
| Primary keyword pre-pass (Try -2) | `src/browser/element_detector_async.py`           | ~65       |
| `_extract_primary_keyword()`      | `src/browser/element_detector_async.py`           | ~55       |
| Option detection (must be FIRST)  | `src/browser/element_detector_async.py`           | ~540      |
| Combobox pre-check (guarded)      | `src/browser/element_detector_async.py`           | ~585      |
| `_make_locator()` helper          | `src/langgraph_agent/graph.py`                    | ~355      |
| Dialog/portal scoping for clicks  | `src/langgraph_agent/graph.py`                    | ~365      |
| task_complete always terminates   | `src/langgraph_agent/graph.py`                    | ~430      |
| Sub-goal advancement (gated)      | `src/langgraph_agent/nodes/validator_node.py`     | ~105      |
| Option CSS selector proven        | `src/langgraph_agent/nodes/browser_nodes.py`      | ~510      |
| ARIA roles whitelist              | `src/langgraph_agent/graph.py`                    | ~75       |
| Element cache wrapper             | `src/browser/element_detector_async.py`           | ~110      |
| A11y snapshot cache               | `src/browser/element_detector_async.py`           | ~200      |
| Performance monitor wiring        | `src/langgraph_agent/nodes/browser_nodes.py`      | ~170      |
| Goal-keyword soft check           | `src/langgraph_agent/validator.py`                | ~349      |
| Loop hash (element-label based)   | `src/langgraph_agent/loop_detector.py`            | ~161      |

---

### Session 2 — Performance & Reliability Gaps

#### Gap 1 — `PerformanceMonitor` was built but never called

All nodes now import `get_performance_monitor()` and wrap their key operations:

```
parse_task_node      → monitor.start_task()
extract_page_state   → time_operation('page_state_extraction')
decide_action_react  → time_operation('llm_decision')
match_element_node   → time_operation('element_finding') + record_element_strategy()
execute_action_node  → record_operation_time('action_execution', elapsed)
validate_action_node → time_operation('validation')
browser_teardown     → monitor.end_task() + monitor.print_report()
```

The report prints at teardown and shows per-phase time breakdown, bottleneck, cache hit rate, and optimization suggestions.

#### Gap 2 — `AgentCache` was built but never used in element detection

`find_element()` now caches results by `(url, description, action_type)` with `ttl=3.0`. The cache wrapper is in the public `find_element()` method; the original detection logic lives in the private `_find_element_impl()`. Cache hits/misses are recorded on the monitor for hit-rate reporting.

**Rule:** Do not call `_find_element_impl()` directly. Always go through `find_element()` so the cache is consulted.

#### Gap 3 — Loop detector hash was unstable against dynamic page text

Dynamic counters in `page_text` ("Updated 2 min ago", "43 issues") caused the hash to flip on every step even when the page was structurally identical, making loop detection unreliable.

**Rule:** The hash now uses `sorted({elem['text'][:30].lower() for elem in elements})`. If you add new loop detection logic, hash interactive element labels — not body text.

#### Gap 4 — Validator's 6th check (goal-keyword) is soft by design

The `_check_goal_keywords()` check has `confidence=0.5` and only fires on `task_complete`/`done`/`finish` actions. It will **not** cause a `FAILURE` on its own (the 40% pass-rate threshold protects against that). Its purpose is to lower overall confidence when the completion page looks unrelated to the task, nudging the validator toward `PARTIAL_SUCCESS` rather than `SUCCESS`. Do not raise its confidence without understanding the downstream effect on the pass-rate calculation.

---

### Session 3 — Correctness Bugs & Model Upgrade

#### Fix 1 — Element detector matched context words instead of primary element name

**Root cause:** `_extract_keywords` returned all non-stopword phrases from the full Gemini description, including trailing context like "TrialAgent team". This 2-word phrase matched `role=button[name="TrialAgent team"]` before "Projects" (the actual target) was tried as a link. The agent clicked the team avatar instead of the Projects link, landing on the wrong page, which also poisoned the RAG store with a failed workflow.

**Fix:** Added `_extract_primary_keyword()` — stops word collection at the first positional preposition and strips `[N]` index tokens. Added a "Try -2" pre-pass at the top of `_find_clickable_element` that tries the primary keyword as both `role=link` and `role=button` before falling through to the existing keyword tries. See Pitfall 8.

#### Fix 2 — Sub-goal advanced before validation ran (bare click success was sufficient)

**Root cause:** `execute_action_node` advanced `current_goal_index` immediately after a Playwright `.click()` returned without raising. A click on the wrong element also does not raise — so the index advanced, validation then reported the unchanged page state as a failure, but the goal was already marked done.

**Fix:** Removed all sub-goal advancement from `execute_action_node`. Moved it to `validate_action_node` with a `confidence >= 0.6` gate. See Pitfall 9.

#### Fix 3 — Double sub-goal advancement for task_complete

**Root cause:** After Fix 2, `validate_action_node` advanced for every action including `task_complete`. But `task_complete` was also handled in `execute_action_node` (sometimes advancing, sometimes terminating). The combination sometimes double-stepped the index.

**Fix:** `validate_action_node` now skips advancement when `action_type in ("task_complete", "done", "finish")`. See Pitfall 10.

#### Fix 4 — task_complete continued execution after project was created

**Root cause:** `execute_action_node` had `if current_idx >= len(sub_goals) - 1: terminate else: advance_index + should_continue=True`. When the agent fired `task_complete` at sub-goal index 5 (of 9), the else-branch kept the loop running, causing a second project modal to open.

**Fix:** Removed the if/else block entirely. `task_complete` always returns `should_continue=False, success=True` immediately. See Pitfall 10.

#### Fix 5 — RAG store poisoned by bad "filter projects" run

The agent filtered the Issues page instead of Projects, but the workflow was incorrectly marked successful and embedded in ChromaDB. Future runs of filter-related tasks would retrieve this bad workflow as a hint.

**Fix:** Deleted the ChromaDB document, removed the `filter_status_linear` entry from `rag_data/pattern_cache.json`, and deleted the dataset folder for that run.

#### Fix 6 — Model changed from gemini-2.5-pro to gemini-2.5-flash

`gemini-2.0-flash` was tested but proved unreliable (skipped required fields, lost sub-goal sequence). `gemini-2.5-flash` is the current default — same reliability as 2.5-pro with meaningfully lower latency.
