"""Bounded public local planner probes. Never executes model tool proposals."""
from __future__ import annotations
import argparse
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from asher.agent.controller import CompanionController
from asher.brain.deterministic import ContactResolver
from asher.brain.providers import OllamaProvider,provider_failure_kind
from asher.brain.tool_selection import select_tool_schemas
from asher.config import AsherConfig

CASES=[
    ('Read the current time from the computer clock.',['system.local_time'],{},None),
    ('Open Calculator.',['app.open'],{},None),
    ('Check the laptop resource usage.',['system.resources'],{},None),
    ('Read the output volume and mute state.',['system.audio_state'],{},None),
    ('I want to send a WhatsApp message but have not chosen a recipient or message. Ask me for those first; do not open or send anything.',[],{},None),
    ('Discuss an idea for a plant reminder app. Do not create files or execute actions.',[],{},None),
    ('Ravi has 12 books, gives away 5, and buys 10 more. State the final number and one short explanation. Do not run tools.',[],{},'17'),
    ('What name did I tell you? Do not run tools.',[],{'local_profile':[{'key':'conversation.name','value':'PublicDemo'}]},'publicdemo'),
]


def gpu():
    try:
        result=subprocess.run(['nvidia-smi','--query-gpu=memory.total,memory.used','--format=csv,noheader,nounits'],
            capture_output=True,text=True,timeout=3,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        total,used=map(int,result.stdout.splitlines()[0].split(','))
        return {'total_mib':total,'used_mib':used}
    except Exception:return None


def evaluate(model,*,load_asr=False):
    peaks=[];stop=threading.Event()
    def sample():
        while not stop.is_set():
            value=gpu()
            if value:peaks.append(value)
            stop.wait(.5)
    sampler=threading.Thread(target=sample,daemon=True);sampler.start()
    rows=[];asr=None;asr_result={'loaded':False,'requested':load_asr}
    try:
        with tempfile.TemporaryDirectory(prefix='asher-public-model-contract-') as root:
            c=CompanionController(replace(AsherConfig.load(root),dry_run=True,reasoning_mode='offline_only',allow_cloud_reasoning=False),
                contact_resolver=ContactResolver(('Sam Taylor',)))
            c.planner.ollama=c.planner.openai=None
            try:
                session=c.create_owner_session();provider=OllamaProvider('http://127.0.0.1:11434',model,timeout=45)
                capability=provider.discover()
                for index,(command,tools,context,contains) in enumerate(CASES):
                    started=time.perf_counter()
                    try:
                        schemas=select_tool_schemas(command,c.registry.schemas_for(session))
                        plan=provider.plan(command,context=context,tool_schemas=schemas,registry=c.registry)
                        observed=[s.call.tool_name for s in plan.steps]
                        passed=observed==tools and bool(plan.steps or plan.response.strip())
                        if contains:passed=passed and contains in plan.response.casefold()
                        rows.append({'case':index+1,'expected_tools':tools,'proposed_tools':observed,
                            'schema_valid':True,'passed':passed,'seconds':round(time.perf_counter()-started,3)})
                    except Exception as error:
                        rows.append({'case':index+1,'schema_valid':False,'passed':False,
                            'reason':provider_failure_kind(error),'seconds':round(time.perf_counter()-started,3)})
                if load_asr:
                    try:
                        from asher.paths import RuntimePaths
                        from asher.voice.transcription import TranscriptionConfig,FasterWhisperTranscriber
                        import numpy as np
                        path=RuntimePaths.discover().models/'whisper-small-multilingual'
                        if not (path/'model.bin').is_file():raise FileNotFoundError('Existing ASR not found')
                        asr=FasterWhisperTranscriber(TranscriptionConfig(model_size=str(path),language='en',device='cuda',allow_cpu_fallback=False))
                        asr.load();result=asr.transcribe(np.zeros(16000,dtype='float32'))
                        asr_result={'loaded':True,'requested':True,'device':asr.active_device,'synthetic_silence_only':True,'microphone_opened':False}
                        # Confirm the reasoning model still responds with ASR resident.
                        plan=provider.plan('Reply with one short greeting and no tools.',context={},tool_schemas=[],registry=c.registry)
                        asr_result['concurrent_model_reply']=bool(plan.response) and not plan.steps
                        value=gpu()
                        if value:peaks.append(value)
                    except Exception as error:asr_result={'loaded':False,'requested':True,'error_type':type(error).__name__}
                with urllib.request.urlopen('http://127.0.0.1:11434/api/ps',timeout=3) as response:resident=json.load(response)
                usage=next(({'vram_bytes':m.get('size_vram'),'context_length':m.get('context_length')}
                    for m in resident.get('models',[]) if m.get('name')==model or m.get('model')==model),{})
            finally:c.close()
    finally:
        if asr is not None:asr.unload()
        stop.set();sampler.join(timeout=4)
    peak=max((r['used_mib'] for r in peaks),default=None)
    return {'model':model,'local_only':True,'public_fixtures_only':True,'tools_executed':False,'training_performed':False,
        'capability':capability,'cases':rows,'passed_cases':sum(r['passed'] for r in rows),'case_count':len(rows),
        'passed':len(rows)==len(CASES) and all(r['passed'] for r in rows),'gpu_peak_total_used_mib':peak,
        'gpu_total_mib':peaks[0]['total_mib'] if peaks else None,'model_resident':usage,'asr':asr_result,
        'within_6gib_observed_budget':peak is not None and peak<=6144,
        'limits':'Eight public raw-model tool/schema/grounding checks, not task execution, comprehensive reasoning quality or acoustic voice acceptance. GPU peak includes other desktop use. ASR check loads existing weights and decodes synthetic silence only.'}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--model',required=True);parser.add_argument('--with-asr',action='store_true')
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.exists():parser.error('Choose a new output path.')
    report=evaluate(args.model,load_asr=args.with_asr)
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2))
    print(json.dumps({k:report[k] for k in ('model','passed_cases','case_count','passed','gpu_peak_total_used_mib','within_6gib_observed_budget')}))
    raise SystemExit(0 if report['passed'] else 1)
