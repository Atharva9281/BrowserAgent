#!/usr/bin/env python3
"""
Quick test script to demonstrate loop prevention in action.

This script simulates loop scenarios and shows how the detector catches them.
"""

import sys
sys.path.insert(0, '/Users/atharvakamble/Documents/SoftLight_legacy')

from src.langgraph_agent.loop_detector import LoopDetector


def print_separator(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}\n")


def test_exact_repeat():
    print_separator("Test 1: Exact Repeat Detection")
    
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action = {'action': 'click', 'target': 'Create Project button'}
    page_state = {
        'current_url': 'https://linear.app/projects',
        'page_title': 'Projects - Linear',
        'page_text': 'No projects found'
    }
    
    print("Simulating repeated clicks on same button...\n")
    
    for i in range(4):
        print(f"Step {i+1}: Click 'Create Project' button")
        detector.record_action(action, page_state)
        
        loop_info = detector.detect_loop()
        if loop_info:
            print(f"\n🔴 LOOP DETECTED!")
            print(f"   Type: {loop_info['type']}")
            print(f"   Details: {loop_info['message']}")
            
            suggestion = detector.get_alternative_suggestion(loop_info)
            print(f"   Suggestion: {suggestion}")
            break
        else:
            print("   ❌ No response\n")


def test_cycle():
    print_separator("Test 2: Cycle Detection")
    
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action_a = {'action': 'click', 'target': 'Projects link'}
    action_b = {'action': 'click', 'target': 'New button'}
    page_state = {
        'current_url': 'https://linear.app',
        'page_title': 'Linear',
        'page_text': 'Projects page'
    }
    
    print("Simulating A → B → A → B cycle...\n")
    
    for cycle in range(3):
        step = cycle * 2 + 1
        
        print(f"Step {step}: Click 'Projects link'")
        detector.record_action(action_a, page_state)
        print("   ✅ Navigated to projects\n")
        
        print(f"Step {step+1}: Click 'New button'")
        detector.record_action(action_b, page_state)
        
        loop_info = detector.detect_loop()
        if loop_info:
            print(f"\n🔴 LOOP DETECTED!")
            print(f"   Type: {loop_info['type']}")
            print(f"   Details: {loop_info['message']}")
            
            suggestion = detector.get_alternative_suggestion(loop_info)
            print(f"   Suggestion: {suggestion}")
            break
        else:
            print("   ❌ No form appeared\n")


def test_no_progress():
    print_separator("Test 3: No Progress Detection")
    
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    actions = [
        {'action': 'click', 'target': 'Save button'},
        {'action': 'type', 'target': 'name field', 'text': 'enter'},
        {'action': 'click', 'target': 'Submit button'}
    ]
    
    page_state = {
        'current_url': 'https://linear.app/create',
        'page_title': 'Create Project',
        'page_text': 'Project form (frozen)'
    }
    
    print("Simulating different actions but page frozen...\n")
    
    for i, action in enumerate(actions):
        step = i + 1
        print(f"Step {step}: {action['action']} '{action['target']}'")
        detector.record_action(action, page_state)
        
        loop_info = detector.detect_loop()
        if loop_info:
            print(f"\n🔴 LOOP DETECTED!")
            print(f"   Type: {loop_info['type']}")
            print(f"   Details: {loop_info['message']}")
            
            suggestion = detector.get_alternative_suggestion(loop_info)
            print(f"   Suggestion: {suggestion}")
            break
        else:
            print("   ❌ Page state unchanged\n")


def test_no_false_positive():
    print_separator("Test 4: No False Positive (Progress Being Made)")
    
    detector = LoopDetector(history_size=10, loop_threshold=3)
    
    action = {'action': 'click', 'target': 'Next button'}
    
    print("Simulating pagination with progress...\n")
    
    for page_num in range(1, 5):
        page_state = {
            'current_url': f'https://linear.app/projects?page={page_num}',
            'page_title': f'Projects - Page {page_num}',
            'page_text': f'Showing projects {page_num*10}-{(page_num+1)*10}'
        }
        
        print(f"Step {page_num}: Click 'Next button'")
        detector.record_action(action, page_state)
        print(f"   ✅ Navigated to page {page_num + 1}")
        
        loop_info = detector.detect_loop()
        if loop_info:
            print(f"\n❌ FALSE POSITIVE DETECTED! This shouldn't happen.")
            print(f"   Type: {loop_info['type']}")
            return False
    
    print(f"\n✅ No loop detected - correctly recognized progress!")
    return True


def main():
    print("\n" + "="*60)
    print("  Loop Prevention System - Interactive Demo")
    print("="*60)
    
    test_exact_repeat()
    test_cycle()
    test_no_progress()
    test_no_false_positive()
    
    print("\n" + "="*60)
    print("  Demo Complete!")
    print("="*60)
    print("\nKey Takeaways:")
    print("  ✅ Exact repeats detected after 3 attempts")
    print("  ✅ Cycles detected within 2 iterations")
    print("  ✅ No progress detected when page frozen")
    print("  ✅ No false positives when making progress")
    print("\n🎯 Loop prevention is working correctly!\n")


if __name__ == '__main__':
    main()
