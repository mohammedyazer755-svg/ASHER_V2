"""Owned, offline speech-only worker. No tools, network, recordings or training."""
from __future__ import annotations
import base64
import ctypes as C
import json
import os
from pathlib import Path
import sys


def basic(text,speed):
    import espeakng_loader
    import numpy as np
    lib=C.CDLL(espeakng_loader.get_library_path())
    lib.espeak_Initialize.argtypes=[C.c_int,C.c_int,C.c_char_p,C.c_int]
    lib.espeak_Initialize.restype=C.c_int
    # Data path API expects the directory containing espeak-ng-data.
    rate=lib.espeak_Initialize(2,0,str(Path(espeakng_loader.get_data_path()).parent).encode(),0x8000)
    if rate<=0:raise RuntimeError('Basic Tamil voice could not initialize.')
    callback_type=C.CFUNCTYPE(C.c_int,C.POINTER(C.c_short),C.c_int,C.c_void_p)
    chunks=[];count=0
    @callback_type
    def callback(samples,size,events):
        nonlocal count
        count+=max(0,size)
        if count>rate*30:return 1
        if samples and size>0:chunks.append(C.string_at(samples,size*2))
        return 0
    lib.espeak_SetSynthCallback.argtypes=[callback_type];lib.espeak_SetSynthCallback(callback)
    lib.espeak_SetVoiceByName.argtypes=[C.c_char_p]
    if lib.espeak_SetVoiceByName(b'ta+f3')!=0:raise RuntimeError('Tamil voice data is absent.')
    lib.espeak_SetParameter.argtypes=[C.c_int,C.c_int,C.c_int]
    lib.espeak_SetParameter(1,max(80,min(300,int(165*speed))),0)
    lib.espeak_Synth.argtypes=[C.c_void_p,C.c_size_t,C.c_uint,C.c_int,C.c_uint,C.c_uint,C.c_void_p,C.c_void_p]
    raw=text.encode('utf-8')+b'\0';buffer=C.create_string_buffer(raw)
    try:
        if lib.espeak_Synth(buffer,len(raw),0,1,0,1,None,None)!=0:raise RuntimeError('Speech synthesis failed.')
    finally:lib.espeak_Terminate()
    pcm=np.frombuffer(b''.join(chunks),dtype='<i2').astype('<f4')/32768
    return pcm,rate


def neural(text,model):
    import torch
    from transformers import AutoTokenizer
    from parler_tts import ParlerTTSForConditionalGeneration
    torch.set_num_threads(2)
    # CPU by default: no eviction of unrelated GPU models or owner processes.
    generator=ParlerTTSForConditionalGeneration.from_pretrained(model,local_files_only=True,
        use_safetensors=True,torch_dtype=torch.float32).eval()
    tokenizer=AutoTokenizer.from_pretrained(model,local_files_only=True)
    # The description tokenizer is bundled explicitly by the setup script.
    description_tokenizer=AutoTokenizer.from_pretrained(str(Path(model)/'description-tokenizer'),local_files_only=True)
    description=description_tokenizer('Jaya speaks in a clear female voice at a natural pace with very clear audio.',return_tensors='pt')
    prompt=tokenizer(text,return_tensors='pt')
    with torch.inference_mode():
        audio=generator.generate(input_ids=description.input_ids,attention_mask=description.attention_mask,
            prompt_input_ids=prompt.input_ids,prompt_attention_mask=prompt.attention_mask,max_new_tokens=1800,do_sample=False)
    return audio.cpu().numpy().reshape(-1),int(generator.config.sampling_rate)


def main():
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
    data=json.loads(sys.stdin.buffer.read(16385))
    text=data['text'];speed=float(data.get('speed',1))
    if not isinstance(text,str) or not 1<=len(text)<=240 or not .5<=speed<=2:raise ValueError('Invalid speech request.')
    pcm,rate=neural(text,data['model']) if data['backend']=='neural' else basic(text,speed)
    import numpy as np
    pcm=np.asarray(pcm,dtype='<f4').reshape(-1)
    if not 0<len(pcm)<=rate*30 or rate not in {16000,22050,24000,44100,48000} or not np.isfinite(pcm).all():raise ValueError('Invalid audio.')
    sys.stdout.write(json.dumps({'ok':True,'pcm':base64.b64encode(pcm.tobytes()).decode(),'rate':rate,
                               'backend':'indic_parler' if data['backend']=='neural' else 'espeak_basic'}))


if __name__=='__main__':
    try:main()
    except Exception:
        # Never include user text, paths, keys or third-party exception messages.
        sys.stdout.write(json.dumps({'ok':False}));raise SystemExit(1)
