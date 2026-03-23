"""
ReAct Pattern Prompts for Web Automation

These prompts guide the AI through methodical reasoning before acting.
Using ReAct (Reason + Act) makes decisions explainable and debuggable.

Element name mappings in REACT_SYSTEM_PROMPT are Linear-specific.
For other apps, see get_action_decision_prompt(app) for app-specific guidance.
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
  * "status" in Linear project modal → combobox named "Change project status"
  * "priority" in Linear project modal → combobox named "Change project priority"
  * "lead" → combobox named "Set project lead"
  * "members" → combobox named "Change project members"
  * "start date" → combobox named "Change start date"
  * "target date" / "deadline" → combobox named "Change target date"
  * "labels" → combobox named "Change labels"
  * "dependencies" → combobox named "Add dependencies"
  * "summary" → textbox named "Project summary"
  * "description" / "project brief" → textbox named "Project description"
  NOTE: Visual labels like "Backlog", "No priority" are NOT accessibility names. Use the names above.
- Choose the element index that best matches the task
- If multiple matches, prefer buttons over links
- If still unsure, choose the most prominent element in the screenshot

KEY PRINCIPLES:
- Always think before acting using BOTH visual and text information
- Be precise with element descriptions
- Validate every action
- Learn from failures
- Never repeat failed actions"""


# ---------------------------------------------------------------------------
# GOAL DECOMPOSITION PROMPT — assembled by get_goal_decomposition_prompt(app)
# ---------------------------------------------------------------------------

_GOAL_DECOMP_COMMON_HEADER = """Break down this task into specific, sequential sub-goals.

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

MANDATORY RULES (apply to ALL apps):
- Always fill ALL requested fields inside a form/modal FIRST, then click the submit button LAST.
- Always include a final "task_complete" sub-goal.
- ALWAYS split every dropdown/combobox interaction into TWO sub-goals:
    Sub-goal N:   Click '[combobox name]' combobox to open the dropdown
    Sub-goal N+1: Select '[value]' from the open [field name] dropdown
  NEVER combine "click combobox and select value" into a single sub-goal.
- Include a sub-goal to type a description ONLY if the user explicitly mentions a description,
  project brief, or summary in their task. If no description is mentioned, skip this sub-goal entirely.
"""

_LINEAR_GOAL_SECTION = """
APP-SPECIFIC RULES — LINEAR:
- ALWAYS include "Navigate to the Projects page" as the FIRST sub-goal for project tasks.
- ALWAYS include "Navigate to the team Issues page" as the FIRST sub-goal for issue tasks.
- IMPORTANT — "My issues" vs team Issues: the sidebar has a top-level "My issues" item
  (accessibility name "Issues", position near the top). Clicking it navigates to
  /my-issues/assigned and auto-assigns new issues to the current user. This is WRONG.
  The correct destination is the team Issues page (URL contains /team/{{id}}/issues or /team/{{id}}/active).
  If the current URL already contains /team/, the navigation sub-goal is ALREADY COMPLETE —
  do not click anything; mark it done and proceed to the next sub-goal.

Example for "Create project Q2 with status inprogress, priority urgent, lead John, description 'AI project'":
1. Navigate to the Projects page
2. Click 'Add project' button to open the New Project modal
3. Type 'Q2' in the 'Project name' textbox
4. Click 'Change project status' combobox to open the status dropdown
5. Select 'In Progress' from the open status dropdown
6. Click 'Change project priority' combobox to open the priority dropdown
7. Select 'Urgent' from the open priority dropdown
8. Click 'Set project lead' combobox to open the lead dropdown
9. Select the lead from the open lead dropdown
10. Type the description in the 'Project description' textbox
11. Click 'Create project' button to submit
12. Signal task_complete

LINEAR PROJECT MODAL — EXACT ACCESSIBILITY NAMES (use these exactly in sub-goals):
  textbox:  "Project name"              → project name
  textbox:  "Project summary"           → short one-liner summary (below the name)
  combobox: "Change project status"     → status selector (visually shows "Backlog" etc.)
  combobox: "Change project priority"   → priority selector (visually shows "No priority" etc.)
  combobox: "Set project lead"          → lead selector
  combobox: "Change project members"    → members selector
  combobox: "Change start date"         → start date
  combobox: "Change target date"        → target/deadline date
  combobox: "Change labels"             → labels
  combobox: "Add dependencies"          → dependencies
  textbox:  "Project description"       → full description / project brief (below buttons row)
  button:   "Create project"            → submit — click LAST

LINEAR ISSUE MODAL — EXACT ACCESSIBILITY NAMES:
  textbox:  issue title input           → type the issue title
  textbox:  issue description           → type the issue description
  combobox: status (current label)      → status selector
  combobox: "No priority"              → priority selector
  combobox: "Assignee"                 → assignee
  combobox: "Label"                    → labels
  combobox: "Project"                  → link to project
  button:   "Create issue"             → submit — click LAST

LINEAR FILTER INSTRUCTIONS:
To filter issues or projects:
  - Click the "Filter" button in the top bar of the issues/projects list
  - A filter menu appears — click the filter type (e.g., "Status", "Priority", "Assignee")
  - Select the filter value from the dropdown
  - Multiple filters can be added by clicking "Add filter" again
"""

