"""Owner-maintained local profiles; never created from model output."""
from __future__ import annotations
import json
from pathlib import Path
from asher.agent.project_contracts import ProjectProfile,TestCommand


def load_project_profiles(path):
    path=Path(path)
    if not path.exists():return ()
    info=path.lstat()
    if path.is_symlink() or getattr(info,'st_file_attributes',0)&0x400 or info.st_nlink!=1:
        raise ValueError('Project configuration cannot be a link or reparse point.')
    if info.st_size>32768:raise ValueError('Project configuration exceeds its budget.')
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data,dict) or set(data)!={'version','profiles'} or data['version']!=1:
        raise ValueError('Unsupported project configuration version.')
    if not isinstance(data['profiles'],list) or len(data['profiles'])>8:raise ValueError('At most eight project profiles are supported.')
    rows=[]
    for item in data['profiles']:
        required={'id','repo','branch','allowed_files','adapter','allow_cloud'}
        optional={'wall_seconds','max_retries','test_timeout_seconds'}
        if not isinstance(item,dict) or not required<=set(item) or set(item)-required-optional:
            raise ValueError('Project profile fields do not match the trusted format.')
        if item['adapter'] not in {'codex','antigravity'} or type(item['allow_cloud']) is not bool:
            raise ValueError('A supported provider and explicit cloud permission are required.')
        if not isinstance(item['allowed_files'],list) or not all(isinstance(p,str) for p in item['allowed_files']):
            raise ValueError('Explicit repository-relative paths are required.')
        root=Path(item['repo'])
        rows.append(ProjectProfile(item['id'],root,item['branch'],root,tuple(item['allowed_files']),
            (TestCommand.unittest(timeout_seconds=item.get('test_timeout_seconds',15)),),
            adapter=item['adapter'],allow_cloud=item['allow_cloud'],wall_seconds=item.get('wall_seconds',60),
            max_retries=item.get('max_retries',0)))
    if len({row.profile_id for row in rows})!=len(rows):raise ValueError('Duplicate project profile.')
    return tuple(rows)
