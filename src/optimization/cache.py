from typing import Optional, Any
from dataclasses import dataclass
import time
import hashlib


@dataclass
class CacheEntry:
    value: Any
    timestamp: float
    ttl: float
    
    def is_expired(self) -> bool:
        return time.time() - self.timestamp > self.ttl


class AgentCache:
    
    def __init__(self):
        self._cache = {}
        self.hits = 0
        self.misses = 0
    
    def get(self, key: str) -> Optional[Any]:
        if key in self._cache:
            entry = self._cache[key]
            
            if not entry.is_expired():
                self.hits += 1
                return entry.value
            else:
                del self._cache[key]
        
        self.misses += 1
        return None
    
    def set(self, key: str, value: Any, ttl: float = 5.0):
        self._cache[key] = CacheEntry(
            value=value,
            timestamp=time.time(),
            ttl=ttl
        )
    
    def clear(self):
        self._cache.clear()
        self.hits = 0
        self.misses = 0
    
    def get_stats(self) -> dict:
        total = self.hits + self.misses
        hit_rate = (self.hits / total * 100) if total > 0 else 0
        
        return {
            'hits': self.hits,
            'misses': self.misses,
            'hit_rate': hit_rate,
            'size': len(self._cache)
        }
    
    @staticmethod
    def generate_key(prefix: str, *args) -> str:
        key_str = f"{prefix}:" + ":".join(str(arg) for arg in args)
        return hashlib.md5(key_str.encode()).hexdigest()


_agent_cache = AgentCache()


def get_cache() -> AgentCache:
    return _agent_cache
