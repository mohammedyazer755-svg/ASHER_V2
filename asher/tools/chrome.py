"""Existing local Chrome profiles. No cookies, login, CDP or account creation."""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from asher.security.policy import ToolPolicy
from asher.tools.registry import ToolDefinition,successful_result
from asher.tools.windows import visible_windows,window_process_id,process_image
from asher.types import AuthMethod,Role,RiskLevel,Evidence,EvidenceGrade,VerificationResult,ToolResult,utc_now


class ChromeProfileError(ValueError):
    def __init__(self,message,code='unsupported'):
        super().__init__(message);self.code=code


@dataclass(frozen=True)
class ChromeProfile:
    directory:str
    name:str
    account:str=''


def _key(value):return ' '.join(value.strip().casefold().split())


class ChromeProfiles:
    def __init__(self,root=None):
        self.root=Path(root) if root is not None else Path(os.environ.get('LOCALAPPDATA',''))/'Google/Chrome/User Data'

    def _safe(self,path):
        if not self.root.is_absolute():raise ChromeProfileError('The standard Chrome profile location is unavailable.')
        raw=Path(os.path.abspath(path))
        if not raw.is_relative_to(Path(os.path.abspath(self.root))):raise ChromeProfileError('Profile path is outside Chrome user data.')
        for part in (raw,*raw.parents):
            try:info=part.lstat()
            except FileNotFoundError:continue
            if part.is_symlink() or getattr(info,'st_file_attributes',0)&0x400:
                raise ChromeProfileError('Linked or redirected Chrome profile paths are unsupported.')
        if raw.is_file() and raw.stat().st_nlink!=1:raise ChromeProfileError('Linked profile metadata is unsupported.')
        return raw

    def list(self):
        state=self._safe(self.root/'Local State')
        try:
            with state.open('rb') as stream:raw=stream.read(4*1024*1024+1)
            if len(raw)>4*1024*1024:raise ChromeProfileError('Chrome profile metadata exceeds its read budget.')
            data=json.loads(raw)
            info=data.get('profile',{}).get('info_cache',{})
            if not isinstance(info,dict) or len(info)>64:raise ChromeProfileError('Chrome profile metadata is unsupported.')
            profiles=[]
            for directory,entry in info.items():
                if not re.fullmatch(r'Default|Profile [1-9][0-9]{0,4}',directory) or not isinstance(entry,dict):continue
                if entry.get('is_omitted_from_profile_list') or entry.get('is_ephemeral'):continue
                if not self._safe(self.root/directory).is_dir():continue
                name=entry.get('name',directory);account=entry.get('user_name','')
                if not isinstance(name,str) or not isinstance(account,str) or not 1<=len(name)<=160 or len(account)>254:continue
                if any(ord(c)<32 for c in name+account):continue
                profiles.append(ChromeProfile(directory,name,account))
            return tuple(sorted(profiles,key=lambda p:(p.directory!='Default',p.directory)))
        except (OSError,json.JSONDecodeError,TypeError,AttributeError) as error:
            raise ChromeProfileError('Chrome profiles could not be read locally. Open Chrome and check its existing profiles.') from error

    def resolve(self,query):
        key=_key(query)
        profiles=self.list()
        matches=[p for p in profiles if key in {_key(p.directory),_key(p.name),_key(p.account)}- {''}]
        if not matches:
            raise ChromeProfileError('That existing Chrome profile was not found. Ask to choose a Chrome profile; no profile was opened.','target_not_found')
        if len(matches)>1:
            raise ChromeProfileError('Several Chrome profiles match that choice. Choose an exact listed profile directory; no profile was opened.','ambiguous_target')
        return matches[0]


def chrome_executable():
    candidates=[]
    if os.name=='nt':
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive,r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe') as key:
                    value=winreg.QueryValue(key,None)
                    if isinstance(value,str):candidates.append(Path(value.strip('"')))
            except OSError:pass
    for name in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA'):
        if os.environ.get(name):candidates.append(Path(os.environ[name])/'Google/Chrome/Application/chrome.exe')
    for candidate in candidates:
        if candidate.is_absolute() and candidate.name.casefold()=='chrome.exe' and candidate.is_file():return candidate.resolve()
    raise ChromeProfileError('The Chrome executable was not found in supported installation locations.')


