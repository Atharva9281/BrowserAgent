# SoftLight - Production Web Automation Agent

## Overview
A production-grade web automation agent using Gemini 2.0 Flash vision AI and LangGraph for reliable task execution on Linear and Notion.

## Tech Stack
- **Language**: Python 3.12
- **Orchestration**: LangGraph (state machine)
- **Browser**: Playwright (Chrome channel, fallback to Chromium)
- **Vision AI**: Google Gemini 2.0 Flash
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
   - `graph.py` - Agent workflow state machine
   - `state.py` - Agent state management
   - `error_recovery.py` - 8 recovery strategies
   - `loop_detector.py` - 3 loop detection types
   - `validator.py` - 5-check validation system
   - `nodes/` - LangGraph nodes (planner, executor, validator, error handler)
   - `prompts/` - ReAct prompts for LLM

2. **Browser Automation** (`src/browser/`)
   - `controller.py` - Browser controller with clean annotation
   - `element_detector.py` - Multi-view element detection (95% accuracy)
   - `actions.py` - Action execution (click, type, scroll)
   - `utils.py` - Browser utilities

3. **Performance** (`src/optimization/`, `src/observability/`)
   - `cache.py` - TTL-based caching (55% hit rate)
   - `performance_monitor.py` - Metrics tracking
   - `langsmith_helper.py` - LangSmith integration

## Production Features

### Week 3: Reliability (Days 15-21)
- **Error Recovery**: 8 strategies, progressive escalation, max 3 retries
- **Loop Prevention**: 3 detection types (exact repeat, cycle, no progress)
- **Validation**: 5 checks per action with confidence scoring

### Week 4: Performance (Days 22-23)
- **Caching**: 55% hit rate, 3-5s TTL
- **Speed**: 30% faster (45s → 30s)
- **Monitoring**: Full metrics via LangSmith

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

**Validation**: 5-check system ensures every action succeeds before proceeding

## Testing

```bash
# Run all tests
PYTHONPATH=. pytest tests/ -v

# Run specific test
PYTHONPATH=. pytest tests/test_week3_complete.py -v

# Demo loop prevention
PYTHONPATH=. python3 scripts/test_loop_prevention.py
```

## Development Notes

- Browser sessions saved to `auth/linear_session.json` and `auth/notion_session.json`
- Screenshots and action recordings saved to `dataset/`
- All operations traced in LangSmith for debugging
- Agent uses Gemini 2.0 Flash for both vision and reasoning
