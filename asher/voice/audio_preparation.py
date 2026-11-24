"""Bounded gain for quiet, speech-like local turns. No thresholds or identity."""
from __future__ import annotations


def prepare_audio(audio):
    import numpy as np
    if isinstance(audio,(str,__import__('pathlib').Path)):
        from faster_whisper.audio import decode_audio
        audio=decode_audio(str(audio),sampling_rate=16000)
    samples=np.asarray(audio,dtype='float32')
    if samples.ndim!=1 or not np.isfinite(samples).all() or len(samples)>16000*60:
        raise ValueError('Invalid bounded mono audio.')
    rms=float(np.sqrt(np.mean(samples**2))) if len(samples) else 0.
    gain=1.
    if len(samples)>=3200:
        frames=samples[:len(samples)//320*320].reshape(-1,320)
        levels=np.sqrt(np.mean(frames**2,axis=1))
        noise=float(np.percentile(levels,20));speech=float(np.percentile(levels,98))
        peak=float(np.max(np.abs(samples)))
        # Do not turn silence or stationary noise into a louder fake utterance.
        if .001<=speech<.035 and speech>=max(.0003,noise)*3 and peak>0:
            gain=max(1.,min(6.,.035/speech,.9/peak))
    return samples*gain,{'input_rms':round(rms,6),'input_gain':round(gain,3)}
