"""Local language preferences and narrow command aliases; never translate payloads."""
from __future__ import annotations
import re

SUPPORTED_LANGUAGES = frozenset({'en','ta'})


def parse_languages(raw):
    values=tuple(dict.fromkeys(part.strip().lower() for part in raw.split(',') if part.strip()))
    if not values or not set(values)<=SUPPORTED_LANGUAGES:
        raise ValueError('ASHER_SPEECH_LANGUAGES must contain en, ta, or en,ta.')
    return values


def has_tamil(text):
    return bool(re.search(r'[\u0b80-\u0bff]',str(text)))


def normalize_local_command(text):
    """Only whole known commands or anchored app verbs; message text stays literal."""
    original=str(text).strip()
    value=re.sub(r'^(?:ஹே\s+)?(?:அஷர்|ஆஷர்|ஆஷேர்)[,!: ]+','',original).strip()
    key=value.casefold().rstrip('.!?;: ')
    exact={
        'மணி என்ன':'what time is it','இப்போது மணி என்ன':'what time is it',
        'நேரம் என்ன':'what time is it','என்ன நேரம்':'what time is it',
        'time enna':'what time is it','ippo time enna':'what time is it','mani enna':'what time is it',
        'இன்று என்ன தேதி':'what is the date','இன்றைய தேதி என்ன':'what is the date',
        'நிறுத்து':'stop','நிறுத்துங்கள்':'stop','niruthu':'stop',
        'போதும்':'go to sleep','தூங்கு':'go to sleep','thoongu':'go to sleep',
        'தொடரு':'continue','தொடரவும்':'continue','thodaru':'continue',
        'என்ன செய்து கொண்டிருக்கிறாய்':'what is my current task',
        'சத்தத்தை நிறுத்து':'mute','சத்தத்தை இயக்கு':'unmute',
    }
    if key in exact:return exact[key]
    # Recognize app-opening commands, not arbitrary substrings inside a send.
    match=re.fullmatch(r'(.{1,120}?)\s+(?:open pannu|open pannunga|ஓபன் பண்ணு|ஓபன் பண்ணுங்க|திற|திறக்கவும்|திறந்து விடு)',value,re.I)
    if match:
        target=match[1].strip()
        aliases={'கால்குலேட்டர்':'Calculator','கால்குலேட்டரை':'Calculator','நோட்பேட்':'Notepad',
                 'நோட்பேடை':'Notepad','ஆன்டிகிராவிட்டி':'Antigravity','விஎஸ் கோடு':'Visual Studio Code'}
        # Compound goals must retain their clauses for planner coverage checks.
        if not re.search(r'\b(?:and|then|send|saying|message)\b|அனுப்பு|செய்தி',target,re.I):
            return 'open '+aliases.get(target,target)
    return value


def transcription_preferences(config):
    from asher.voice.transcription import TranscriptionConfig
    languages=getattr(config,'speech_languages',('en',))
    model=config.whisper_model
    if 'ta' in languages and ('distil-' in str(model).casefold() or str(model).casefold().endswith('.en')):
        raise ValueError('Tamil speech needs a multilingual Whisper model; the English-only model was not used.')
    return TranscriptionConfig(model_size=model,device=config.whisper_device,
        cuda_compute_type=config.whisper_compute_type if config.whisper_compute_type!='auto' else 'float16',
        language=languages[0] if len(languages)==1 else None,allowed_languages=languages,normalize_volume=True)
