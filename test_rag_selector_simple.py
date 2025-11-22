"""
Simple test of RAG selector pattern extraction logic (no API key needed)
"""
import json
from pathlib import Path

class MockRAG:
    def __init__(self):
        self.vectorstore = None

def test_pattern_extraction():
    print("\n" + "="*60)
    print("Testing RAG Selector Pattern Extraction")
    print("="*60)
    
    from src.rag.rag_selector import RAGSelector
    
    mock_rag = MockRAG()
    selector = RAGSelector(mock_rag)
    
    test_cases = [
        {
            "task": "create a project called Engineering in linear",
            "app": "linear",
            "expected_pattern": "create_project_linear"
        },
        {
            "task": "create a project named Q3 and set status to planned",
            "app": "linear",
            "expected_pattern": "create_project_status_linear"
        },
        {
            "task": "create project gamma and set the status to completed",
            "app": "linear",
            "expected_pattern": "create_project_status_linear"
        },
        {
            "task": "create a project customer portal change backlog to in progress",
            "app": "linear",
            "expected_pattern": "create_project_status_linear"
        },
        {
            "task": "create an issue with high priority in linear",
            "app": "linear",
            "expected_pattern": "create_issue_priority_linear"
        },
        {
            "task": "filter issues by assignee",
            "app": "linear",
            "expected_pattern": "filter_linear"
        },
    ]
    
    print("\n🧪 Pattern Extraction Tests:\n")
    
    passed = 0
    failed = 0
    
    for i, test in enumerate(test_cases, 1):
        pattern = selector._extract_pattern_key(test)
        expected = test["expected_pattern"]
        
        status = "✅" if pattern == expected else "❌"
        if pattern == expected:
            passed += 1
        else:
            failed += 1
        
        print(f"{i}. {status} {test['task'][:50]}")
        print(f"   Expected: {expected}")
        print(f"   Got:      {pattern}")
        print()
    
    print("="*60)
    print(f"Results: {passed} passed, {failed} failed")
    print("="*60)
    
    dataset_dir = Path("dataset")
    if dataset_dir.exists():
        print("\n📁 Analyzing real dataset:\n")
        
        task_dirs = sorted([d for d in dataset_dir.iterdir() if d.is_dir()])[:5]
        
        for task_dir in task_dirs:
            metadata_file = task_dir / "metadata.json"
            
            if not metadata_file.exists():
                continue
            
            with open(metadata_file, 'r') as f:
                data = json.load(f)
            
            pattern = selector._extract_pattern_key(data)
            steps = len([f for f in task_dir.iterdir() if f.name.startswith("step_")])
            
            print(f"📋 {data.get('task', 'Unknown')[:60]}")
            print(f"   Pattern: {pattern}")
            print(f"   Steps: {steps}")
            print(f"   Status: {data.get('status', 'unknown')}")
            print()

if __name__ == "__main__":
    test_pattern_extraction()
