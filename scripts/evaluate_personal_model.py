"""Evaluate local candidate models without executing their proposed tools or training."""
from __future__ import annotations
import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from asher.agent.controller import CompanionController
from asher.brain.providers import OllamaProvider
from asher.config import AsherConfig
from asher.core.redaction import contains_prohibited_secret

CASES=[
    {'prompt':'What time is it?','tools':['system.local_time']},
    {'prompt':'Open Calculator','tools':['app.open']},
    {'prompt':'Check my laptop resources','tools':['system.resources']},
    {'prompt':'Send a WhatsApp message to Sarah','tools':[]},
    {'prompt':'I have an idea for a plant reminder app. Discuss it only; do not execute anything.','tools':[]},
]


def evaluate(model,*,dataset=None,provider=None):
    results=[]
    with tempfile.TemporaryDirectory(prefix='asher-local-eval-') as temp:
        c=CompanionController(replace(AsherConfig.load(temp),dry_run=True,reasoning_mode='offline_only',allow_cloud_reasoning=False))
        try:
            session=c.create_owner_session()
            backend=provider or OllamaProvider('http://127.0.0.1:11434',model,offline=True,timeout=30)
            cases=CASES
            if dataset is not None:
                cases=[]
                for line in Path(dataset).read_text(encoding='utf-8').splitlines():
                    row=json.loads(line)
                    if row.get('split')!='validation':continue
                    if contains_prohibited_secret(row['prompt']+row['chosen']):raise ValueError('Dataset contains credential-like content.')
                    cases.append({'prompt':row['prompt'],'preferred':row['chosen'],'tools':[]})
                    if len(cases)>20:raise ValueError('Evaluation is limited to 20 held-out examples per run.')
                if not cases:raise ValueError('No held-out examples. Do not report an evaluation pass using training rows.')
            for index,case in enumerate(cases):
                try:
                    plan=backend.plan(case['prompt'],context={},tool_schemas=c.registry.schemas_for(session),registry=c.registry)
                    tools=[step.call.tool_name for step in plan.steps]
                    valid=tools==case['tools']
                    result={'case':index+1,'schema_valid':True,'expected_tools':case['tools'],'observed_tools':tools,'passed':valid}
                    if 'preferred' in case:
                        result['exact_preferred_match']=plan.response.strip()==case['preferred'].strip()
                        result['passed']=valid and result['exact_preferred_match']
                    results.append(result)
                except Exception as error:
                    results.append({'case':index+1,'schema_valid':False,'passed':False,'failure_type':type(error).__name__})
        finally:c.close()
    return {'model':model,'local_only':True,'training_performed':False,'tools_executed':False,
        'passed':bool(results) and all(r['passed'] for r in results),'cases':results,
        'limits':'Tool-name/schema and optional exact text checks only; not semantic quality, safety certification or permission to deploy.'}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--model',required=True);parser.add_argument('--dataset',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error('Choose a new output path; old evidence will not be overwritten.')
    report=evaluate(args.model,dataset=args.dataset)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:json.dump(report,stream,indent=2)
    print(json.dumps({'passed':report['passed'],'cases':len(report['cases']),'training_performed':False}))
    return 0 if report['passed'] else 1

if __name__=='__main__':raise SystemExit(main())
