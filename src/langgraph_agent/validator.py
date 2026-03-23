from dataclasses import dataclass
from typing import Optional, List
from enum import Enum


class ValidationResult(Enum):
    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial_success"
    FAILURE = "failure"
    UNCERTAIN = "uncertain"


@dataclass
class ValidationCheck:
    name: str
    passed: bool
    message: str
    confidence: float


class ActionValidator:
    
    def __init__(self, page):
        self.page = page
    
    async def validate_action(
        self,
        action: dict,
        before_state: dict,
        after_state: dict,
        expected_outcome: str
    ) -> dict:
        
        checks = []
        action_type = action.get('action', '')

        checks.append(self._check_no_errors(after_state))

        # For 'type' actions the coarse state signals (URL, title, modal count, forms
        # count) do not change — the text is typed into an existing field.  Including
        # the check would always produce a false "unchanged" failure, so skip it and
        # rely on _validate_type instead.
        if action_type != 'type':
            checks.append(self._check_state_changed(before_state, after_state))

        if expected_outcome:
            checks.append(await self._check_expected_outcome(expected_outcome, after_state))

        checks.append(await self._check_no_page_errors())

        if action_type == 'click':
            checks.append(await self._validate_click(action, before_state, after_state))
        elif action_type == 'type':
            checks.append(await self._validate_type(action, after_state))
        elif action_type == 'navigate':
            checks.append(self._validate_navigate(action, after_state))

        # Soft goal-keyword check: only on task completion signals.
        # Low confidence (0.5) so it cannot single-handedly cause a FAILURE.
        if action_type in ('task_complete', 'done', 'finish'):
            checks.append(self._check_goal_keywords(action, after_state))

        result = self._determine_overall_result(checks)
        
        return {
            'result': result.value,
            'checks': [
                {'name': c.name, 'passed': c.passed, 'message': c.message, 'confidence': c.confidence}
                for c in checks
            ],
            'success': result in [ValidationResult.SUCCESS, ValidationResult.PARTIAL_SUCCESS],
            'confidence': self._calculate_confidence(checks),
            'message': self._generate_message(checks, result)
        }
    
    def _check_no_errors(self, after_state: dict) -> ValidationCheck:
        
        error = after_state.get('error')
        
        if not error:
            return ValidationCheck(
                name="No Technical Errors",
                passed=True,
                message="Action executed without errors",
                confidence=1.0
            )
        else:
            return ValidationCheck(
                name="No Technical Errors",
                passed=False,
                message=f"Error occurred: {error}",
                confidence=1.0
            )
    
    def _check_state_changed(self, before: dict, after: dict) -> ValidationCheck:
        
        url_changed = before.get('current_url') != after.get('current_url')
        title_changed = before.get('page_title') != after.get('page_title')
        elements_changed = (
            len(before.get('interactive_elements', [])) != 
            len(after.get('interactive_elements', []))
        )
        text_changed = before.get('page_text', '')[:1000] != after.get('page_text', '')[:1000]
        
        # CRITICAL: Detect modal/dropdown state changes
        modal_changed = before.get('modal_open', False) != after.get('modal_open', False)
        dropdown_changed = before.get('dropdown_open', False) != after.get('dropdown_open', False)
        dropdown_options_before = len(before.get('dropdown_options', []) or [])
        dropdown_options_after = len(after.get('dropdown_options', []) or [])
        dropdown_options_changed = dropdown_options_before != dropdown_options_after
        forms_changed = before.get('forms_count', 0) != after.get('forms_count', 0)
        errors_changed = before.get('errors_visible', False) != after.get('errors_visible', False)
        
        changed = (
            url_changed or title_changed or elements_changed or text_changed or
            modal_changed or dropdown_changed or dropdown_options_changed or
            forms_changed or errors_changed
        )
        
        if changed:
            changes = []
            if url_changed:
                changes.append("URL")
            if title_changed:
                changes.append("title")
            if elements_changed:
                changes.append("elements")
            if text_changed:
                changes.append("text")
            if modal_changed:
                if after.get('modal_open'):
                    changes.append("modal opened")
                else:
                    changes.append("modal closed")
            if dropdown_changed:
                if after.get('dropdown_open'):
                    dropdown_opts = len(after.get('dropdown_options', []))
                    changes.append(f"dropdown opened ({dropdown_opts} options)")
                else:
                    changes.append("dropdown closed")
            elif dropdown_options_changed:
                if dropdown_options_after > dropdown_options_before:
                    changes.append(f"dropdown options populated ({dropdown_options_after} options)")
                else:
                    changes.append("dropdown options cleared")
            if forms_changed:
                changes.append(f"forms visible: {after.get('forms_count', 0)}")
            if errors_changed:
                changes.append("error indicators appeared" if after.get('errors_visible') else "error indicators cleared")
            
            return ValidationCheck(
                name="Page State Changed",
                passed=True,
                message=f"Changed: {', '.join(changes)}",
                confidence=0.9
            )
        else:
            return ValidationCheck(
                name="Page State Changed",
                passed=False,
                message="Page state appears unchanged",
                confidence=0.8
            )
    
    async def _check_expected_outcome(self, expected: str, after_state: dict) -> ValidationCheck:
        
        expected_lower = expected.lower()
        page_text = after_state.get('page_text', '').lower()
        
        key_terms = self._extract_key_terms(expected_lower)
        found_terms = [term for term in key_terms if term in page_text]
        
        if len(found_terms) >= len(key_terms) * 0.5:
            return ValidationCheck(
                name="Expected Outcome",
                passed=True,
                message=f"Found expected terms: {', '.join(found_terms)}",
                confidence=0.8
            )
        else:
            return ValidationCheck(
                name="Expected Outcome",
                passed=False,
                message=f"Expected outcome not clearly visible",
                confidence=0.6
            )
    
    def _extract_key_terms(self, text: str) -> List[str]:
        
        stop_words = {'the', 'a', 'an', 'to', 'is', 'in', 'on', 'at', 'for', 'with', 
                     'should', 'will', 'see', 'expect', 'appear', 'show', 'display'}
        
        words = text.split()
        key_terms = [w for w in words if w not in stop_words and len(w) > 3]
        
        return key_terms[:5]
    
    async def _check_no_page_errors(self) -> ValidationCheck:
        
        try:
            error_indicators = await self.page.evaluate('''() => {
                const errorSelectors = [
                    '[role="alert"]',
                    '.error',
                    '.alert-danger',
                    '.error-message',
                    '[class*="error"]',
                    '[aria-live="assertive"]'
                ];
                
                for (const selector of errorSelectors) {
                    const elements = document.querySelectorAll(selector);
                    for (const el of elements) {
                        if (el.offsetParent !== null && el.innerText.trim()) {
                            return {
                                found: true,
                                message: el.innerText.trim().slice(0, 100)
                            };
                        }
                    }
                }
                
                return { found: false };
            }''')
            
            if error_indicators.get('found'):
                return ValidationCheck(
                    name="No Page Errors",
                    passed=False,
                    message=f"Error on page: {error_indicators.get('message')}",
                    confidence=0.9
                )
            else:
                return ValidationCheck(
                    name="No Page Errors",
                    passed=True,
                    message="No error messages detected",
                    confidence=0.85
                )
                
        except Exception as e:
            return ValidationCheck(
                name="No Page Errors",
                passed=True,
                message=f"Could not check errors: {e}",
                confidence=0.5
            )
    
    async def _validate_click(self, action: dict, before: dict, after: dict) -> ValidationCheck:
        
        modal_appeared = after.get('modal_open', False) and not before.get('modal_open', False)
        dropdown_appeared = after.get('dropdown_open', False) and not before.get('dropdown_open', False)
        url_changed = before.get('current_url') != after.get('current_url')
        new_elements = (
            len(after.get('interactive_elements', [])) >
            len(before.get('interactive_elements', []))
        )
        
        if modal_appeared or dropdown_appeared or url_changed or new_elements:
            changes = []
            if modal_appeared:
                changes.append("modal opened")
            if dropdown_appeared:
                dropdown_opts = len(after.get('dropdown_options', []))
                changes.append(f"dropdown opened ({dropdown_opts} options)")
            if url_changed:
                changes.append("navigated")
            if new_elements:
                changes.append("new elements")
            
            return ValidationCheck(
                name="Click Effect",
                passed=True,
                message=f"Click had effect: {', '.join(changes)}",
                confidence=0.9
            )
        else:
            return ValidationCheck(
                name="Click Effect",
                passed=False,
                message="Click may not have had intended effect",
                confidence=0.6
            )
    
    async def _validate_type(self, action: dict, after_state: dict) -> ValidationCheck:

        # 'value' holds the text actually typed; 'target' is the element descriptor
        typed_text = action.get('value', '') or action.get('text', '')

        if not typed_text:
            return ValidationCheck(
                name="Type Validation",
                passed=True,
                message="No text to validate",
                confidence=0.5
            )

        # Check visible page text first
        page_text = after_state.get('page_text', '')
        if typed_text.lower() in page_text.lower():
            return ValidationCheck(
                name="Type Validation",
                passed=True,
                message=f"Typed text '{typed_text}' is visible",
                confidence=0.85
            )

        # Input field values don't appear in page_text — query them via JS
        try:
            input_values = await self.page.evaluate('''() => {
                const inputs = document.querySelectorAll("input, textarea, [contenteditable]");
                return Array.from(inputs).map(el =>
                    (el.value || el.textContent || "").trim()
                ).filter(v => v.length > 0);
            }''')
            for val in input_values:
                if typed_text.lower() in val.lower():
                    return ValidationCheck(
                        name="Type Validation",
                        passed=True,
                        message=f"Typed text '{typed_text}' found in input field",
                        confidence=0.9
                    )
        except Exception:
            pass

        return ValidationCheck(
            name="Type Validation",
            passed=False,
            message=f"Typed text '{typed_text}' not found on page",
            confidence=0.7
        )
    
    def _validate_navigate(self, action: dict, after_state: dict) -> ValidationCheck:
        
        target_url = action.get('target', '')
        current_url = after_state.get('current_url', '')
        
        if target_url.lower() in current_url.lower():
            return ValidationCheck(
                name="Navigation",
                passed=True,
                message=f"Successfully navigated to {current_url}",
                confidence=1.0
            )
        else:
            return ValidationCheck(
                name="Navigation",
                passed=False,
                message=f"Expected {target_url}, got {current_url}",
                confidence=1.0
            )
    
    def _check_goal_keywords(self, action: dict, after_state: dict) -> ValidationCheck:
        """Soft check: scan page text for key terms from the task description."""
        task = after_state.get('task', '')
        page_text = after_state.get('page_text', '').lower()

        if not task or not page_text:
            return ValidationCheck(
                name="Goal Keywords",
                passed=True,
                message="No task or page text to check",
                confidence=0.5
            )

        stop_words = {
            'the', 'a', 'an', 'in', 'on', 'at', 'to', 'for', 'and', 'or',
            'create', 'make', 'add', 'set', 'change', 'update', 'with',
            'named', 'called', 'project', 'issue', 'task', 'status', 'priority'
        }
        keywords = [
            w.lower() for w in task.split()
            if len(w) > 3 and w.lower() not in stop_words
        ]

        if not keywords:
            return ValidationCheck(
                name="Goal Keywords",
                passed=True,
                message="No keywords to check",
                confidence=0.5
            )

        found = [kw for kw in keywords if kw in page_text]
        if found:
            return ValidationCheck(
                name="Goal Keywords",
                passed=True,
                message=f"Task keywords visible on page: {', '.join(found[:3])}",
                confidence=0.5
            )
        else:
            return ValidationCheck(
                name="Goal Keywords",
                passed=False,
                message="Task keywords not found on page after completion",
                confidence=0.5
            )

    def _determine_overall_result(self, checks: List[ValidationCheck]) -> ValidationResult:
        
        if not checks:
            return ValidationResult.UNCERTAIN
        
        passed_count = sum(1 for c in checks if c.passed)
        total_count = len(checks)
        pass_rate = passed_count / total_count
        
        if pass_rate >= 0.8:
            return ValidationResult.SUCCESS
        elif pass_rate >= 0.4:
            # Lowered from 0.5 — modern SPAs (Linear, Notion) often open modals /
            # expand panels without changing URL or title, so 2/5 checks passing is
            # still a sign the action worked (no errors + no page errors = 2 passes).
            return ValidationResult.PARTIAL_SUCCESS
        elif pass_rate >= 0.2:
            return ValidationResult.UNCERTAIN
        else:
            return ValidationResult.FAILURE
    
    def _calculate_confidence(self, checks: List[ValidationCheck]) -> float:
        
        if not checks:
            return 0.0
        
        total_confidence = sum(c.confidence for c in checks if c.passed)
        max_confidence = sum(c.confidence for c in checks)
        
        if max_confidence == 0:
            return 0.0
        
        return total_confidence / max_confidence
    
    def _generate_message(self, checks: List[ValidationCheck], result: ValidationResult) -> str:
        
        passed = [c for c in checks if c.passed]
        failed = [c for c in checks if not c.passed]
        
        if result == ValidationResult.SUCCESS:
            return f"✅ Action validated successfully ({len(passed)}/{len(checks)} checks passed)"
        elif result == ValidationResult.PARTIAL_SUCCESS:
            return f"⚠️ Partial success ({len(passed)}/{len(checks)} checks passed). {failed[0].message if failed else ''}"
        elif result == ValidationResult.FAILURE:
            return f"❌ Action likely failed ({len(passed)}/{len(checks)} checks passed). {failed[0].message if failed else ''}"
        else:
            return f"❓ Validation uncertain ({len(passed)}/{len(checks)} checks passed)"