def _native_avatar_matches(handle,name,expected_executable):
    """Read a native toolbar avatar only; never search page content or click."""
    try:
        pid=window_process_id(handle)
        image=process_image(pid)
        if not image or Path(image).resolve()!=Path(expected_executable).resolve():return False
        from pywinauto import Desktop
        window=Desktop(backend='uia').window(handle=handle)
        for toolbar in window.descendants(control_type='ToolBar',depth=6)[:12]:
            if toolbar.element_info.class_name!='ToolbarView':continue
            node=toolbar;native=False
            for _ in range(8):
                if node.element_info.control_type=='Document':break
                if node.element_info.control_type=='Window' and node.handle==handle:native=True;break
                node=node.parent()
            if not native:continue
            for button in toolbar.children(control_type='Button')[:64]:
                if button.element_info.class_name!='AvatarToolbarButton':continue
                label=button.window_text()
                if (_key(label) in {_key(name),'profile: '+_key(name),'your profile, '+_key(name)}
                        and window_process_id(handle)==pid and process_image(pid)==image):return True
        return False
    except Exception:return False


def observe_profile_avatar(handle,name,cancellation,expected_executable):
    """An owned 3-second worker bounds UIA hangs and strips cloud credentials."""
    environment={k:os.environ[k] for k in ('SYSTEMROOT','WINDIR','PATH','TEMP','TMP','LOCALAPPDATA','APPDATA','USERPROFILE') if k in os.environ}
    environment.update(PYTHONPATH=str(Path(__file__).resolve().parents[2]),PYTHONUTF8='1')
    process=subprocess.Popen([sys.executable,'-B','-m','asher.tools.chrome_profile_worker'],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=environment,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    payload=json.dumps({'handle':handle,'name':name,'executable':expected_executable},ensure_ascii=True).encode();deadline=time.monotonic()+3
    try:
        while time.monotonic()<deadline:
            cancellation.raise_if_cancelled()
            try:
                output,_=process.communicate(input=payload,timeout=.05)
                return process.returncode==0 and len(output)<1024 and json.loads(output).get('observed') is True
            except subprocess.TimeoutExpired:payload=None
        return False
    finally:
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=.5)
            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=.5)


