"""
SoftLight V2 - Production-grade AI Web Automation Agent

Entry point for the LangGraph-based agent with LangSmith observability.

Usage:
    # Interactive mode
    python src/agent.py

    # Direct task execution
    python src/agent.py --task "Create a new project called TestProject" --app linear
"""

import os
import sys
import argparse
import time
from pathlib import Path
from dotenv import load_dotenv
from langsmith import traceable

# Load environment variables
load_dotenv()

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from langgraph_agent.graph import build_graph
from langgraph_agent.state import create_initial_state
from langgraph_agent.nodes.browser_nodes import get_browser_controller
from observability.langsmith_helper import LangSmithHelper
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field
from config import get_supported_apps, get_start_url, GEMINI_MODEL
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class AppExtraction(BaseModel):
    """Extract app name from task description"""
    app: str = Field(description=f"App name: {' or '.join(repr(a) for a in get_supported_apps())}")
    confidence: float = Field(description="Confidence 0.0-1.0")


def extract_app_from_task(task: str) -> str:
    """Use LLM to intelligently extract app from task description."""
    try:
        llm = ChatGoogleGenerativeAI(
            model=GEMINI_MODEL,
            temperature=0.0,
            google_api_key=os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        )
        structured_llm = llm.with_structured_output(AppExtraction)
        
        supported = get_supported_apps()
        result = structured_llm.invoke([
            ("system", f"Extract the app name from the user's task. Valid apps: {', '.join(supported)}. Return lowercase app name."),
            ("user", f"Task: {task}")
        ])
        
        if result.confidence > 0.7:
            return result.app.lower()
        return None
    except Exception as e:
        logger.error(f"Failed to extract app from task: {e}")
        logger.debug(f"Task was: {task[:100]}...")
        return None


def verify_langsmith_config():
    """Verify LangSmith configuration is set up."""
    tracing = os.getenv("LANGCHAIN_TRACING_V2")
    api_key = os.getenv("LANGCHAIN_API_KEY")
    project = os.getenv("LANGCHAIN_PROJECT")
    
    if tracing != "true":
        print("⚠️  LangSmith tracing not enabled")
        print("   Set LANGCHAIN_TRACING_V2=true in .env")
        return False
    
    if not api_key or api_key == "your-langsmith-api-key-here":
        print("⚠️  LangSmith API key not configured")
        print("   Get your key from: https://smith.langchain.com")
        print("   Set LANGCHAIN_API_KEY in .env")
        return False
    
    print(f"✅ LangSmith configured: {project}")
    return True


def get_app_start_url(app: str) -> str:
    """Get the start URL for a given app."""
    return get_start_url(app)


