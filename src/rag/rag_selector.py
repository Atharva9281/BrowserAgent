import json
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class RAGSelector:
    """
    Intelligently decides which tasks to add to RAG
    Avoids duplicate patterns and storage bloat
    """
    
    def __init__(self, rag):
        self.rag = rag
        self.pattern_cache = {}
        self.load_pattern_cache()
    
    def should_add_task(self, task_file: str, verbose=True) -> Dict:
        """
        Decide if task should be added to RAG
        
        Returns:
            {
                "should_add": bool,
                "reason": str,
                "pattern_key": str,
                "existing_count": int
            }
        """
        try:
            with open(task_file, 'r') as f:
                task_data = json.load(f)
        except Exception as e:
            return {
                "should_add": False,
                "reason": f"Could not read file: {e}",
                "pattern_key": None,
                "existing_count": 0
            }
        
        if task_data.get("status") != "success":
            return {
                "should_add": False,
                "reason": "Task not successful",
                "pattern_key": None,
                "existing_count": 0
            }
        
        steps = task_data.get("steps", [])
        if len(steps) < 2:
            return {
                "should_add": False,
                "reason": "Too few steps (< 2)",
                "pattern_key": None,
                "existing_count": 0
            }
        
        from config import rag_config
        
        pattern_key = self._extract_pattern_key(task_data)
        existing_count = self._count_similar_patterns(pattern_key)
        
        if existing_count == rag_config.min_pattern_count:
            reason = "🆕 New pattern - adding to RAG"
            should_add = True
            
        elif existing_count < rag_config.max_pattern_count:
            reason = f"📚 Reinforcing pattern (have {existing_count} examples)"
            should_add = True
            
        elif existing_count < rag_config.reinforce_until and self._is_meaningful_variation(task_data, pattern_key):
            reason = f"🔄 Meaningful variation (have {existing_count} similar)"
            should_add = True
            
        else:
            reason = f"⏭️  Skipping (already have {existing_count} examples)"
            should_add = False
        
        if verbose:
            symbol = "✅" if should_add else "⏭️ "
            print(f"{symbol} {reason}")
            print(f"   Pattern: {pattern_key}")
        
        if should_add:
            self._increment_pattern_count(pattern_key)
        
        return {
            "should_add": should_add,
            "reason": reason,
            "pattern_key": pattern_key,
            "existing_count": existing_count
        }
    
    def _extract_pattern_key(self, task_data: Dict) -> str:
        """
        Extract a unique key that represents this task pattern
        
        Examples:
            "create_project_linear"
            "create_project_with_status_linear"
            "create_project_with_priority_linear"
            "create_issue_linear"
        """
        task = task_data.get("task", "").lower()
        app = task_data.get("app", "").lower()
        
        elements = []
        
        if "create" in task and "project" in task:
            elements.append("create_project")
        elif "add" in task and "project" in task:
            elements.append("create_project")
        elif "create" in task and "issue" in task:
            elements.append("create_issue")
        elif "filter" in task:
            elements.append("filter")
        elif "update" in task:
            elements.append("update")
        elif "delete" in task:
            elements.append("delete")
        else:
            elements.append("task")
        
        if "status" in task or "backlog" in task or "planned" in task:
            elements.append("status")
        
        if "priority" in task or "urgent" in task or "high" in task:
            elements.append("priority")
        
        if "assign" in task:
            elements.append("assign")
        
        elements.append(app)
        
        return "_".join(elements)
    
    def _count_similar_patterns(self, pattern_key: str) -> int:
        """Count how many examples of this pattern we already have"""
        
        if pattern_key in self.pattern_cache:
            return self.pattern_cache[pattern_key]
        
        if not self.rag or not self.rag.vectorstore:
            return 0
        
        try:
            results = self.rag.vectorstore.similarity_search(
                pattern_key.replace("_", " "),
                k=10
            )
            
            count = 0
            for doc in results:
                doc_pattern = self._extract_pattern_key_from_text(doc.page_content)
                if self._patterns_match(pattern_key, doc_pattern):
                    count += 1
            
            return count
            
        except Exception as e:
            print(f"⚠️  Could not count patterns: {e}")
            return 0
    
    def _extract_pattern_key_from_text(self, text: str) -> str:
        """Extract pattern key from stored document text"""
        text_lower = text.lower()
        
        if "create" in text_lower and "project" in text_lower:
            base = "create_project"
        elif "create" in text_lower and "issue" in text_lower:
            base = "create_issue"
        else:
            base = "task"
        
        attrs = []
        if "status" in text_lower:
            attrs.append("status")
        if "priority" in text_lower:
            attrs.append("priority")
        
        app = ""
        if "linear" in text_lower:
            app = "linear"
        elif "notion" in text_lower:
            app = "notion"
        
        parts = [base] + attrs + ([app] if app else [])
        return "_".join(parts)
    
    def _patterns_match(self, pattern1: str, pattern2: str, threshold=None) -> bool:
        from config import rag_config
        if threshold is None:
            threshold = rag_config.pattern_similarity_threshold
        """Check if two patterns are similar enough"""
        parts1 = set(pattern1.split("_"))
        parts2 = set(pattern2.split("_"))
        
        overlap = len(parts1 & parts2)
        total = len(parts1 | parts2)
        
        similarity = overlap / total if total > 0 else 0
        return similarity >= threshold
    
    def _is_meaningful_variation(self, task_data: Dict, pattern_key: str) -> bool:
        """
        Check if this task is a meaningful variation
        
        Meaningful = different enough to add value
        Example: "create project with status planned" vs "create project with status in progress"
        These are variations worth keeping
        """
        task = task_data.get("task", "").lower()
        steps = task_data.get("steps", [])
        
        unique_elements = []
        
        if "planned" in task:
            unique_elements.append("planned")
        elif "in progress" in task or "inprogress" in task:
            unique_elements.append("in_progress")
        elif "completed" in task:
            unique_elements.append("completed")
        
        if "urgent" in task:
            unique_elements.append("urgent")
        elif "high" in task:
            unique_elements.append("high")
        elif "low" in task:
            unique_elements.append("low")
        
        has_unique_elements = len(unique_elements) > 0
        
        return has_unique_elements
    
    def _increment_pattern_count(self, pattern_key: str):
        """Increment count for this pattern"""
        if pattern_key not in self.pattern_cache:
            self.pattern_cache[pattern_key] = 0
        self.pattern_cache[pattern_key] += 1
        self.save_pattern_cache()
    
    def load_pattern_cache(self):
        """Load pattern counts from disk"""
        from config import rag_config
        cache_file = Path(rag_config.pattern_cache_file)
        if cache_file.exists():
            try:
                with open(cache_file, 'r') as f:
                    self.pattern_cache = json.load(f)
            except Exception as e:
                logger.debug(f"Could not load pattern cache: {e}")
                self.pattern_cache = {}

    def save_pattern_cache(self):
        """Save pattern counts to disk"""
        from config import rag_config
        cache_file = Path(rag_config.pattern_cache_file)
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(cache_file, 'w') as f:
                json.dump(self.pattern_cache, f, indent=2)
        except Exception as e:
            logger.debug(f"Could not save pattern cache: {e}")
    
    def get_stats(self):
        """Get statistics about patterns"""
        if not self.pattern_cache:
            print("📊 No patterns tracked yet")
            return
        
        print(f"\n📊 PATTERN STATISTICS:")
        print(f"   Unique patterns: {len(self.pattern_cache)}")
        print(f"\n   Top patterns:")
        
        sorted_patterns = sorted(
            self.pattern_cache.items(),
            key=lambda x: x[1],
            reverse=True
        )
        
        for pattern, count in sorted_patterns[:10]:
            print(f"      {pattern}: {count} examples")
