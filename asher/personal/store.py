"""Bounded owner/project experience, routine and notification records in ASHER's DB."""
from __future__ import annotations
from datetime import datetime, UTC, timedelta
import hashlib
import json
from uuid import uuid4

from asher.memory.store import project_scope
from asher.preferences.store import PreferenceStore
from asher.types import Role


def install_schema(c):
    c.execute('''CREATE TABLE IF NOT EXISTS personal_experiences (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, project TEXT NOT NULL, session TEXT NOT NULL,
        request TEXT NOT NULL, prompt TEXT NOT NULL, response TEXT NOT NULL, observations TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected')), preferred TEXT NOT NULL DEFAULT '',
        created TEXT NOT NULL, expires TEXT NOT NULL, UNIQUE(owner,project,request))''')
    c.execute('''CREATE TABLE IF NOT EXISTS personal_routines (
        owner TEXT NOT NULL, project TEXT NOT NULL, name TEXT NOT NULL, steps TEXT NOT NULL,
        digest TEXT NOT NULL, updated TEXT NOT NULL, PRIMARY KEY(owner,project,name))''')
    c.execute('''CREATE TABLE IF NOT EXISTS personal_notifications (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, project TEXT NOT NULL, title TEXT NOT NULL,
        due TEXT NOT NULL, daily INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1)''')
    c.execute('''CREATE TABLE IF NOT EXISTS memory_embeddings (
        memory_id TEXT PRIMARY KEY REFERENCES memory_records(memory_id) ON DELETE CASCADE,
        fingerprint TEXT NOT NULL, model TEXT NOT NULL, vector TEXT NOT NULL)''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS invalidate_memory_embedding AFTER UPDATE ON memory_records
        BEGIN DELETE FROM memory_embeddings WHERE memory_id=NEW.memory_id; END''')


