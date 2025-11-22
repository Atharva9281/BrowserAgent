"""
Quick test to validate RAG selector logic
"""
from src.rag.rag_selector import RAGSelector
from src.rag.gemini_rag import load_rag
from pathlib import Path

def test_selector():
    print("\n" + "="*60)
    print("Testing RAG Selector")
    print("="*60)
    
    rag = load_rag()
    
    if not rag:
        print("❌ Could not load RAG - skipping test")
        return
    
    selector = RAGSelector(rag)
    
    dataset_dir = Path("dataset")
    if not dataset_dir.exists():
        print("❌ No dataset directory found")
        return
    
    task_dirs = sorted([d for d in dataset_dir.iterdir() if d.is_dir()])
    
    if not task_dirs:
        print("❌ No task directories found")
        return
    
    print(f"\nFound {len(task_dirs)} task directories")
    print("\nTesting on first 5 tasks:\n")
    
    for task_dir in task_dirs[:5]:
        metadata_file = task_dir / "metadata.json"
        
        if not metadata_file.exists():
            continue
        
        print(f"\n📁 {task_dir.name}")
        decision = selector.should_add_task(str(metadata_file), verbose=True)
        print(f"   Decision: {'ADD ✅' if decision['should_add'] else 'SKIP ⏭️'}")
        print(f"   Existing count: {decision['existing_count']}")
    
    print("\n" + "="*60)
    print("Pattern Statistics:")
    print("="*60)
    selector.get_stats()
    
    print("\n✅ Test complete!")

if __name__ == "__main__":
    test_selector()
