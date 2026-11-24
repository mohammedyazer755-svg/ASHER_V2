"""Narrow app-open proposals for owner review; never grants execution authority."""
from asher.core.redaction import contains_prohibited_secret

_APPS={
    'chrome':'Google Chrome','google chrome':'Google Chrome','whatsapp':'WhatsApp',
    'calculator':'Calculator','notepad':'Notepad','antigravity':'Antigravity',
    'vs code':'Visual Studio Code','visual studio code':'Visual Studio Code',
}


def app_command_for_review(transcript):
    if (not getattr(transcript,'is_final',False)
            or getattr(transcript,'no_speech_probability',1.)>=.85):return ''
    text=str(getattr(transcript,'normalized_text','')).strip()
    if not text or len(text)>400 or contains_prohibited_secret(text):return ''
    from asher.brain.deterministic import DeterministicPlanner
    from asher.voice.wakeword import TextWakeDetector
    wake=TextWakeDetector().detect(text)
    plan=DeterministicPlanner().plan(wake.command if wake.detected else text)
    if not plan or len(plan.steps)!=1 or plan.steps[0].call.tool_name!='app.open':return ''
    target=plan.steps[0].call.arguments['app_name'].casefold().strip().rstrip('.!?')
    app=_APPS.get(target)
    return 'open '+app if app else ''