class PersonalStore:
    def __init__(self, database, *, clock=None):
        self.database=database
        self.clock=clock or (lambda:datetime.now(UTC))

    @staticmethod
    def owner(actor):
        if actor.role is not Role.OWNER:
            raise PermissionError('Open the authenticated owner workspace for personal learning.')
        return actor.user_id

    @staticmethod
    def clean(text, *, limit=4000):
        value=PreferenceStore._clean_text(text,field='Personal data')
        if len(value)>limit:
            raise ValueError('Personal data exceeds its storage budget.')
        return value

    def setting(self, actor, name, project=''):
        owner=self.owner(actor)
        key=f'personal.{name}.{owner}.{project_scope(project)}'
        with self.database.connect() as c:
            row=c.execute('SELECT setting_value FROM app_settings WHERE setting_key=?',(key,)).fetchone()
        return row[0] if row else 'off'

    def configure(self, actor, name, enabled, project=''):
        if name not in {'journal','semantic'} or not isinstance(enabled,bool):
            raise ValueError('Unknown personal setting.')
        key=f'personal.{name}.{self.owner(actor)}.{project_scope(project)}'
        with self.database.transaction() as c:
            c.execute('INSERT INTO app_settings VALUES(?,?,?) ON CONFLICT(setting_key) DO UPDATE SET '
                      'setting_value=excluded.setting_value,updated_at=excluded.updated_at',
                      (key,'on' if enabled else 'off',self.clock().isoformat()))

    def capture(self, actor, session, request, prompt, response, observations, project=''):
        owner=self.owner(actor); project=project_scope(project)
        if self.setting(actor,'journal',project)!='on':return None
        prompt=self.clean(prompt);response=self.clean(response)
        # Only controlled observation fields enter the journal, never raw tool evidence/arguments.
        allowed={'tool','outcome','grade'}
        if not isinstance(observations,list) or len(observations)>8 or any(set(x)!=allowed for x in observations):
            raise ValueError('Invalid experience observations.')
        encoded=json.dumps(observations,sort_keys=True)
        if len(encoded)>2000:raise ValueError('Observation budget exceeded.')
        now=self.clock();identity=uuid4().hex
        with self.database.transaction() as c:
            c.execute('DELETE FROM personal_experiences WHERE owner=? AND expires<=?',(owner,now.isoformat()))
            count,size=c.execute('SELECT COUNT(*),COALESCE(SUM(length(CAST(prompt AS BLOB))+length(CAST(response AS BLOB))+'
                'length(CAST(preferred AS BLOB))),0) FROM personal_experiences WHERE owner=?',(owner,)).fetchone()
            if count>=1000 or size+len((prompt+response).encode())>4*1024*1024:
                raise ValueError('Experience budget reached; review/delete old examples.')
            c.execute('INSERT OR IGNORE INTO personal_experiences VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                (identity,owner,project,session,request,prompt,response,encoded,'pending','',now.isoformat(),
                 (now+timedelta(days=30)).isoformat()))
        return identity

    def experiences(self, actor, project='', *, limit=100):
        with self.database.connect() as c:
            rows=c.execute('SELECT * FROM personal_experiences WHERE owner=? AND project=? AND expires>? '
                'ORDER BY created DESC LIMIT ?', (self.owner(actor),project_scope(project),self.clock().isoformat(),max(1,min(1000,limit)))).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def review_digest(row):
        return hashlib.sha256(json.dumps([row[k] for k in ('id','owner','project','prompt','response','observations','status','preferred')],
            ensure_ascii=True).encode()).hexdigest()

    def review(self, actor, identity, approved, preferred='', project='', *, expected_digest=None):
        owner=self.owner(actor);project=project_scope(project)
        preferred=self.clean(preferred) if preferred else ''
        with self.database.transaction() as c:
            row=c.execute('SELECT * FROM personal_experiences WHERE id=? AND owner=? AND project=? AND expires>?',
                (identity,owner,project,self.clock().isoformat())).fetchone()
            if row is None:raise ValueError('Experience is missing, expired or belongs to another project.')
            if expected_digest is not None and self.review_digest(row)!=expected_digest:
                raise ValueError('This example changed after preview; review it again.')
            if preferred and preferred==row['response']:raise ValueError('The preferred answer must differ from the rejected answer.')
            size=c.execute('SELECT COALESCE(SUM(length(CAST(preferred AS BLOB))),0) FROM personal_experiences WHERE owner=?',(owner,)).fetchone()[0]
            if size+len(preferred.encode())>1024*1024:raise ValueError('Correction budget exceeded.')
            c.execute('UPDATE personal_experiences SET status=?,preferred=? WHERE id=?',
                ('approved' if approved else 'rejected',preferred,identity))

    def delete_experience(self, actor, identity, project=''):
        with self.database.transaction() as c:
            result=c.execute('DELETE FROM personal_experiences WHERE id=? AND owner=? AND project=?',
                (identity,self.owner(actor),project_scope(project))).rowcount
        self.checkpoint()
        return bool(result)

    def checkpoint(self):
        with self.database.connect() as c:c.execute('PRAGMA wal_checkpoint(TRUNCATE)')

    def purge_expired(self,actor):
        with self.database.transaction() as c:
            count=c.execute('DELETE FROM personal_experiences WHERE owner=? AND expires<=?',
                            (self.owner(actor),self.clock().isoformat())).rowcount
        if count:self.checkpoint()
        return count

    def dataset(self, actor, project=''):
        """Only explicit preferred/rejected pairs, no invented training labels."""
        rows=[]
        for row in self.experiences(actor,project,limit=1000):
            if row['status']!='approved' or not row['preferred']:continue
            # Tool/security outcomes are not language-model policy training targets.
            if json.loads(row['observations']):continue
            self.clean(row['prompt']);self.clean(row['response']);self.clean(row['preferred'])
            digest=hashlib.sha256(row['prompt'].encode()).hexdigest()
            rows.append({'prompt':row['prompt'],'chosen':row['preferred'],'rejected':row['response'],
                         'source_id':row['id'],'split':'validation' if int(digest[:8],16)%5==0 else 'train'})
        # Group equivalent prompts in the same split and remove duplicate pairs.
        unique={json.dumps([r['prompt'],r['chosen'],r['rejected']]):r for r in rows}
        return list(unique.values())

    def save_routine(self, actor, name, steps, project=''):
        import re
        if not re.fullmatch(r'[a-z][a-z0-9_-]{0,39}',name):raise ValueError('Use a short routine name with letters, digits or underscores.')
        payload=json.dumps(steps,sort_keys=True,separators=(',',':'))
        if len(payload)>12000:raise ValueError('Routine budget exceeded.')
        digest=hashlib.sha256(payload.encode()).hexdigest()
        with self.database.transaction() as c:
            count=c.execute('SELECT COUNT(*) FROM personal_routines WHERE owner=?',(self.owner(actor),)).fetchone()[0]
            existing=c.execute('SELECT 1 FROM personal_routines WHERE owner=? AND project=? AND name=?',
                (actor.user_id,project_scope(project),name)).fetchone()
            if count>=50 and not existing:raise ValueError('Routine budget reached.')
            c.execute('INSERT INTO personal_routines VALUES(?,?,?,?,?,?) ON CONFLICT(owner,project,name) DO UPDATE SET '
                'steps=excluded.steps,digest=excluded.digest,updated=excluded.updated',
                (actor.user_id,project_scope(project),name,payload,digest,self.clock().isoformat()))
        return digest

    def routines(self, actor, project=''):
        with self.database.connect() as c:return [dict(r) for r in c.execute(
            'SELECT * FROM personal_routines WHERE owner=? AND project=? ORDER BY name',
            (self.owner(actor),project_scope(project)))]

    def notification(self, actor, title, due, *, daily=False, project=''):
        title=self.clean(title,limit=300)
        if due.tzinfo is None or due<=self.clock():raise ValueError('Choose a future time with a UTC offset.')
        identity=uuid4().hex
        with self.database.transaction() as c:
            c.execute('DELETE FROM personal_notifications WHERE owner=? AND enabled=0',(self.owner(actor),))
            if c.execute('SELECT COUNT(*) FROM personal_notifications WHERE owner=? AND enabled=1',(self.owner(actor),)).fetchone()[0]>=50:
                raise ValueError('Notification budget reached.')
            c.execute('INSERT INTO personal_notifications VALUES(?,?,?,?,?,?,1)',
                (identity,actor.user_id,project_scope(project),title,due.astimezone(UTC).isoformat(),int(daily)))
        return identity

    def notifications(self, actor, project=''):
        with self.database.connect() as c:return [dict(r) for r in c.execute(
            'SELECT * FROM personal_notifications WHERE owner=? AND project=? AND enabled=1 ORDER BY due',
            (self.owner(actor),project_scope(project)))]

    def due(self, actor, project=''):
        now=self.clock();result=[]
        with self.database.transaction() as c:
            rows=c.execute('SELECT * FROM personal_notifications WHERE owner=? AND project=? AND enabled=1 AND due<=? LIMIT 10',
                (self.owner(actor),project_scope(project),now.isoformat())).fetchall()
            for row in rows:
                due=datetime.fromisoformat(row['due'])
                if now-due<=timedelta(days=1):result.append(dict(row))
                if row['daily']:
                    next_due=due+timedelta(days=max(1,(now-due).days+1))
                    c.execute('UPDATE personal_notifications SET due=? WHERE id=?',(next_due.isoformat(),row['id']))
                else:c.execute('UPDATE personal_notifications SET enabled=0 WHERE id=?',(row['id'],))
        return result

    def remove(self, actor, kind, name, project=''):
        if kind not in {'routine','notification'}:raise ValueError('Unknown item type.')
        table,key=('personal_routines','name') if kind=='routine' else ('personal_notifications','id')
        with self.database.transaction() as c:
            return bool(c.execute(f'DELETE FROM {table} WHERE owner=? AND project=? AND {key}=?',
                (self.owner(actor),project_scope(project),name)).rowcount)
