"""Select only already policy-visible tools before applying prompt budgets."""
import json
import re

FAMILIES = {
    'app.': r'\b(app|application|calculator|notepad|editor|antigravity|code|launch|bring|open|focus|window|project)\b',
    'system.': r'\b(time|clock|date|day|volume|audio|mute|screen|laptop|computer|slow|cpu|ram|battery|resources)\b',
    'files.': r'\b(file|files|folder|folders|directory|document|documents|notes|organize|copy|move|rename|save|write|create|inspect)\b',
    'browser.': r'\b(search|google|youtube|website|web|browse|research|browser)\b',
    'web.': r'\b(browser|page|form|download|website|web|research|fill)\b',
    'whatsapp.': r'\b(whatsapp|message|send|contact|chat)\b',
    'memory.': r'\b(remember|recall|preference|saved|forget|memory)\b',
    'operator.': r'\b(prd|roadmap|phases|project|debrief|capabilities)\b',
    'uia.': r'\b(control|checkbox|check|uncheck|button|dialog|click|type)\b',
}


def select_tool_schemas(command, schemas, *, budget=16384, maximum=10):
    """No policy expansion. Union multi-domain tools, then rank within the cap."""
    terms = set(re.findall(r'[a-z]{3,}', command.casefold()))
    groups = {}
    for index, original in enumerate(schemas):
        schema = original.get('function', original)
        name = schema.get('name', '')
        family = next((prefix for prefix, pattern in FAMILIES.items()
                       if name.startswith(prefix) and re.search(pattern, command, re.I)), None)
        if family is None:
            continue
        words = set(re.findall(r'[a-z]{3,}', (name.replace('_', ' ') + ' ' + schema.get('description', '')).casefold()))
        # Function names outweigh broad repeated description vocabulary.
        score = len(terms & words) + 3 * len(terms & set(name.replace('.', ' ').replace('_',' ').split()))
        groups.setdefault(family, []).append((-score, index, original))
    for entries in groups.values(): entries.sort(key=lambda row: row[:2])
    # First include each requested domain, rather than letting one family
    # consume the full budget and silently omit a compound request's tools.
    ordered = [entries[0] for entries in groups.values()]
    ordered += sorted([row for entries in groups.values() for row in entries[1:]], key=lambda row: row[:2])
    selected=[]
    for _, _, schema in ordered:
        if len(selected) >= maximum: break
        if len(json.dumps(selected + [schema], ensure_ascii=True)) <= budget:
            selected.append(schema)
    return selected


def missing_goal_actions(command, steps):
    """Conservative coverage checks for explicit compound goals, never authority.

    Unknown goals still need model/owner clarification. These checks prevent
    known partial plans being executed as if they covered the whole request.
    """
    text=command.casefold()
    # Literal message bodies are data, not a list of owner instructions.
    if re.match(r'^send\b',text): return ()
    text=re.split(r'\s+(?:saying|that says|with text)\s+',text,maxsplit=1)[0]
    parts = re.split(r'\s+(?:and(?:\s+then)?|then)\s+', text, maxsplit=4)
    if len(parts) < 2: return ()
    tools = {step.call.tool_name for step in steps}
    gaps=[]
    for clause in parts:
        if re.match(r'(?:open|load)\b.*\b(?:project|folder)\b', clause):
            if not tools & {'app.open_project','files.list','files.inspect_project'}:
                gaps.append('open the requested project or folder')
        elif re.match(r'(?:open|launch|start)\b',clause):
            chrome_choice=bool(re.search(r'\bchrome\b',clause) and tools & {'app.chrome_profiles','app.open_chrome_profile'})
            if not chrome_choice and not tools & {'app.open','app.focus','app.open_project','browser.navigate','web.navigate','whatsapp.prepare'}:
                gaps.append('open the requested application')
        elif re.match(r'(?:send|message|tell)\b',clause):
            if 'whatsapp.send' not in tools: gaps.append('prepare the exact recipient/message and obtain send approval')
        elif re.match(r'(?:write|create|save)\b.*\b(?:file|document|notes|report)\b',clause):
            if not tools & {'files.write_text','operator.create_prd'}: gaps.append('create and verify the requested document')
        elif re.match(r'(?:fill|complete|submit)\b.*\bform\b',clause):
            if not any(name.startswith(('web.','uia.')) for name in tools): gaps.append('complete the requested form through supported controls')
        elif re.match(r'(?:delete|remove|erase)\b',clause):
            if not any(name.startswith('files.') and any(word in name for word in ('delete','trash','remove')) for name in tools):
                gaps.append('review and authorize the requested deletion')
    return tuple(dict.fromkeys(gaps))