class ChromeTools:
    def __init__(self,profiles=None,*,executable=None,launcher=None,windows=None,avatar_observer=None):
        self.profiles=profiles or ChromeProfiles()
        self.executable=executable or chrome_executable
        self.launcher=launcher or subprocess.Popen
        self.windows=windows or visible_windows
        self.avatar=avatar_observer

    @staticmethod
    def _owner(context):
        if context.session.actor.role is not Role.OWNER or context.session.auth_method not in {AuthMethod.LOCAL_UI,AuthMethod.DEVICE_CREDENTIAL}:
            raise PermissionError('Chrome profile selection is unavailable in shared microphone mode; review it in the local owner workspace.')

    def definitions(self):
        return (
            ToolDefinition('app.chrome_profiles','List existing Chrome profile labels locally; never reads cookies or passwords.',
                {'type':'object','properties':{},'required':[],'additionalProperties':False},
                ToolPolicy('open_app',RiskLevel.HARMLESS_LOCAL),10,self.list_profiles,
                lambda a:('Chrome profiles','Read existing local Chrome profile labels',{}),
                verifier=self.verify_profiles,idempotent=True,
                expected_postcondition='Existing local Chrome profile labels match a second metadata read.',
                verification_method='chrome.profile_metadata',model_visible=False),
            ToolDefinition('app.open_chrome_profile','Open one explicitly chosen existing Chrome profile in a blank window.',
                {'type':'object','properties':{'profile':{'type':'string','minLength':1,'maxLength':254},
                    'expected_identity':{'type':'string','pattern':'^[a-f0-9]{64}$'}},'required':['profile'],'additionalProperties':False},
                ToolPolicy('open_app',RiskLevel.HARMLESS_LOCAL),15,self.open_profile,
                lambda a:(a['profile'],'Open this existing Chrome profile in a blank window',dict(a)),
                verifier=self.verify_profile_window,
                expected_postcondition='A new Chrome window independently identifies the selected existing profile.',
                verification_method='chrome.native_profile_avatar',model_visible=False),
        )

    @staticmethod
    def _identity(profile):
        return hashlib.sha256(json.dumps([profile.directory,profile.name,profile.account],ensure_ascii=True).encode()).hexdigest()

    @classmethod
    def _snapshot(cls,profiles):
        return [{'directory':p.directory,'name':p.name,'identity':cls._identity(p)} for p in profiles]

    @staticmethod
    def _failure(context,code,message):
        now=utc_now()
        return ToolResult(context.metadata['call_id'],context.metadata['tool_name'],False,'failed',message,
            error_code=code,started_at=now,completed_at=now)

    def _handled(self,handler,args,context):
        try:self._owner(context)
        except PermissionError:
            return self._failure(context,'owner_required','Chrome profile selection is unavailable in shared microphone mode; review it in the local owner workspace.')
        try:return handler(args,context)
        except ChromeProfileError as error:return self._failure(context,error.code,str(error))
        except OSError:
            return self._failure(context,'local_browser_unavailable','The Chrome profile request could not complete locally. If a window opened, check it before trying again.')

    def list_profiles(self,args,context):
        return self._handled(self._list_profiles,args,context)

    def _list_profiles(self,args,context):
        self._owner(context);context.cancellation.raise_if_cancelled()
        if context.dry_run:return successful_result(context.metadata['call_id'],context.metadata['tool_name'],
            'Dry run: no private Chrome profile labels were read.',
            (Evidence('dry_run','Profile enumeration was skipped'),),dry_run=True)
        rows=self._snapshot(self.profiles.list())
        text='Choose an existing Chrome profile:\n'+'\n'.join(f"{i+1}. {p['name']} ({p['directory']})" for i,p in enumerate(rows)) if rows else 'No existing Chrome profiles were found.'
        return successful_result(context.metadata['call_id'],context.metadata['tool_name'],text,
            (Evidence('chrome_profiles','Existing display labels; no history, cookies or credentials inspected',{'profiles':rows}),))

    def verify_profiles(self,args,context,result):
        self._owner(context);context.cancellation.raise_if_cancelled()
        expected=next((e.data.get('profiles') for e in result.evidence if e.kind=='chrome_profiles'),None)
        actual=self._snapshot(self.profiles.list())
        same=expected is not None and expected==actual
        return VerificationResult(EvidenceGrade.CONFIRMED if same else EvidenceGrade.NOT_OBSERVED,
            'Existing local Chrome profile labels match a second metadata read.','chrome.profile_metadata',
            (Evidence('chrome_profile_readback','Profile labels independently reread',
                {'count':len(actual),'sha256':hashlib.sha256(json.dumps(actual,sort_keys=True).encode()).hexdigest()},source='chrome.profile_metadata'),))

    def open_profile(self,args,context):
        return self._handled(self._open_profile,args,context)

    def _open_profile(self,args,context):
        self._owner(context);context.cancellation.raise_if_cancelled()
        if context.dry_run:return successful_result(context.metadata['call_id'],context.metadata['tool_name'],
            'Dry run: no Chrome profile was read or launched.',
            (Evidence('dry_run','Profile lookup and launch were skipped'),),dry_run=True)
        profile=self.profiles.resolve(args['profile']);exe=self.executable()
        if args.get('expected_identity',self._identity(profile))!=self._identity(profile):
            raise ChromeProfileError('The chosen profile changed since it was listed. Request a fresh Chrome profile list.','stale_profile')
        before={h for h,_ in self.windows()}
        context.cancellation.raise_if_cancelled()
        # Fixed switches and a validated directory token; no URLs, scripts or
        # new user-data roots can arrive from model text or profile labels.
        self.launcher([str(exe),'--profile-directory='+profile.directory,'--ignore-profile-directory-if-not-exists','--new-window','about:blank'],shell=False)
        window=0;deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            context.cancellation.raise_if_cancelled()
            for handle,_ in self.windows():
                image=process_image(window_process_id(handle))
                if handle not in before and image and Path(image).resolve()==Path(exe).resolve():window=handle;break
            if window:break
            context.cancellation.wait(.1)
        data={'directory':profile.directory,'name':profile.name,'identity':self._identity(profile),'window_handle':window,'executable':str(exe)}
        return successful_result(context.metadata['call_id'],context.metadata['tool_name'],
            'Requested Chrome profile '+profile.name+' in a new blank window.',
            (Evidence('chrome_profile_dispatch','Validated existing profile directory; no login or account state was changed',data),))

    def verify_profile_window(self,args,context,result):
        self._owner(context);context.cancellation.raise_if_cancelled()
        dispatch=next((e.data for e in result.evidence if e.kind=='chrome_profile_dispatch'),{})
        profile=self.profiles.resolve(args['profile'])
        handle=dispatch.get('window_handle',0)
        image=process_image(window_process_id(handle)) if handle else None
        same=(self._identity(profile)==dispatch.get('identity') and image
              and Path(image).resolve()==Path(dispatch.get('executable','')).resolve()
              and handle in {h for h,_ in self.windows()})
        unique=sum(_key(p.name)==_key(profile.name) for p in self.profiles.list())==1
        observed=bool(same and unique and (self.avatar(handle,profile.name) if self.avatar is not None
            else observe_profile_avatar(handle,profile.name,context.cancellation,dispatch['executable'])))
        return VerificationResult(EvidenceGrade.CONFIRMED if observed else EvidenceGrade.NOT_OBSERVED,
            'A new Chrome window independently identifies the selected existing profile.','chrome.native_profile_avatar',
            (Evidence('chrome_profile_avatar','Native toolbar independently identified the selected profile',
                {'window_handle':handle,'directory':profile.directory},source='chrome.native_profile_avatar'),) if observed else (),
            summary='Native Chrome avatar matched the chosen profile.' if observed else
                'The profile launch was dispatched; the exact profile could not be independently observed. Check Chrome’s avatar. No login, cookie or password inspection was attempted.')
