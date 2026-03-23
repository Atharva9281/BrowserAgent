from dataclasses import dataclass
from typing import List, Optional
from collections import deque
import hashlib
import time


@dataclass
class ActionSignature:
    action_type: str
    target: str
    page_state_hash: str
    timestamp: float


class LoopDetector:
    
    def __init__(
        self, 
        history_size: int = None,
        loop_threshold: int = None
    ):
        from config import agent_config
        self.history = deque(maxlen=history_size or agent_config.loop_history_size)
        self.loop_threshold = loop_threshold or agent_config.exact_repeat_threshold
    
    def record_action(
        self,
        action: dict,
        page_state: dict
    ) -> ActionSignature:
        
        signature = ActionSignature(
            action_type=action.get('action', ''),
            target=action.get('target', ''),
            page_state_hash=self._hash_page_state(page_state),
            timestamp=time.time()
        )
        
        self.history.append(signature)
        return signature
    
    def detect_loop(self) -> Optional[dict]:
        
        if len(self.history) < self.loop_threshold:
            return None
        
        exact_loop = self._detect_exact_repeat()
        if exact_loop:
            return exact_loop
        
        cycle_loop = self._detect_cycle()
        if cycle_loop:
            return cycle_loop
        
        no_progress = self._detect_no_progress()
        if no_progress:
            return no_progress
        
        return None
    
    def _detect_exact_repeat(self) -> Optional[dict]:
        
        if len(self.history) < self.loop_threshold:
            return None
        
        recent = list(self.history)[-self.loop_threshold:]
        
        first_action = recent[0]
        all_same_action = all(
            act.action_type == first_action.action_type and
            act.target == first_action.target
            for act in recent
        )
        
        all_same_page = all(
            act.page_state_hash == first_action.page_state_hash
            for act in recent
        )
        
        if all_same_action and all_same_page:
            return {
                'type': 'EXACT_REPEAT',
                'action': first_action.action_type,
                'target': first_action.target,
                'count': len(recent),
                'message': f'Repeated "{first_action.action_type} {first_action.target}" {len(recent)} times'
            }
        
        return None
    
    def _detect_cycle(self) -> Optional[dict]:
        
        if len(self.history) < 4:
            return None
        
        recent = list(self.history)
        
        for cycle_len in [2, 3]:
            if len(recent) < cycle_len * 2:
                continue
            
            cycle1 = recent[-cycle_len*2:-cycle_len]
            cycle2 = recent[-cycle_len:]
            
            if self._cycles_match(cycle1, cycle2):
                page_states_same = all(
                    c.page_state_hash == cycle2[i % cycle_len].page_state_hash
                    for i, c in enumerate(cycle1)
                )
                
                if page_states_same:
                    return {
                        'type': 'CYCLE',
                        'cycle_length': cycle_len,
                        'actions': [f"{a.action_type} {a.target}" for a in cycle2],
                        'message': f'Repeating cycle of {cycle_len} actions'
                    }
        
        return None
    
    def _cycles_match(self, cycle1: List[ActionSignature], cycle2: List[ActionSignature]) -> bool:
        if len(cycle1) != len(cycle2):
            return False
        
        return all(
            c1.action_type == c2.action_type and c1.target == c2.target
            for c1, c2 in zip(cycle1, cycle2)
        )
    
    def _detect_no_progress(self) -> Optional[dict]:
        
        if len(self.history) < self.loop_threshold:
            return None
        
        recent = list(self.history)[-self.loop_threshold:]
        
        first_hash = recent[0].page_state_hash
        all_same_state = all(
            act.page_state_hash == first_hash
            for act in recent
        )
        
        if all_same_state:
            actions_different = not all(
                act.action_type == recent[0].action_type and
                act.target == recent[0].target
                for act in recent
            )
            
            if actions_different:
                return {
                    'type': 'NO_PROGRESS',
                    'count': len(recent),
                    'actions': [f"{a.action_type} {a.target}" for a in recent],
                    'message': f'Page state unchanged after {len(recent)} different actions'
                }
        
        return None
    
    def _hash_page_state(self, page_state: dict) -> str:
        # Use sorted, deduplicated interactive element texts instead of raw page_text.
        # Dynamic content (counters, timestamps) flips page_text on every step but
        # leaves the set of interactive element labels stable — so the hash stays
        # consistent when the page is functionally unchanged.
        elements = page_state.get('interactive_elements', [])
        elem_texts = sorted({
            e.get('text', '')[:30].lower().strip()
            for e in elements
            if e.get('text', '').strip()
        })
        state_str = (
            page_state.get('current_url', '')
            + page_state.get('page_title', '')
            + str(len(elements))
            + str(elem_texts[:20])  # top 20 unique element labels
        )
        return hashlib.md5(state_str.encode()).hexdigest()
    
    def get_alternative_suggestion(self, loop_info: dict) -> str:
        
        loop_type = loop_info['type']
        
        if loop_type == 'EXACT_REPEAT':
            return f"Stop repeating '{loop_info['action']} {loop_info['target']}'. Try a DIFFERENT element or wait for the page to load."
        
        elif loop_type == 'CYCLE':
            actions = ', '.join(loop_info['actions'])
            return f"Breaking cycle: {actions}. Try a completely different approach to achieve the goal."
        
        elif loop_type == 'NO_PROGRESS':
            return "Multiple actions taken but page state unchanged. Try: 1) Waiting longer, 2) Refreshing page, 3) Different element, or 4) Re-evaluating if goal is achievable."
        
        return "Loop detected. Try a different approach."
    
    def reset(self):
        self.history.clear()
