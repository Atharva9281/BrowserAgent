#!/usr/bin/env python3
"""
Test script for Gemini RAG system

Usage:
    python3 test_rag.py
"""

import os
import sys

# Check for API key
api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
if not api_key:
    print("❌ ERROR: GOOGLE_API_KEY or GEMINI_API_KEY not set!")
    print("\nPlease set your API key:")
    print("export GOOGLE_API_KEY='your-api-key-here'")
    print("\nGet a free API key at: https://makersuite.google.com/app/apikey")
    sys.exit(1)

print("✅ API key found:", api_key[:20] + "...")

# Import RAG
try:
    from src.rag.gemini_rag import setup_rag, load_rag
    print("✅ RAG module imported successfully\n")
except ImportError as e:
    print(f"❌ Import error: {e}")
    sys.exit(1)

# Try to load existing RAG first
print("=" * 60)
print("🔍 Checking for existing RAG vector store...")
print("=" * 60)

rag = load_rag()

# If no existing RAG, build it
if not rag:
    print("\n" + "=" * 60)
    print("🔨 Building RAG from task dataset...")
    print("=" * 60)
    rag = setup_rag(force_rebuild=False)

# If still no RAG, exit
if not rag:
    print("\n❌ Failed to create RAG system")
    print("Make sure you have successful tasks in the 'dataset/' directory")
    sys.exit(1)

# Show stats
rag.get_stats()

# Run test queries
print("\n" + "=" * 60)
print("📝 TESTING RAG QUERIES")
print("=" * 60)

test_queries = [
    "How do I create a project in Linear?",
    "What elements should I click to change project status?",
    "Show me the workflow for creating and configuring a project",
]

for i, query in enumerate(test_queries, 1):
    print(f"\n{'-' * 60}")
    print(f"Query {i}/{len(test_queries)}")
    print(f"{'-' * 60}")
    
    try:
        result = rag.query(query, verbose=True)
    except Exception as e:
        print(f"❌ Query failed: {e}")
        import traceback
        traceback.print_exc()

print("\n" + "=" * 60)
print("✅ RAG TESTING COMPLETE!")
print("=" * 60)

print("\n💡 Next steps:")
print("   1. Integrate RAG hints into agent decision-making")
print("   2. Use get_workflow_hint() before starting tasks")
print("   3. Use check_common_failures() before risky actions")
print("   4. Run more tasks to improve RAG knowledge base")
