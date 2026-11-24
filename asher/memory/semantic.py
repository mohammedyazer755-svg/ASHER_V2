"""Optional on-device embeddings. ACL/expiry filtering remains in MemoryStore."""
from __future__ import annotations
import hashlib
import json
import math
import urllib.request

from asher.core.requests import check_request
from asher.types import Role


class SemanticIndex:
    model='embeddinggemma:latest'

    def __init__(self, store, *, embedder=None):
        self.store=store
        self._native=embedder is None
        self.embedder=embedder or self._local_embed
        self.last_indexed=()

    @staticmethod
    def fingerprint(record):
        return hashlib.sha256(json.dumps([record.owner_id,record.project_id,record.key,record.value,
            record.updated_at.isoformat()],ensure_ascii=True).encode()).hexdigest()

    def _local_embed(self, texts, *, timeout=8):
        from asher.brain.providers import OllamaProvider, _urlopen
        from asher.core.requests import close_on_cancel
        # Deliberately fixed loopback: private memory cannot use a configured remote endpoint.
        provider=OllamaProvider('http://127.0.0.1:11434',self.model,timeout=8,offline=True)
        manifest=provider.discover()
        if not manifest.get('local_weights'):raise ValueError('Install the local embeddinggemma model before indexing.')
        check_request()
        request=urllib.request.Request(provider.base_url+'/api/embed',data=json.dumps(
            {'model':self.model,'input':texts,'truncate':False,'keep_alive':'1m',
             'options':{'num_gpu':0,'num_thread':2}}).encode(),headers={'Content-Type':'application/json'})
        with _urlopen(request,timeout=timeout) as response:
            unlink=close_on_cancel(response)
            try:raw=response.read(1048577)
            finally:unlink()
        if len(raw)>1048576:raise ValueError('Embedding response exceeded budget.')
        values=json.loads(raw).get('embeddings')
        if not isinstance(values,list) or len(values)!=len(texts):raise ValueError('Invalid embedding response.')
        for vector in values:
            if (not isinstance(vector,list) or not 8<=len(vector)<=4096
                    or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in vector)):
                raise ValueError('Invalid embedding vector.')
        check_request()
        return values

    def enabled(self, actor, project):
        if actor.role is not Role.OWNER or not self.store.enabled:return False
        from asher.personal.store import PersonalStore
        return PersonalStore(self.store.database).setting(actor,'semantic',project)=='on'

    def index(self, actor, project='', *, cancellation=None):
        if not self.enabled(actor,project):raise PermissionError('Enable local semantic memory first.')
        self.last_indexed=()
        candidates=self.store.list(actor,owner_id=actor.user_id,project_id=project,include_sensitive=False,limit=1000)
        records=[]
        with self.store.database.connect() as db:
            for record in candidates:
                row=db.execute('SELECT fingerprint,model FROM memory_embeddings WHERE memory_id=?',(record.memory_id,)).fetchone()
                if row and row['fingerprint']==self.fingerprint(record) and row['model']==self.model:continue
                records.append(record)
                if len(records)>=100:break
        indexed=0;identities=[]
        for offset in range(0,len(records),8):
            if cancellation:cancellation.raise_if_cancelled()
            batch=records[offset:offset+8]
            texts=[f'{r.key}: {r.value}'[:1800] for r in batch]
            # Explicit indexing may cold-load weights; interactive recall stays bounded at 8 s.
            vectors=self._local_embed(texts,timeout=30) if self._native else self.embedder(texts)
            if len(vectors)!=len(batch):raise ValueError('Invalid embedding batch.')
            if cancellation:cancellation.raise_if_cancelled()
            with self.store.database.transaction() as c:
                for record,vector in zip(batch,vectors):
                    current=self.store.get(actor,record.memory_id,project_id=project)
                    if current is None or self.fingerprint(current)!=self.fingerprint(record):continue
                    c.execute('INSERT OR REPLACE INTO memory_embeddings VALUES(?,?,?,?)',
                        (record.memory_id,self.fingerprint(record),self.model,json.dumps(vector)))
                    indexed+=1
                    identities.append(record.memory_id)
        self.last_indexed=tuple(identities)
        return indexed

    def scores(self, actor, query, records, project=''):
        if not self.enabled(actor,project):return {}
        cached=[]
        with self.store.database.connect() as c:
            for record in records:
                row=c.execute('SELECT * FROM memory_embeddings WHERE memory_id=? AND model=?',
                    (record.memory_id,self.model)).fetchone()
                if row and row['fingerprint']==self.fingerprint(record):cached.append((record.memory_id,json.loads(row['vector'])))
        if not cached:return {}
        try:
            vector=self.embedder([query[:1200]])[0]
            norm=math.sqrt(sum(v*v for v in vector))
            result={}
            for identity,target in cached:
                denominator=norm*math.sqrt(sum(v*v for v in target))
                if not denominator or len(vector)!=len(target):continue
                cosine=sum(a*b for a,b in zip(vector,target))/denominator
                if cosine>=0.45:result[identity]=min(1.,cosine)
            return result
        except Exception as error:
            from asher.core.cancellation import CancelledError
            if isinstance(error,CancelledError):raise
            # Model unavailable: preserve keyword recall; never fall back to cloud.
            return {}
