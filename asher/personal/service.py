"""Personal companion projection onto the existing typed tools and policy engine."""
from __future__ import annotations
from datetime import datetime, UTC, timedelta
import hashlib
import json
import re
import threading
import sqlite3
from pathlib import Path

from asher.brain.plans import ProposedPlan
from asher.core.redaction import contains_prohibited_secret
from asher.core.requests import current_request_id
from asher.security.policy import ToolPolicy
from asher.tools.registry import ToolDefinition, successful_result, validate_arguments
from asher.types import AuthMethod, Evidence, EvidenceGrade, PlanStep, RiskLevel, Role, ToolCall, VerificationResult
from .store import PersonalStore


PROFILE_FIELDS=('name','response_style','language','default_project','pronunciation')
SAFE_ROUTINE_TOOLS={'app.open','app.open_project','app.focus','system.local_time','system.resources','files.list'}
POSTCONDITION='The requested local operation matches the observed local state.'
VERIFY_METHOD='personal.state.readback'


def schema(properties,required=None):
    return {'type':'object','properties':properties,'required':list(properties) if required is None else required,'additionalProperties':False}


class PersonalCompanion:
    def __init__(self,controller):
        self.c=controller
        self.store=PersonalStore(controller.database)
        self.store.purge_expired(controller.owner)
        self.files=controller.registry.operator_tools.files
        self._cloud_context=set()
        self._capture_overflow=False
        self._privacy_lock=threading.RLock()
        self._capture_error=False

    def mark_cloud(self,session):
        key=(session.session_id,self.c.active_project(session))
        with self._privacy_lock:
            self._cloud_context={k for k in self._cloud_context if self.c.sessions.get(k[0]) is not None}
            if len(self._cloud_context)>=128 and key not in self._cloud_context:self._capture_overflow=True
            else:self._cloud_context.add(key)

    def owner(self,session):
        active=self.c._resolve_session(session)
        if (active is None or active.actor.user_id!=self.c.owner.user_id or active.actor.role is not Role.OWNER
                or active.auth_method not in {AuthMethod.LOCAL_UI,AuthMethod.DEVICE_CREDENTIAL}):
            raise PermissionError('Open the authenticated owner workspace for personal features.')
        return active

    def scope(self,context):
        return self.c.active_project(self.owner(context.session))

    def profiles(self,session):
        session=self.owner(session)
        if not self.c.memory_store.enabled:return []
        return [r for r in self.c.memory_store.list(session.actor,owner_id=session.actor.user_id,
            project_id=self.c.active_project(session),include_sensitive=False,limit=500)
            if r.memory_type=='interaction_preference' and r.key.startswith('profile.')]

    def corrections(self,session,query):
        """Reviewed response preferences, never tool authority or cloud context."""
        session=self.owner(session);scope=self.c.active_project(session)
        if not self.c.memory_store.enabled or self.store.setting(session.actor,'journal',scope)!='on':return []
        normalized=lambda value:re.sub(r'\s+',' ',value.strip().casefold()).rstrip('.!?')
        rows=self.store.experiences(session.actor,scope,limit=100)
        result=[]
        for row in rows:
            if (row['status']=='approved' and row['preferred'] and row['observations']=='[]'
                    and normalized(row['prompt'])==normalized(query)):
                result.append({'key':'reviewed_answer_preference','value':row['preferred'][:1600],
                               'source':'Owner-reviewed local example '+row['id']})
                if len(result)==2:break
        return result

    def snapshot(self,session):
        session=self.owner(session);scope=self.c.active_project(session)
        return {'project':scope,'journal':self.store.setting(session.actor,'journal',scope),
            'semantic':self.store.setting(session.actor,'semantic',scope),'training':'disabled',
            'capture_paused_reason':'Cloud-derived context: start a new local conversation.' if (session.session_id,scope) in self._cloud_context else ('Provenance budget reached; restart before capturing new examples.' if self._capture_overflow else ''),
            'capture_store_warning':'Local experience capture is unavailable; conversation remains usable.' if self._capture_error else '',
            'profile':[{'key':r.key,'value':r.value,'source':r.source} for r in self.profiles(session)],
            'experiences':self.store.experiences(session.actor,scope,limit=50),
            'routines':self.store.routines(session.actor,scope),'notifications':self.store.notifications(session.actor,scope)}

    def definitions(self):
        text=lambda maximum=2000:{'type':'string','minLength':1,'maxLength':maximum}
        specs=[
            ('view',schema({'section':{'type':'string','enum':['profile','learning','routines','notifications']}}),self.view,False),
            ('configure',schema({'feature':{'type':'string','enum':['journal','semantic']},'enabled':{'type':'boolean'}}),self.configure,True),
            ('disable',schema({'feature':{'type':'string','enum':['journal','semantic']}}),self.disable,False),
            ('profile',schema({'field':{'type':'string','enum':list(PROFILE_FIELDS)},'value':{'type':'string','maxLength':1000},'delete':{'type':'boolean'}}),self.profile,True),
            ('review',schema({'id':text(32),'approved':{'type':'boolean'},'preferred':{'type':'string','maxLength':4000},
                'source_digest':text(64),'source':schema({'prompt':text(4000),'response':text(4000),
                    'observations':text(2000),'status':text(20),'preferred':{'type':'string','maxLength':4000}})}),self.review,True),
            ('delete_experience',schema({'id':text(32)}),self.delete_experience,True),
            ('remember',schema({'id':text(32),'key':text(200),'value':text(4000)}),self.remember,True),
            ('task_checkpoint',schema({'summary':text(4000)}),self.task_checkpoint,True),
            ('export',schema({'digest':text(64),'path':text(1024)}),self.export,True),
            ('index',schema({}),self.index,True),
            ('save_routine',schema({'name':text(40),'steps':{'type':'array','minItems':1,'maxItems':5,
                'items':schema({'tool':text(80),'arguments':{'type':'object'},'description':text(300)})}}),self.save_routine,True),
            ('approve_routine',schema({'name':text(40),'digest':text(64),'steps':{'type':'array','maxItems':5,
                'items':schema({'tool':text(80),'arguments':{'type':'object'},'description':text(300)})}}),self.approve_routine,True),
            ('remove',schema({'kind':{'type':'string','enum':['routine','notification']},'id':text(40)}),self.remove,True),
            ('notify',schema({'title':text(300),'due':text(64),'daily':{'type':'boolean'}}),self.notify,True),
            ('health',schema({'repair':{'type':'boolean'}}),self.health,False),
        ]
        definitions=[]
        for name,arguments,handler,write in specs:
            definitions.append(ToolDefinition('personal.'+name,'Local personal companion: '+name.replace('_',' '),arguments,
                ToolPolicy('private_memory_write' if write else 'private_memory',RiskLevel.SENSITIVE if write else RiskLevel.HARMLESS_LOCAL),
                60 if name=='index' else 20,handler,lambda args,n=name:self.preview(n,args),
                verifier=self.verify,idempotent=name in {'view','health'},model_visible=False,
                expected_postcondition=POSTCONDITION,verification_method=VERIFY_METHOD))
        from .screen import ScreenAssistant
        definitions.append(ScreenAssistant(self).definition())
        return tuple(definitions)

    def preview(self,name,args):
        details=dict(args)
        if name=='export':details['notice']='Local reviewed preference pairs only. No training, upload or model activation.'
        if name=='configure':details['notice']='Local opt-in only; model training stays disabled. Pending captures expire after 30 days.'
        if name=='approve_routine':
            # The exact step snapshot is carried in the immutable plan, and its
            # stored digest is checked again by the approval handler.
            details['notice']='Only the saved digest is approved. Every following step still passes normal policy.'
        return ('Local personal companion',name.replace('_',' '),details)

    def result(self,ctx,message,data=None):
        return successful_result(ctx.metadata['call_id'],ctx.metadata['tool_name'],message,
            (Evidence('personal_observation','Local result',data or {}),),dry_run=ctx.dry_run)

    def verify(self,args,ctx,result):
        session=self.owner(ctx.session);scope=self.scope(ctx)
        name=result.tool_name.removeprefix('personal.')
        observed=next((e.data for e in result.evidence if e.kind=='personal_observation'),{})
        confirmed=observed.get('observed') is True
        if name=='configure':confirmed=self.store.setting(session.actor,args['feature'],scope)==('on' if args['enabled'] else 'off')
        elif name=='disable':confirmed=self.store.setting(session.actor,args['feature'],scope)=='off'
        elif name=='profile':
            row=next((r for r in self.profiles(session) if r.key=='profile.'+args['field']),None)
            confirmed=row is None if args['delete'] else row is not None and row.value==args['value'].strip()
        elif name=='task_checkpoint':
            row=next((r for r in self.c.memory_store.list(session.actor,owner_id=session.actor.user_id,project_id=scope,include_sensitive=False)
                if r.memory_type=='task' and r.key=='task.latest'),None)
            confirmed=row is not None and row.value==args['summary']
        elif name in {'review','delete_experience'}:
            row=next((r for r in self.store.experiences(session.actor,scope,limit=1000) if r['id']==args['id']),None)
            confirmed=row is None if name=='delete_experience' else row is not None and row['status']==('approved' if args['approved'] else 'rejected') and row['preferred']==args['preferred'].strip()
        elif name in {'save_routine','approve_routine'}:
            row=next((r for r in self.store.routines(session.actor,scope) if r['name']==args['name']),None)
            confirmed=row is not None and json.loads(row['steps'])==args['steps']
            if name=='approve_routine':confirmed=confirmed and row['digest']==args['digest']
        elif name=='remove':
            rows=self.store.routines(session.actor,scope) if args['kind']=='routine' else self.store.notifications(session.actor,scope)
            key='name' if args['kind']=='routine' else 'id'
            confirmed=not any(r[key]==args['id'] for r in rows)
        elif name=='notify':confirmed=any(r['id']==observed.get('id') and r['title']==args['title'] for r in self.store.notifications(session.actor,scope))
        elif name=='export':
            text,digest,_=self.dataset(session)
            confirmed=digest==args['digest'] and self.files.verify_written_text({'path':args['path'],'content':text},ctx,result).grade is EvidenceGrade.CONFIRMED
        elif name=='remember':
            memory=self.c.memory_store.get(session.actor,observed.get('memory_id',''),project_id=scope)
            confirmed=memory is not None and memory.value==args['value'] and memory.source_id==args['id']
        elif name=='index':
            identities=observed.get('indexed_ids',[]);count=0
            with self.c.database.connect() as db:
                for identity in identities:
                    record=self.c.memory_store.get(session.actor,identity,project_id=scope)
                    if record is None:continue
                    row=db.execute('SELECT fingerprint,model FROM memory_embeddings WHERE memory_id=?',(record.memory_id,)).fetchone()
                    if row and row['fingerprint']==self.c.memory_retriever.semantic.fingerprint(record) and row['model']==self.c.memory_retriever.semantic.model:count+=1
            confirmed=count==len(identities)==observed.get('indexed',0)
        return VerificationResult(EvidenceGrade.CONFIRMED if confirmed else EvidenceGrade.NOT_OBSERVED,
            POSTCONDITION,VERIFY_METHOD,(Evidence('personal_readback','Observed local state',{'matches':confirmed},source=VERIFY_METHOD),))

    def view(self,args,ctx):
        session=self.owner(ctx.session);scope=self.scope(ctx);section=args['section']
        if section=='profile':data=[{'key':r.key,'value':r.value} for r in self.profiles(session)]
        elif section=='learning':data={'capture':self.store.setting(session.actor,'journal',scope),'training':'disabled',
            'experiences':self.store.experiences(session.actor,scope)}
        elif section=='routines':data=self.store.routines(session.actor,scope)
        else:data=self.store.notifications(session.actor,scope)
        return self.result(ctx,json.dumps(data,ensure_ascii=False,indent=2),{'observed':True})

    def configure(self,args,ctx):
        session=self.owner(ctx.session);scope=self.scope(ctx)
        if ctx.dry_run:return self.result(ctx,'Dry run: personal settings unchanged.')
        if args['enabled'] and not self.c.memory_store.enabled:
            raise PermissionError('Enable local memory before enabling experience capture or semantic indexing.')
        self.store.configure(session.actor,args['feature'],args['enabled'],scope)
        actual=self.store.setting(session.actor,args['feature'],scope)
        if args['feature']=='semantic' and not args['enabled']:
            with self.c.database.transaction() as db:
                db.execute('DELETE FROM memory_embeddings WHERE memory_id IN (SELECT memory_id FROM memory_records WHERE owner_id=? AND project_id=?)',
                           (session.actor.user_id,scope))
        return self.result(ctx,f"Local {args['feature']} is {actual}. Model training remains disabled.",
            {'observed':actual==('on' if args['enabled'] else 'off')})

    def disable(self,args,ctx):
        # Privacy opt-out never grants a permission or needs a second approval.
        return self.configure({'feature':args['feature'],'enabled':False},ctx)

    def validate_profile(self,args):
        if args['field'] not in PROFILE_FIELDS:raise ValueError('Unsupported profile field.')
        value=args['value']
        if not args['delete']:
            value=self.store.clean(value,limit=1000)
            if args['field']=='response_style' and value not in {'concise','detailed','direct','warm','balanced'}:
                raise ValueError('Choose concise, detailed, direct, warm or balanced.')
        return value

    def profile(self,args,ctx):
        session=self.owner(ctx.session);scope=self.scope(ctx)
        field=args['field'];value=self.validate_profile(args)
        if ctx.dry_run:return self.result(ctx,'Dry run: profile unchanged.')
        existing=next((r for r in self.profiles(session) if r.key=='profile.'+field),None)
        if args['delete']:
            if existing:self.c.memory_store.delete(session.actor,existing.memory_id,confirmed=True,project_id=scope)
        else:
            self.c.memory_store.put(session.actor,owner_id=session.actor.user_id,memory_type='interaction_preference',
                key='profile.'+field,value=value,source='Explicit owner profile review',source_type='user',
                owner_session_id=session.session_id,project_id=scope,consented=True,confirmed=True)
        current=next((r for r in self.profiles(session) if r.key=='profile.'+field),None)
        return self.result(ctx,'Personal profile updated locally.',{'observed':current is None if args['delete'] else current is not None and current.value==value})

    def review(self,args,ctx):
        session=self.owner(ctx.session);scope=self.scope(ctx)
        if ctx.dry_run:return self.result(ctx,'Dry run: example not reviewed.')
        row=next((r for r in self.store.experiences(session.actor,scope,limit=1000) if r['id']==args['id']),None)
        if row is None or args['source']!={k:row[k] for k in ('prompt','response','observations','status','preferred')}:
            raise ValueError('The displayed example no longer matches its source. Request a fresh review.')
        self.store.review(session.actor,args['id'],args['approved'],args['preferred'],scope,expected_digest=args['source_digest'])
        row=next(r for r in self.store.experiences(session.actor,scope,limit=1000) if r['id']==args['id'])
        return self.result(ctx,'Experience review saved locally; no model was trained.',{'observed':row['status']==('approved' if args['approved'] else 'rejected')})

    def delete_experience(self,args,ctx):
        session=self.owner(ctx.session);scope=self.scope(ctx)
        if ctx.dry_run:return self.result(ctx,'Dry run: example retained.')
        self.store.delete_experience(session.actor,args['id'],scope)
        return self.result(ctx,'Local experience removed. Previously exported copies are separate files.',
            {'observed':not any(r['id']==args['id'] for r in self.store.experiences(session.actor,scope,limit=1000))})

    def saved_task(self,session):
        session=self.owner(session)
        if not self.c.memory_store.enabled:return ''
        row=next((r for r in self.c.memory_store.list(session.actor,owner_id=session.actor.user_id,
            project_id=self.c.active_project(session),include_sensitive=False) if r.memory_type=='task' and r.key=='task.latest'),None)
        return row.value if row else ''

    def task_checkpoint(self,args,ctx):
        session=self.owner(ctx.session);scope=self.scope(ctx)
        self.store.clean(args['summary'])
        if self.c.goal_dialogue.summary(session.session_id,scope)!=args['summary']:
            raise ValueError('The task context changed. Review a fresh checkpoint.')
        if ctx.dry_run:return self.result(ctx,'Dry run: task context was not saved.')
        record=self.c.memory_store.put(session.actor,owner_id=session.actor.user_id,memory_type='task',
            key='task.latest',value=args['summary'],source='Owner-approved task context; not executable authority',
            source_type='task_handoff',project_id=scope,owner_session_id=session.session_id,consented=True,confirmed=True)
        return self.result(ctx,'Task context saved locally. Restore it after restart; uncertain actions will not be replayed.',
            {'observed':record.value==args['summary']})

    def remember(self,args,ctx):
        session=self.owner(ctx.session);scope=self.scope(ctx)
        row=next((r for r in self.store.experiences(session.actor,scope,limit=1000) if r['id']==args['id']),None)
        if row is None or row['status']!='approved' or not row['preferred'] or row['preferred']!=args['value']:
            raise ValueError('Review and approve a corrected example before saving it as a memory.')
        self.store.clean(args['key']);self.store.clean(row['preferred'])
        if ctx.dry_run:return self.result(ctx,'Dry run: no new memory saved.')
        record=self.c.memory_store.put(session.actor,owner_id=session.actor.user_id,
            memory_type='interaction_preference',key=args['key'],value=row['preferred'],
            source='Owner-approved experience correction',source_type='correction',source_id=row['id'],
            project_id=scope,owner_session_id=session.session_id,consented=True,confirmed=True)
        actual=self.c.memory_store.get(session.actor,record.memory_id,project_id=scope)
        return self.result(ctx,'Saved this approved correction as a local memory. It can be edited or deleted in Memory.',
            {'observed':actual is not None and actual.value==row['preferred'],'memory_id':record.memory_id})

    def dataset(self,session):
        session=self.owner(session)
        data=self.store.dataset(session.actor,self.c.active_project(session))
        text=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in data)
        return text,hashlib.sha256(text.encode()).hexdigest(),len(data)

    def export(self,args,ctx):
        text,digest,count=self.dataset(ctx.session)
        if digest!=args['digest']:raise ValueError('Reviewed data changed. Request a fresh export preview.')
        if not count:raise ValueError('No approved preferred/rejected pairs are ready. Capture and review a correction first.')
        from asher.security.policy import DecisionKind
        for name in ('files.mkdir','files.write_text'):
            definition=self.c.registry.get(name)
            if definition is None or self.c.registry.policy.evaluate(definition.policy,ctx.session).kind is DecisionKind.DENY:
                raise PermissionError('Local export also requires the existing file-write permission.')
        from pathlib import Path
        parent=Path(args['path']).parent
        if not parent.is_dir():
            prepared=self.files.mkdir({'path':str(parent)},ctx)
            if not prepared.success:return prepared
        result=self.files.write_text({'path':args['path'],'content':text},ctx)
        if not result.success:return result
        if ctx.dry_run:return self.result(ctx,'Dry run: dataset was not written.')
        observed=self.files.verify_written_text({'path':args['path'],'content':text},ctx,result)
        return self.result(ctx,f'Exported {count} reviewed local pairs to {args["path"]}. Training is disabled.',
            {'observed':observed.grade is EvidenceGrade.CONFIRMED,'sha256':digest})

    def index(self,args,ctx):
        session=self.owner(ctx.session)
        if ctx.dry_run:return self.result(ctx,'Dry run: no memory was embedded.')
        count=self.c.memory_retriever.semantic.index(session.actor,self.scope(ctx),cancellation=ctx.cancellation)
        return self.result(ctx,f'Indexed {count} approved normal memories locally (maximum 100 per request).',
            {'observed':True,'indexed':count,'indexed_ids':list(self.c.memory_retriever.semantic.last_indexed)})

    def validate_steps(self,steps,session):
        if not 1<=len(steps)<=5:raise ValueError('A personal routine needs one to five supported steps.')
        clean=[]
        for step in steps:
            if step['tool'] not in SAFE_ROUTINE_TOOLS:raise ValueError('Routine contains an unsupported or consequential tool.')
            definition=self.c.registry.get(step['tool'])
            if definition is None:raise ValueError('Routine tool is unavailable.')
            validate_arguments(definition.input_schema,step['arguments'])
            if not self.c.registry.policy.evaluate(definition.policy,session).allowed:
                raise PermissionError('Routine step is not currently permitted.')
            self.store.clean(json.dumps(step),limit=6000)
            clean.append(step)
        return clean

    def save_routine(self,args,ctx):
        session=self.owner(ctx.session);scope=self.scope(ctx)
        steps=self.validate_steps(args['steps'],session)
        if ctx.dry_run:return self.result(ctx,'Dry run: routine not saved.')
        digest=self.store.save_routine(session.actor,args['name'],steps,scope)
        actual=next(r for r in self.store.routines(session.actor,scope) if r['name']==args['name'])
        return self.result(ctx,'Saved the local routine; it still requires approval before execution.',{'observed':actual['digest']==digest})

    def approve_routine(self,args,ctx):
        session=self.owner(ctx.session)
        row=next((r for r in self.store.routines(session.actor,self.scope(ctx)) if r['name']==args['name']),None)
        if row is None or row['digest']!=args['digest'] or json.loads(row['steps'])!=args['steps']:
            raise ValueError('Routine changed or was deleted; request a fresh preview.')
        self.validate_steps(json.loads(row['steps']),session)
        return self.result(ctx,'Routine scope approved; individual steps still require normal checks.',{'observed':True})

    def remove(self,args,ctx):
        session=self.owner(ctx.session);scope=self.scope(ctx)
        if ctx.dry_run:return self.result(ctx,'Dry run: item retained.')
        self.store.remove(session.actor,args['kind'],args['id'],scope)
        rows=self.store.routines(session.actor,scope) if args['kind']=='routine' else self.store.notifications(session.actor,scope)
        key='name' if args['kind']=='routine' else 'id'
        return self.result(ctx,'Local item removed.',{'observed':not any(r[key]==args['id'] for r in rows)})

    def notify(self,args,ctx):
        session=self.owner(ctx.session)
        due=datetime.fromisoformat(args['due'])
        if ctx.dry_run:return self.result(ctx,'Dry run: notification not scheduled.')
        identity=self.store.notification(session.actor,args['title'],due,daily=args['daily'],project=self.scope(ctx))
        return self.result(ctx,f'Local notification scheduled: {identity}. ASHER must be running and unlocked; it will not run tools.',
            {'observed':any(r['id']==identity for r in self.store.notifications(session.actor,self.scope(ctx))),'id':identity})

    def health(self,args,ctx):
        self.owner(ctx.session)
        from asher.brain.providers import OllamaProvider, _ensure_local_ollama_started
        from asher.voice.diagnostics import voice_readiness
        provider=OllamaProvider(self.c.config.ollama_url,self.c.config.ollama_model,timeout=3,offline=self.c.config.ollama_local)
        if not provider.offline:raise ValueError('Local health checks cannot probe a remote reasoning endpoint.')
        manifest=provider.discover()
        if args['repair'] and not ctx.dry_run and not manifest['reachable']:
            _ensure_local_ollama_started(provider.base_url)
            manifest=provider.discover()
        data={'ollama':manifest,'voice':voice_readiness(self.c.config),
              'training':'disabled','cloud':'configured, not connection-tested' if self.c.config.cloud_reasoning_configured else 'not configured'}
        import importlib.util
        from asher.personal.screen import MODEL
        data['semantic_model']=OllamaProvider('http://127.0.0.1:11434','embeddinggemma:latest',timeout=3,offline=True).discover()
        data['vision_model']=OllamaProvider('http://127.0.0.1:11434',MODEL,timeout=3,offline=True).discover()
        directory=self.c.config.runtime.models/'kokoro'
        data['neural_voice']={'package_present':importlib.util.find_spec('kokoro_onnx') is not None,
            'weights_present':all((directory/name).is_file() for name in ('kokoro-v1.0.onnx','voices-v1.0.bin')),
            'profile':self.c.config.voice_profile,'playback_test':'not performed by health inventory'}
        from asher.voice.bilingual_tts import BilingualSpeechProvider
        data['tamil_voice']=BilingualSpeechProvider(directory).readiness()
        return self.result(ctx,json.dumps(data,indent=2),{'observed':True})

    def capture(self,text,session,reply,source):
        try:
            session=self.owner(session);scope=self.c.active_project(session)
            from asher.brain.deterministic import normalize_command_prefix
            phrase=normalize_command_prefix(text).casefold().rstrip('.!?')
            if phrase in {'new conversation','clear conversation','forget this conversation'} and reply.provider=='local-policy':
                with self._privacy_lock:self._cloud_context.discard((session.session_id,scope))
                return
            if not reply.offline:self.mark_cloud(session);return
            if self._capture_overflow or (session.session_id,scope) in self._cloud_context:return
            if not self.c.memory_store.enabled or self.store.setting(session.actor,'journal',scope)!='on' or source!='explicit text':return
            if not reply.text or reply.provider in {'personal-local','local-safety','local-policy','local-context'} or str(reply.provider).startswith('preference-'):return
            results=[u.result for u in reply.updates if u.result is not None]
            if any(r.tool_name.startswith(('personal.','memory.','whatsapp.','reasoning.','web.','browser.')) for r in results):return
            if reply.confirmation_id:return
            observations=[{'tool':r.tool_name,'outcome':r.outcome.value,
                           'grade':r.verification.grade.value if r.verification else 'not_observed'} for r in results]
            self.store.capture(session.actor,session.session_id,current_request_id(),text,reply.text,observations,scope)
            self._capture_error=False
        except sqlite3.Error:
            self._capture_error=True
            return
        except (PermissionError,ValueError):
            # Never reflect private text or retain it in an error log.
            return

    @staticmethod
    def _step(name,args,label):return PlanStep(ToolCall('personal.'+name,args),label)

    def dialogue(self,text,session):
        """Answer local facts before reasoning; saved profile ACLs still apply."""
        from .dialogue import phrase,stated_name,NAME_QUESTIONS,PROJECT_QUESTIONS
        scope=self.c.active_project(session);query=phrase(text);name=stated_name(text)
        if name is not None:
            name=self.store.clean(name,limit=80)
            self.c.working_memory.remember_name(session.session_id,name,project_id=scope)
            return f"Nice to meet you, {name}. I'll use that name in this conversation. To review saving it locally for future sessions, say 'call me {name}'."
        if query not in NAME_QUESTIONS and re.match(r'(?:(?:no|actually)[, ]+)?(?:my name is\b|என் பெயர்|எனது பெயர்)',text,re.I):
            return 'Please give just your name in that statement. Put other requests in a separate message; no name was saved or other action executed.'
        if query in NAME_QUESTIONS:
            name=self.c.working_memory.stated_name(session.session_id,project_id=scope)
            if name:return f'You told me your name is {name}.'
            try:records=self.profiles(session)
            except PermissionError:records=[]
            name=next((r.value for r in records if r.key=='profile.name'),'')
            if name:return f'Your saved name is {name}.'
            return "I don't have a name for this conversation yet. Tell me 'my name is ...', or use 'call me ...' to review saving it locally."
        if query in PROJECT_QUESTIONS:
            lines=[]
            if scope:lines.append('Selected project memory scope: '+scope+'.')
            summary=self.c.goal_dialogue.project_summary(session.session_id,scope)
            if summary:lines.append(summary)
            try:
                owner=self.owner(session)
            except PermissionError:owner=None
            if owner is not None:
                record=self.c.goal_dialogue.store.get(owner.actor.user_id,scope or 'default')
                if record:lines.append('Saved project workspace: '+record['workspace']+'. This is a saved record, not a live editor observation.')
            if lines:return '\n'.join(lines)
            source=('ASHER application folder: '+str(Path(__file__).resolve().parents[2])+'.\n') if owner is not None else ''
            return source+'No active project is recorded in this conversation. Tell me which project folder you mean; I have not inspected your editor windows.'
        return None

    def plan(self,text,session):
        """Explicit commands only. Private syntax errors never fall through to cloud."""
        phrase=text.casefold().strip().rstrip('.!?')
        nickname=re.fullmatch(r'(?:call me|remember(?: that)? my name is|save my name as) (.+)',text,re.I)
        style=re.fullmatch(r'i prefer (short|concise|detailed|direct|warm|balanced) answers',phrase)
        if nickname or style:
            args={'field':'name' if nickname else 'response_style','value':nickname[1] if nickname else ('concise' if style[1]=='short' else style[1]),'delete':False}
            self.validate_profile(args)
            return ProposedPlan(text,(self._step('profile',args,'Review this personal preference'),),provider='personal-local')
        if phrase in {'remember my current task','save my current task context'}:
            active=self.owner(session);summary=self.c.goal_dialogue.summary(active.session_id,self.c.active_project(active))
            if not summary:raise ValueError('There is no task context to save.')
            return ProposedPlan(text,(self._step('task_checkpoint',{'summary':summary},'Review the exact local task notes'),),provider='personal-local')
        screen=re.fullmatch(r'look at window (\d+):\s*(.+)',text,re.I|re.S)
        if screen:
            self.owner(session)
            from .screen import identity
            args={**identity(int(screen[1])),'question':screen[2]}
            return ProposedPlan(text,(self._step('screen',args,'Review the selected window and local-only analysis'),),provider='personal-local')
        remember=re.fullmatch(r'remember learning ([a-f0-9]{32}) as (.+)',text,re.I|re.S)
        if remember:
            active=self.owner(session)
            row=next((r for r in self.store.experiences(active.actor,self.c.active_project(active),limit=1000) if r['id']==remember[1]),None)
            if row is None or row['status']!='approved' or not row['preferred']:raise ValueError('Review an approved correction first.')
            return ProposedPlan(text,(self._step('remember',{'id':remember[1],'key':remember[2],'value':row['preferred']},'Review memory derived from a corrected example'),),provider='personal-local')
        views={'show my profile':'profile','review my learning':'learning','show my learning':'learning',
               'list my routines':'routines','list my reminders':'notifications'}
        if phrase in views:return ProposedPlan(text,(self._step('view',{'section':views[phrase]},'Read local personal data'),),provider='personal-local')
        match=re.fullmatch(r'(experience learning|semantic memory) (on|off)',phrase)
        if match:
            args={'feature':'journal' if match[1]=='experience learning' else 'semantic'}
            name='disable' if match[2]=='off' else 'configure'
            if name=='configure':args['enabled']=True
            return ProposedPlan(text,(self._step(name,args,'Review local data capture setting'),),provider='personal-local')
        match=re.fullmatch(r'set my profile (name|response_style|language|default_project|pronunciation) to (.+)',text,re.I|re.S)
        if match:args={'field':match[1].casefold(),'value':match[2],'delete':False};name='profile'
        else:
            match=re.fullmatch(r'delete my profile (name|response_style|language|default_project|pronunciation)',phrase)
            if match:args={'field':match[1],'value':'','delete':True};name='profile'
            elif phrase=='index my memories':args={};name='index'
            elif phrase in {'check asher health','repair local runtime'}:args={'repair':phrase=='repair local runtime'};name='health'
            elif phrase=='export learning dataset':
                _,digest,_=self.dataset(session)
                path=self.c.config.runtime.root/'exports'/('learning-'+digest[:12]+'.jsonl')
                args={'digest':digest,'path':str(path)};name='export'
            else:
                match=re.fullmatch(r'(approve|reject|delete) learning ([a-f0-9]{32})',phrase)
                correction=re.fullmatch(r'correct learning ([a-f0-9]{32}):\s*(.+)',text,re.I|re.S)
                if correction:args={'id':correction[1],'approved':True,'preferred':correction[2]};name='review'
                elif match:
                    name='delete_experience' if match[1]=='delete' else 'review'
                    args={'id':match[2]} if name=='delete_experience' else {'id':match[2],'approved':match[1]=='approve','preferred':''}
                else:return self._routine_or_notification(text,session)
        if name=='profile':self.validate_profile(args)
        if name=='review':
            active=self.owner(session)
            row=next((r for r in self.store.experiences(active.actor,self.c.active_project(active),limit=1000) if r['id']==args['id']),None)
            if row is None:raise ValueError('Experience is missing, expired or belongs to another project.')
            args.update(source_digest=self.store.review_digest(row),source={k:row[k] for k in ('prompt','response','observations','status','preferred')})
        return ProposedPlan(text,(self._step(name,args,'Review local personal action'),),provider='personal-local')

    def _routine_or_notification(self,text,session):
        save=re.fullmatch(r'save routine ([a-z][a-z0-9_-]{0,39}):\s*(.+)',text,re.I|re.S)
        run=re.fullmatch(r'run (?:my )?routine ([a-z][a-z0-9_-]{0,39})',text,re.I)
        remove=re.fullmatch(r'delete (routine|reminder) ([a-z0-9_-]{1,40})',text,re.I)
        reminder=re.fullmatch(r'remind me at (\S+) to (.+)',text,re.I|re.S)
        daily=re.fullmatch(r'daily briefing at (\d{2}:\d{2})',text,re.I)
        if save:
            self.owner(session);steps=[]
            for command in save[2].split(';'):
                plan=self.c.planner.deterministic.plan(command.strip())
                if plan is None or not plan.steps:raise ValueError('Each routine action must be a supported local command.')
                steps.extend({'tool':s.call.tool_name,'arguments':dict(s.call.arguments),'description':s.description} for s in plan.steps)
            self.validate_steps(steps,session)
            return ProposedPlan(text,(self._step('save_routine',{'name':save[1].casefold(),'steps':steps},'Review complete routine'),),provider='personal-local')
        if run:
            session=self.owner(session)
            row=next((r for r in self.store.routines(session.actor,self.c.active_project(session)) if r['name']==run[1].casefold()),None)
            if row is None:raise ValueError('No approved routine with that name exists in this project.')
            steps=self.validate_steps(json.loads(row['steps']),session)
            args={'name':row['name'],'digest':row['digest'],'steps':steps}
            label='Review routine: '+json.dumps(steps,ensure_ascii=False)
            first=self._step('approve_routine',args,label)
            # Put the complete snapshot in the confirmation, not just a friendly label.
            return ProposedPlan(text,(first,)+tuple(PlanStep(ToolCall(s['tool'],s['arguments']),s['description']) for s in steps),provider='personal-local')
        if remove:return ProposedPlan(text,(self._step('remove',{'kind':'routine' if remove[1].casefold()=='routine' else 'notification','id':remove[2]},'Review removal'),),provider='personal-local')
        if reminder or daily:
            now=datetime.now(UTC)
            raw=reminder[1] if reminder else daily[1]
            if re.fullmatch(r'\d{2}:\d{2}',raw):
                hour,minute=map(int,raw.split(':'))
                due=now.astimezone().replace(hour=hour,minute=minute,second=0,microsecond=0)
                if due<=now:due+=timedelta(days=1)
            else:due=datetime.fromisoformat(raw)
            args={'title':reminder[2] if reminder else 'ASHER daily briefing','due':due.isoformat(),'daily':bool(daily)}
            return ProposedPlan(text,(self._step('notify',args,'Review notification schedule'),),provider='personal-local')
        prefixes=('set my profile','delete my profile','experience learning','semantic memory','approve learning','reject learning',
                  'delete learning','correct learning','remember learning','save routine','run routine','run my routine','remind me at','daily briefing at','export learning','look at window')
        if text.casefold().startswith(prefixes):raise ValueError('Invalid personal command. Open Memory > Personal learning for supported controls.')
        return None
