import time
from dataclasses import dataclass, field
from typing import Dict, List
from collections import defaultdict
import statistics


@dataclass
class PerformanceMetrics:
    total_time: float = 0.0
    page_state_extraction_time: float = 0.0
    element_finding_time: float = 0.0
    action_execution_time: float = 0.0
    llm_decision_time: float = 0.0
    validation_time: float = 0.0
    
    total_actions: int = 0
    page_state_extractions: int = 0
    element_finds: int = 0
    llm_calls: int = 0
    
    element_strategies_used: Dict[str, int] = field(default_factory=lambda: defaultdict(int))
    
    cache_hits: int = 0
    cache_misses: int = 0


class PerformanceMonitor:
    
    def __init__(self):
        self.metrics = PerformanceMetrics()
        self.operation_times: Dict[str, List[float]] = defaultdict(list)
        self.start_time = None
    
    def start_task(self):
        self.start_time = time.time()
        self.metrics = PerformanceMetrics()
    
    def end_task(self):
        if self.start_time:
            self.metrics.total_time = time.time() - self.start_time
    
    def time_operation(self, operation_name: str):
        return _OperationTimer(self, operation_name)
    
    def record_operation_time(self, operation_name: str, duration: float):
        self.operation_times[operation_name].append(duration)
        
        if operation_name == 'page_state_extraction':
            self.metrics.page_state_extraction_time += duration
            self.metrics.page_state_extractions += 1
        elif operation_name == 'element_finding':
            self.metrics.element_finding_time += duration
            self.metrics.element_finds += 1
        elif operation_name == 'action_execution':
            self.metrics.action_execution_time += duration
            self.metrics.total_actions += 1
        elif operation_name == 'llm_decision':
            self.metrics.llm_decision_time += duration
            self.metrics.llm_calls += 1
        elif operation_name == 'validation':
            self.metrics.validation_time += duration
    
    def record_element_strategy(self, strategy: str):
        self.metrics.element_strategies_used[strategy] += 1
    
    def record_cache_hit(self):
        self.metrics.cache_hits += 1
    
    def record_cache_miss(self):
        self.metrics.cache_misses += 1
    
    def get_report(self) -> dict:
        total = self.metrics.total_time
        
        if total == 0:
            return {}
        
        breakdown = {
            'page_state': (self.metrics.page_state_extraction_time / total) * 100,
            'element_finding': (self.metrics.element_finding_time / total) * 100,
            'action_execution': (self.metrics.action_execution_time / total) * 100,
            'llm_decision': (self.metrics.llm_decision_time / total) * 100,
            'validation': (self.metrics.validation_time / total) * 100
        }
        
        bottleneck = max(breakdown.items(), key=lambda x: x[1])
        
        cache_total = self.metrics.cache_hits + self.metrics.cache_misses
        cache_hit_rate = (self.metrics.cache_hits / cache_total * 100) if cache_total > 0 else 0
        
        avg_times = {}
        for op, times in self.operation_times.items():
            if times:
                avg_times[op] = statistics.mean(times)
        
        return {
            'total_time': total,
            'total_actions': self.metrics.total_actions,
            'time_per_action': total / self.metrics.total_actions if self.metrics.total_actions > 0 else 0,
            'breakdown_percent': breakdown,
            'bottleneck': bottleneck[0],
            'bottleneck_percent': bottleneck[1],
            'cache_hit_rate': cache_hit_rate,
            'element_strategies': dict(self.metrics.element_strategies_used),
            'average_times': avg_times,
            'optimization_suggestions': self._generate_suggestions(breakdown, cache_hit_rate)
        }
    
    def _generate_suggestions(self, breakdown: dict, cache_hit_rate: float) -> List[str]:
        suggestions = []
        
        if breakdown['page_state'] > 30:
            suggestions.append("Page state extraction is slow (>30%). Consider caching.")
        
        if breakdown['element_finding'] > 25:
            suggestions.append("Element finding is slow (>25%). Optimize detection strategies.")
        
        if breakdown['llm_decision'] > 40:
            suggestions.append("LLM decisions are slow (>40%). Consider using faster model.")
        
        if cache_hit_rate < 20:
            suggestions.append(f"Low cache hit rate ({cache_hit_rate:.1f}%). Improve caching strategy.")
        
        if not suggestions:
            suggestions.append("Performance is well optimized!")
        
        return suggestions
    
    def print_report(self):
        report = self.get_report()
        
        if not report:
            print("No performance data collected")
            return
        
        print("\n" + "="*60)
        print("📊 PERFORMANCE REPORT")
        print("="*60)
        
        print(f"\n⏱️  Total Time: {report['total_time']:.2f}s")
        print(f"🎯 Total Actions: {report['total_actions']}")
        print(f"📈 Time per Action: {report['time_per_action']:.2f}s")
        
        print(f"\n🔍 Time Breakdown:")
        for operation, percent in sorted(report['breakdown_percent'].items(), key=lambda x: x[1], reverse=True):
            bar = "█" * int(percent / 2)
            print(f"   {operation:20s} {percent:5.1f}% {bar}")
        
        print(f"\n🚨 Bottleneck: {report['bottleneck']} ({report['bottleneck_percent']:.1f}%)")
        print(f"\n💾 Cache Hit Rate: {report['cache_hit_rate']:.1f}%")
        
        print(f"\n🎯 Element Strategies Used:")
        for strategy, count in report['element_strategies'].items():
            print(f"   {strategy:20s} {count}")
        
        print(f"\n💡 Optimization Suggestions:")
        for suggestion in report['optimization_suggestions']:
            print(f"   • {suggestion}")
        
        print("="*60 + "\n")


class _OperationTimer:
    
    def __init__(self, monitor: PerformanceMonitor, operation_name: str):
        self.monitor = monitor
        self.operation_name = operation_name
        self.start_time = None
    
    def __enter__(self):
        self.start_time = time.time()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = time.time() - self.start_time
        self.monitor.record_operation_time(self.operation_name, duration)
        return False


_performance_monitor = PerformanceMonitor()


def get_performance_monitor() -> PerformanceMonitor:
    return _performance_monitor
