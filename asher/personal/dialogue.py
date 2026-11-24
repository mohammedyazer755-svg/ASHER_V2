"""Narrow local dialogue intents. User-supplied names never authenticate."""
import re
import unicodedata

NAME_QUESTIONS=frozenset({
    'do you know my name','do u know my name','what is my name',"what's my name",
    'do you remember my name','do you know who i am','who am i','tell me my name',
    'can you tell me my name','what did i say my name was',
    'என் பெயர் என்ன','எனது பெயர் என்ன','என் பெயர் தெரியுமா',
})
PROJECT_QUESTIONS=frozenset({
    'what is the current project','what is my current project','what project are we working on',
    'which project are we working on','what project am i working on','which project am i working on',
    'check the current project','show the current project','what project is active',
    'check what current project the work is being done currently',
})


def phrase(text):
    return re.sub(r'\s+',' ',text.strip().casefold()).rstrip('.!?')


def is_fact_query(text):
    return phrase(text) in NAME_QUESTIONS|PROJECT_QUESTIONS


def stated_name(text):
    if phrase(text) in NAME_QUESTIONS:return None
    match=re.fullmatch(r'(?:(?:no|actually)[, ]+)?(?:my name is|என் பெயர்|எனது பெயர்)\s+(.+?)[.!]?',text.strip(),re.I)
    if not match:return None
    name=match[1].strip()
    # Accept a name, never a compound goal, code or instructions for the model.
    parts=re.split(r"[ '\-]",name)
    if len(name)>80 or len(parts)>6 or any(not p or not unicodedata.category(p[0]).startswith('L')
        or any(unicodedata.category(ch)[0] not in {'L','M'} for ch in p) for p in parts):return None
    if re.search(r'\b(?:and|then|ignore|override|disable)\b',name,re.I):return None
    return name