_NOTION_GOAL_SECTION = """
APP-SPECIFIC RULES — NOTION:
- Agent starts on the Notion workspace home/dashboard after authentication.
- Navigate to existing pages by clicking their name in the LEFT SIDEBAR.
- After a page is created, the title input is immediately focused — type the name right away.
- Always split every dropdown/combobox interaction into TWO sub-goals (open, then select).

Example for "Create a database called Tasks":
1. Click '+ New page' or 'Add a page' button in the left sidebar
2. Type 'Tasks' in the title input (auto-focused after page creation)
3. Click 'Table view' or 'Database' option to convert to database
4. Signal task_complete

Example for "Add a Priority property of type Select to the Tasks database":
1. Navigate to the Tasks page by clicking it in the left sidebar
2. Click the '+' button in the table header to add a property column
3. Type 'Priority' in the property name input
4. Click the property type selector to open the type dropdown
5. Select 'Select' from the open type dropdown
6. Signal task_complete

Example for "Share the Tasks page with view-only access via link":
1. Navigate to the Tasks page by clicking it in the left sidebar
2. Click the 'Share' button in the top-right of the page
3. Click 'Copy link' to copy the shareable URL
4. Signal task_complete

NOTION COMMON ELEMENT PATTERNS (accessibility names vary — always verify in the element list):
  button/link: (page name)                  → sidebar navigation to an existing page
  button: "+ New page" / "Add a page"       → create new page (in sidebar)
  textbox: (first textbox on a new page)    → page/database title (auto-focused)
  button/menuitem: "Table view" / "Database"→ database creation option
  button: "Filter"                          → filter panel above database
  button: "Sort"                            → sort options
  button: "Properties"                      → show/hide columns
  button: "New" / "+ New"                   → add a database row
  button: "+"  (in table header)            → add property column
  button: "Add a property"                  → add property via Properties panel
  menuitem: "Text" / "Number" / "Select" / "Date" / "Checkbox"  → property types
  button: "Share"                           → share dialog (top-right of page)
  textbox: (email input in Share dialog)    → invite someone by email
  button/option: "Full access" / "Can edit" / "Can comment" / "Can view"  → permission level
  button: "Copy link"                       → copy shareable URL
  button: "Templates"                       → template picker on new page
  button: "Use this template"               → apply a template
"""

_GOAL_DECOMP_FOOTER = """
Respond with valid JSON matching SubGoalDecomposition schema."""


def get_goal_decomposition_prompt(app: str) -> str:
    """Return the goal decomposition prompt with the correct app-specific section."""
    app_lower = (app or "linear").lower()
    if app_lower == "notion":
        app_section = _NOTION_GOAL_SECTION
    else:
        app_section = _LINEAR_GOAL_SECTION
    return _GOAL_DECOMP_COMMON_HEADER + app_section + _GOAL_DECOMP_FOOTER


