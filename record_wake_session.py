"""Record and manually approve a mixed-label laptop-microphone session.
Raw takes are immutable. Only approved derived clips enter the V2 manifest.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import random
import time
import uuid
import wave

NEGATIVES=['Hey','Asher','Yeah sir','Yes sir','Hey Siri','Hey there','Okay Asher','Hello Asher',
           'Open calculator','What time is it','How are you','Open Chrome','Tell me something',
           'Turn the volume down','What can you do','Search YouTube','Where is my phone',
           'I am working on a project','The weather is nice','Please play some music']


def save_wav(path,data):
    # Exclusive creation preserves all earlier recordings.
    with path.open('xb') as file:
        with wave.open(file,'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(data)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session',required=True)
    parser.add_argument('--split',choices=['train','validation','test'],required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--raw-root',type=Path,required=True)
    parser.add_argument('--device',type=int)
    args=parser.parse_args()
    if not args.session.replace('_','').isalnum(): parser.error('Use letters, numbers and underscores for the session')
    import numpy as np
    import sounddevice as sd
    root=args.output.resolve();raw=args.raw_root.resolve()/args.session
    if raw.exists(): parser.error('Session already exists. Choose a new session name.')
    root.mkdir(parents=True,exist_ok=True);raw.mkdir(parents=True)
    clips=root/'clips'/args.session;clips.mkdir(parents=True,exist_ok=False)
    manifest=root/'manifest_split_v2.json'
    rows=json.loads(manifest.read_text()) if manifest.exists() else []
    if any(r['session']==args.session for r in rows): parser.error('Session name already in manifest')
    prompts=[('wake','Hey Asher')]*15+[('nonwake',p) for p in NEGATIVES]
    random.Random().shuffle(prompts)
    print('Say each phrase naturally after GO. You will review every derived clip. Ctrl+C stops safely.')
    print('This records ONLY when you press Enter. Close other ASHER microphone sessions first.')
    for index,(label,phrase) in enumerate(prompts,1):
        input(f'\n{index}/{len(prompts)} — {phrase}\nPress Enter when ready…')
        for count in (3,2,1):print(count,flush=True);time.sleep(.5)
        print('GO',flush=True)
        samples=sd.rec(38400,samplerate=16000,channels=1,dtype='int16',device=args.device);sd.wait()
        samples=samples.reshape(-1)
        stem=f'{index:03d}_{uuid.uuid4().hex[:8]}'
        source=raw/(stem+'.wav');save_wav(source,samples.astype('<i2').tobytes())
        # Energy is only a candidate boundary. Human playback review is required.
        rms=np.sqrt(np.mean((samples.astype('float32').reshape(-1,320)/32768)**2,axis=1))
        active=np.flatnonzero(rms>max(.008,float(np.percentile(rms,20))*3))
        if not len(active):print('No clear speech; raw take retained, clip not added.');continue
        start=max(0,int(active[0])*320-1280);end=min(len(samples),int(active[-1]+1)*320+1280)
        if end-start>25600:print('Speech is too long for the 1.6 s window; raw retained. Record another session naturally or revise the model window.');continue
        audio=samples[start:end];pad=25600-len(audio);audio=np.pad(audio,(pad//2,pad-pad//2))
        while True:
            sd.play(audio,samplerate=16000);sd.wait()
            answer=input('Complete, correctly labeled phrase? [y] accept / [r] replay / anything else skip: ').strip().lower()
            if answer=='r':continue
            if answer=='y':
                path=clips/(stem+'.wav');save_wav(path,audio.astype('<i2').tobytes())
                rows.append({'path':path.relative_to(root).as_posix(),'label':label,'session':args.session,'split':args.split,'raw_source':str(source)})
                temp=manifest.with_suffix('.tmp');temp.write_text(json.dumps(rows,indent=2));temp.replace(manifest)
            break
    print('Session complete. Approved clips:',sum(r['session']==args.session for r in rows))
if __name__=='__main__':main()