@traceable(
    run_type="chain",
    name="softlight_web_agent",
    tags=["production", "v2"],
    metadata={"version": "2.0"}
)
async def run_agent(task: str, app: str = "linear", max_steps: int = 15):
    """
    Run the LangGraph agent on a task with enhanced LangSmith tracing.
    
    Args:
        task: User's task description
        app: Target application (linear, notion)
        max_steps: Maximum steps before timeout
    """
    langsmith = LangSmithHelper()
    start_time = time.time()
    print("\n" + "=" * 70)
    print("🚀 SOFTLIGHT V2 - LANGGRAPH AGENT")
    print("=" * 70)
    
    langsmith_ok = verify_langsmith_config()
    
    print(f"\n📋 Task: {task}")
    print(f"🎯 App: {app}")
    print(f"📈 Max steps: {max_steps}")
    print("\n" + "=" * 70)
    
    try:
        # Create initial state
        start_url = get_app_start_url(app)
        initial_state = create_initial_state(
            task=task,
            app=app,
            start_url=start_url,
            max_steps=max_steps
        )
        
        # Build and compile graph
        print("\n🔧 Building LangGraph state machine...")
        graph = build_graph()
        print("✅ Graph compiled successfully")
        
        # Execute graph with recursion limit (async)
        print("\n🎬 Starting execution...\n")
        result = await graph.ainvoke(
            initial_state,
            config={"recursion_limit": 200}  # High limit - graph has proper END conditions (max_steps, done action, should_continue)
        )
        
        duration = time.time() - start_time
        
        # Print results
        print("\n" + "=" * 70)
        print("📊 EXECUTION RESULTS")
        print("=" * 70)
        print(f"✅ Success: {result.get('success', False)}")
        print(f"📝 Message: {result.get('validation_message', 'N/A')}")
        print(f"🔢 Steps taken: {result.get('step_count', 0)}/{max_steps}")
        print(f"⏱️  Duration: {duration:.1f}s")
        print(f"🌐 Final URL: {result.get('current_url', 'N/A')}")
        
        if result.get('error'):
            print(f"❌ Error: {result['error']}")
        
        if result.get('dataset_path'):
            print(f"💾 Dataset: {result.get('dataset_path')}")
        
        print("\n" + "=" * 70)
        
        if langsmith_ok:
            langsmith.print_trace_info(task)
        
        return result
        
    except Exception as e:
        print(f"\n❌ Agent execution failed: {e}")
        import traceback
        traceback.print_exc()
        return None
        
    finally:
        # Clean up browser resources (already handled by browser_teardown_node)
        browser = get_browser_controller()
        if browser:
            print("\n🧹 Final cleanup...")
            try:
                await browser.cleanup()
            except Exception:
                logger.exception("Browser cleanup failed.")
        print("✅ Cleanup complete")

        # Mark any stale "running" dataset folders as failed (crash/interrupt recovery)
        from langgraph_agent.nodes.recorder import finalize_recording
        import json
        from pathlib import Path as _Path
        dataset_dir = _Path("dataset")
        if dataset_dir.exists():
            for folder in dataset_dir.iterdir():
                meta = folder / "metadata.json"
                if meta.exists():
                    try:
                        data = json.loads(meta.read_text())
                        if data.get("status") == "running":
                            finalize_recording(str(folder), success=False, stats={"step_count": 0})
                    except Exception:
                        pass


async def interactive_mode():
    """Run agent in interactive mode."""
    print("\n" + "=" * 70)
    print("🤖 SOFTLIGHT - PRODUCTION AGENT")
    print("=" * 70)
    print("\nSupported apps: Linear, Notion")
    print("Type 'quit' to exit\n")
    
    while True:
        try:
            # Get task from user
            task = input("\n📋 Enter task (or 'quit'): ").strip()
            
            if task.lower() in ['quit', 'exit', 'q']:
                print("\n👋 Goodbye!")
                break
            
            if not task:
                print("⚠️  Please enter a task")
                continue
            
            # Auto-detect app using LLM
            print("🔍 Analyzing task...")
            app = extract_app_from_task(task)
            
            if app:
                print(f"✅ App: {app}")
            else:
                app = input("🎯 Could not detect app. Enter app [linear]: ").strip() or "linear"
            
            # Use sensible default for max steps (agent will stop when task complete)
            max_steps = 25
            
            # Run agent
            await run_agent(task, app, max_steps)
            
            # Ask to continue
            continue_prompt = input("\n🔄 Run another task? (y/n): ").strip().lower()
            if continue_prompt != 'y':
                print("\n👋 Goodbye!")
                break
                
        except KeyboardInterrupt:
            print("\n\n👋 Interrupted. Goodbye!")
            break
        except Exception as e:
            print(f"\n❌ Error: {e}")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="SoftLight V2 - LangGraph Web Automation Agent"
    )
    parser.add_argument(
        "--task",
        type=str,
        help="Task to execute"
    )
    parser.add_argument(
        "--app",
        type=str,
        default="linear",
        choices=["linear", "notion"],
        help="Target application (default: linear)"
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=15,
        help="Maximum steps before timeout (default: 15)"
    )
    
    args = parser.parse_args()
    
    # Run in appropriate mode
    import asyncio
    
    if args.task:
        # Direct execution mode
        asyncio.run(run_agent(args.task, args.app, args.max_steps))
    else:
        # Interactive mode
        asyncio.run(interactive_mode())


if __name__ == "__main__":
    main()