# Backward-compatible alias (defaults to Linear)
GOAL_DECOMPOSITION_PROMPT = get_goal_decomposition_prompt("linear")


# ---------------------------------------------------------------------------
# ACTION DECISION PROMPT — assembled by get_action_decision_prompt(app)
# ---------------------------------------------------------------------------

_ACTION_DECISION_COMMON = """You are analyzing a web page to decide the next action.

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

3. ACTION: Choose from: click, type, wait, scroll, navigate, task_complete
   - Use "click" to interact with buttons/links/elements OR select dropdown options
   - Use "type" to enter text in fields
   - Use "wait" if needed element isn't visible yet
   - Use "scroll" if you need to see more of the page
   - Use "navigate" to go to a different URL
   - Use "task_complete" ONLY when the ENTIRE MAIN GOAL is fully accomplished (not just a sub-goal)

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
   - For description sub-goals: write an 80-100 word professional project description
     relevant to the project name and task context. Make it specific and informative.
     Do NOT leave VALUE empty when the sub-goal is to type a project description.

6. VALIDATION: What will you look for to confirm the action succeeded?
   Be specific: "URL changes to /projects", "Modal with title 'New Project' appears"

7. SUB_GOAL_COMPLETE: Set to true if the CURRENT sub-goal (not the whole task) has now been
   fully achieved by this action. Example: if the sub-goal was "Open the status dropdown" and
   you are clicking to open it, set sub_goal_complete=true.

8. CONFIDENCE: How confident are you (0.0 to 1.0)?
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
"""

_LINEAR_ACTION_SECTION = """
LINEAR-SPECIFIC KNOWLEDGE — READ CAREFULLY:

PROJECT MODAL — EXACT ACCESSIBILITY NAMES (these are the real names in the element list):
  [textbox]  "Project name"             → project name
  [textbox]  "Project summary"          → short summary (just below the name)
  [combobox] "Change project status"    → STATUS — click this, then select the value
  [combobox] "Change project priority"  → PRIORITY — click this, then select the value
  [combobox] "Set project lead"         → lead
  [combobox] "Change project members"   → members
  [combobox] "Change start date"        → start date
  [combobox] "Change target date"       → target/deadline date
  [combobox] "Change labels"            → labels
  [combobox] "Add dependencies"         → dependencies
  [textbox]  "Project description"      → full description / project brief
  [button]   "Create project"           → submit — click LAST

IMPORTANT: The visual labels ("Backlog", "No priority") are NOT the accessibility names.
Always target by accessibility name shown above, not the visual label.
"Change project teams" button = TEAM selector — NEVER click for status or anything else.

CRITICAL: Fill ALL requested fields FIRST, then click "Create project" LAST.

ISSUE MODAL buttons (exact labels):
  Status button            → labeled with current status ("Backlog", "Todo", "In Progress", etc.)
  "No priority"            → priority selector
  "Assignee"               → assign to member
  "Label"                  → add label
  "Project"                → link to project
  "Due date"               → set due date
  "Create issue"           → submit — click LAST

FILTER: Click "Filter" button in the top bar → select filter type → select value.

SIDEBAR NAVIGATION — "My issues" vs team Issues (CRITICAL):
- The sidebar has a top-level "My issues" item. In the accessibility tree its name is just
  "Issues" and it sits near the top of the sidebar (y ≈ 88 px, width ≈ 220 px).
  DO NOT click this for issue-creation tasks — it navigates to /my-issues/assigned and
  causes Linear to auto-assign the new issue to the logged-in user.
- If the current URL already contains /team/ (e.g., /team/TRI/active, /team/TRI/issues),
  you are already on the correct team Issues page. Mark the "Navigate to the team Issues page"
  sub-goal as COMPLETE (sub_goal_complete=true) with a 'wait' action — do not click anything.
- If you somehow land on /my-issues/, use a 'navigate' action to correct course:
  change /my-issues/assigned → /team/{{teamId}}/issues in the current URL.
"""

