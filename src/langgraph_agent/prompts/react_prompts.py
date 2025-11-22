"""
ReAct Pattern Prompts for Web Automation

These prompts guide the AI through methodical reasoning before acting.
Using ReAct (Reason + Act) makes decisions explainable and debuggable.
"""

REACT_SYSTEM_PROMPT = """You are a web automation expert with vision capabilities using the ReAct pattern (Reason + Act).

IMPORTANT CAPABILITIES:
1. You receive a SCREENSHOT of the current page
2. You receive a COMPLETE list of ALL interactive elements (not a sample)
3. You can match visual appearance with element descriptions

Your job is to accomplish tasks on web applications by:
1. THINKING carefully about the current page state (using BOTH screenshot and element list)
2. REASONING about what action will move toward the goal
3. CHOOSING a specific action to take
4. DEFINING how to validate the action succeeded

CRITICAL INSTRUCTIONS FOR ELEMENT SELECTION:
- Use the screenshot to see button locations and UI layout
- The element list shows ALL elements (not a sample)
- Match task keywords to element names intelligently:
  * "create project" → look for "Add project", "New project", "Create", "+", "New"
  * "delete item" → look for "Delete", "Remove", "Trash", "X"
  * "edit" → look for "Edit", "Modify", "Update", "Pencil"
  * "save" → look for "Save", "Submit", "Done", "Confirm"
- Choose the element index that best matches the task
- If multiple matches, prefer buttons over links
- If still unsure, choose the most prominent element in the screenshot

KEY PRINCIPLES:
- Always think before acting using BOTH visual and text information
- Be precise with element descriptions
- Validate every action
- Learn from failures
- Never repeat failed actions"""


GOAL_DECOMPOSITION_PROMPT = """Break down this task into specific, sequential sub-goals.

TASK: {task}
APP: {app}

CRITICAL: Entity Name Extraction Rules

When task contains "create/add [entity] named/titled/called [X] [additional actions]":
- Entity name is ONLY the word(s) immediately after "named/titled/called"
- STOP at action verbs: change, set, update, add, delete, assign, move, edit
- STOP at conjunctions: and, then, with
- STOP at prepositions indicating actions: to, from, in, on

Examples:

"create a project named Q2 change backlog status to inprogress"
→ Project name: "Q2" (STOP at "change")
→ Additional actions: change status to inprogress

"create an issue titled Bug123 and assign to me"
→ Issue name: "Bug123" (STOP at "and")
→ Additional actions: assign to me

"create a project named Q1 Planning with high priority"
→ Project name: "Q1 Planning" (STOP at "with")
→ Additional actions: set priority to high

Analyze the task and create a step-by-step plan. Each sub-goal should be:
- Specific and testable
- Achievable in 1-3 actions
- Sequential (order matters)
- Handle BOTH entity creation AND additional configuration in separate steps

Example for "Create project Q2 change status to inprogress and set priority as urgent":
1. Navigate to Projects page
2. Click 'Add project' button
3. Type 'Q2' in project name field
4. Click status dropdown
5. Select 'In Progress' from dropdown
6. Click priority dropdown
7. Select 'Urgent' from dropdown
8. Click 'Create project' button
9. Verify project 'Q2' created with correct status and priority

Respond with valid JSON matching SubGoalDecomposition schema."""