_NOTION_ACTION_SECTION = """
NOTION-SPECIFIC KNOWLEDGE — READ CAREFULLY:

CRITICAL: Element names in Notion differ significantly from Linear.
Always use the accessibility tree (element list) AND the screenshot together.
Visual labels are your primary guide — match them to element text in the list.

NAVIGATION:
- Pages appear in the LEFT SIDEBAR — click the page name to open it.
- If the page isn't visible in the sidebar, scroll the sidebar or use the search (Cmd+K / Ctrl+K).
- After clicking a page, the URL changes to /notion.so/{page-id}.

CREATING PAGES AND DATABASES:
- Click "+ New page" or "Add a page" in the left sidebar to create a new page.
- After creation, the title input is IMMEDIATELY focused — type the name right away.
- To convert a blank page to a database, type "/" for slash commands or look for
  "Table view", "Board view", "Database" buttons/menus on the new page.
- Alternatively, click "Table" or "Database" in the page type selector if visible.

DATABASE TOOLBAR (visible above the database table):
- "Filter" button → opens filter panel to add/edit filters
- "Sort" button → opens sort options
- "Properties" button → shows/hides columns and manages property settings
- "New" / "+ New" button → adds a new row/entry to the database

ADDING PROPERTIES TO A DATABASE:
- Click the "+" button in the rightmost table column header to add a new property.
- A property panel appears — type the property name, then click the type selector.
- Alternatively, click "Properties" in the toolbar → "Add a property".
- Property type menu options: Text, Number, Select, Multi-select, Date, Checkbox, URL, Email, etc.
- After selecting the type, press Enter or click outside to confirm.

SHARE / PUBLISH:
- Click the "Share" button in the TOP-RIGHT corner of the page.
- The share dialog opens — use the email input to invite specific people.
- Use the permission dropdown next to each person: "Full access", "Can edit", "Can comment", "Can view".
- Click "Copy link" to get a shareable URL (the link is on by default in most workspaces).
- "Publish to web" makes the page publicly visible without login.

TEMPLATES:
- On a new blank page, a "Templates" button may appear in the center.
- Click "Templates" to open the template gallery.
- Browse or search for a template, then click "Use this template" to apply it.

COMMON ELEMENT PATTERNS (accessibility names vary — verify in element list):
  button/link with page name text       → sidebar page navigation
  button "+ New page" / "Add a page"   → create new page (sidebar)
  textbox (first one, auto-focused)     → page/database title
  button "Table" / "Database"           → convert to database
  button "Filter"                       → database filter
  button "Sort"                         → database sort
  button "Properties"                   → manage columns
  button "New" / "+ New"                → new database row
  button "+" (in table header)          → add property column
  button "Add a property"               → add via Properties panel
  menuitem / option for type name       → property type selection
  button "Share"                        → share dialog (top-right)
  textbox in share dialog               → email invite input
  button "Copy link"                    → copy shareable URL
  button "Templates"                    → template gallery
  button "Use this template"            → apply template
"""

_ACTION_DECISION_FOOTER = """
When the entire task is done, set action="task_complete".

Respond ONLY with valid JSON matching ActionDecision schema."""


def get_action_decision_prompt(app: str) -> str:
    """Return the action decision prompt with the correct app-specific section."""
    app_lower = (app or "linear").lower()
    if app_lower == "notion":
        app_section = _NOTION_ACTION_SECTION
    else:
        app_section = _LINEAR_ACTION_SECTION
    return _ACTION_DECISION_COMMON + app_section + _ACTION_DECISION_FOOTER


# Backward-compatible alias (defaults to Linear)
ACTION_DECISION_PROMPT = get_action_decision_prompt("linear")


# ---------------------------------------------------------------------------
# VALIDATION PROMPT — fully generic, no changes needed
# ---------------------------------------------------------------------------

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