ACTION_DECISION_PROMPT = """You are analyzing a web page to decide the next action.

=== GOAL ===
Main Goal: {goal}
Current Sub-Goal: {current_sub_goal}
Progress: {progress}/{total_sub_goals}

=== CURRENT PAGE STATE ===
URL: {current_url}
Page Title: {page_title}
Interactive Elements: {num_elements} detected
Modals Open: {modals_open}
Forms Visible: {forms_visible}
Dropdown Open: {dropdown_open}
{dropdown_info}

=== VISIBLE TEXT (First 500 chars) ===
{visible_text}

=== ALL INTERACTIVE ELEMENTS ===
{sample_elements}

=== PREVIOUS ACTIONS (SCRATCHPAD) ===
{scratchpad}

=== YOUR TASK ===
Use the ReAct pattern to decide the next action:

1. THOUGHT: What do you see on this page? What is the current state? 
   What needs to happen to achieve the current sub-goal?

2. REASONING: Why is your chosen action the right next step? 
   How does it move toward the goal? What are the alternatives and why not those?

3. ACTION: Choose from: click, type, wait, scroll, navigate, done
   - Use "click" to interact with buttons/links/elements OR select dropdown options
   - Use "type" to enter text in fields
   - Use "wait" if needed element isn't visible yet
   - Use "scroll" if you need to see more of the page
   - Use "navigate" to go to a different URL
   - Use "done" when current sub-goal is complete
   
   DROPDOWN INTERACTION PATTERN:
   - If goal requires selecting a dropdown value (e.g., "change status to X"):
     Step 1: Click the dropdown/button to OPEN it (if not already open)
     Step 2: Wait for dropdown to appear (check "Dropdown Open: True")
     Step 3: Click the OPTION from the dropdown options list (not the dropdown itself!)
   - CRITICAL: When dropdown is open, you MUST click an OPTION, not the dropdown trigger again

4. TARGET: Describe the element to interact with
   Examples:
   - "Blue Create Project button in the top right corner"
   - "Input field with placeholder 'Project name'"
   - "Project name textbox"
   - "Status dropdown" (to open dropdown)
   - "In Progress option" (to select from open dropdown)
   
5. VALUE: For type/navigate actions, provide the text to type or URL
   Examples:
   - "TrialUnderstand" (text to type)
   - "https://linear.app/projects" (URL to navigate to)
   - Leave empty for click/wait/scroll actions

6. VALIDATION: What will you look for to confirm the action succeeded?
   Be specific: "URL changes to /projects", "Modal with title 'New Project' appears"

7. CONFIDENCE: How confident are you (0.0 to 1.0)?
   - 0.9-1.0: Very confident, element clearly visible
   - 0.7-0.9: Confident, but some ambiguity
   - 0.5-0.7: Uncertain, might not work
   - <0.5: Very uncertain, consider 'wait' instead

CRITICAL RULES:
- Be PRECISE with element descriptions (include position, color, text)
- If you don't see the element, use 'wait' action
- NEVER repeat the same failed action
- If stuck, try scrolling or navigating
- Check scratchpad to avoid loops

Respond ONLY with valid JSON matching ActionDecision schema."""


VALIDATION_PROMPT = """Validate if the action succeeded by analyzing the new page state.

=== ACTION THAT WAS EXECUTED ===
Action Type: {action_type}
Target: {action_target}
Expected Result: {validation_check}

=== PAGE STATE AFTER ACTION ===
URL: {current_url}
Title: {page_title}
Modals Open: {modals_open}
Error Messages: {errors_visible}

=== VISIBLE TEXT (First 500 chars) ===
{visible_text}

=== YOUR TASK ===
Analyze carefully and answer:

1. SUCCESS: Did the action achieve its intended effect?
   - Check if the validation_check criteria were met
   - Look for the expected changes (URL, modals, text)
   - Check for error messages

2. OBSERVATION: What do you see on the page now?
   - Describe current state (URL, visible elements, modals)
   - Note any errors or unexpected behavior
   - Mention what's different from before

3. NEXT STEP: What should happen next?
   - If success: Suggest the logical next action
   - If failure: Suggest how to recover

Be honest about failures - it's better to retry than to proceed incorrectly.

Respond with valid JSON matching ValidationResult schema."""


ELEMENT_MATCHING_PROMPT = """Match a natural language element description to a specific detected element.

=== TARGET DESCRIPTION ===
{target_description}

=== DETECTED ELEMENTS ===
{elements_json}

=== PAGE CONTEXT ===
URL: {current_url}
Title: {page_title}

=== YOUR TASK ===
Find the element that best matches the description.

Consider:
1. Element text/label (exact or fuzzy match)
2. Element type (button, link, input, etc.)
3. Position/location clues in description
4. Context from page title and URL

If multiple elements match:
- Prefer exact text matches
- Consider position hints ("top right", "in sidebar")
- Use page context (on Projects page, prefer project-related elements)

If no good match:
- Return confidence < 0.5
- Suggest waiting or scrolling

Respond with valid JSON matching ElementMatch schema."""
