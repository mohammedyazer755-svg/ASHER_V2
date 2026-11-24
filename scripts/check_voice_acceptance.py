"""Owner-present local voice trial. No tools, cloud, transcripts or audio retained."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def run(config):
    import numpy as np
    import sounddevice as sd
    from asher.core.cancellation import CancellationToken
    from asher.voice.runtime import SoundDeviceBackend
    from asher.voice.tts import build_default_tts
    from asher.voice.languages import transcription_preferences,normalize_local_command
    from asher.voice.transcription import FasterWhisperTranscriber
    from asher.voice.pipeline import VoiceAccuracyPipeline
    from asher.voice.vocabulary import DynamicVocabulary
    from asher.voice.wakeword import TextWakeDetector
    asr=FasterWhisperTranscriber(transcription_preferences(config))
    started=time.perf_counter();asr.load();load_seconds=time.perf_counter()-started
    pipeline=VoiceAccuracyPipeline(asr,DynamicVocabulary(),supported_languages=config.speech_languages)
    tts=build_default_tts(selected_profile=config.voice_profile,neural_model_root=config.runtime.models/'kokoro')
    cases=[('english','For the English test, wait one second after the beep, then say: Hey Asher, what time is it?','what time is it'),
           ('tamil','For the Tamil test, wait one second after the beep, then ask: mani enna.','what time is it'),
           ('mixed','For the mixed language test, wait one second after the beep, then say: Calculator open pannu.','open calculator')]
    rows=[]
    try:
        for label,prompt,expected in cases:
            result=tts.speak(prompt,timeout=45)
            if not result.success:raise RuntimeError('The spoken cue failed; microphone was not opened.')
            tone=(np.sin(np.arange(4800)*2*np.pi*660/24000)*.08).astype('float32')[:,None]
            with sd.OutputStream(samplerate=24000,channels=1,dtype='float32') as cue:cue.write(tone)
            time.sleep(.45)
            token=CancellationToken();backend=SoundDeviceBackend(device=config.microphone_index)
            frames=backend.frames(token);pcm=bytearray();start=time.monotonic()
            try:
                for frame in frames:
                    pcm.extend(frame.pcm16)
                    if time.monotonic()-start>=7:break
            finally:
                token.cancel();frames.close()
            audio=np.frombuffer(pcm,dtype='<i2').astype('float32')/32768
            rms=float(np.sqrt(np.mean(audio**2))) if audio.size else 0
            frame_rms=np.sqrt(np.mean(audio[:len(audio)//320*320].reshape(-1,320)**2,axis=1)) if len(audio)>=320 else np.array([0.])
            start=time.perf_counter();decoded=pipeline.process(audio)
            wake=TextWakeDetector().detect(decoded.transcript.normalized_text)
            command=normalize_local_command(wake.command if wake.detected else decoded.transcript.normalized_text)
            rows.append({'language_case':label,'input_rms':round(rms,5),'pipeline_status':decoded.status.value,
                'frame_rms_p20':round(float(np.percentile(frame_rms,20)),5),'frame_rms_p98':round(float(np.percentile(frame_rms,98)),5),
                'applied_gain':decoded.transcript.metadata.get('input_gain',1),
                'detected_language':decoded.transcript.language,'confidence':round(decoded.transcript.acoustic_confidence,4),
                'recognized_expected_command':command.casefold().strip().rstrip('.!?')==expected,
                'decode_seconds':round(time.perf_counter()-start,3),'may_execute':decoded.may_execute})
            pcm.clear();del audio,decoded
        handle=tts.speak_async('This is the public interruption test. I will stop this sentence before it finishes. '*6)
        time.sleep(.8);start=time.perf_counter();tts.stop();stopped=handle.wait(timeout=3)
        interruption={'cancelled':stopped.cancelled,'handle_completion_seconds':round(time.perf_counter()-start,3),
                      'acoustic_cutoff_measured':False}
    finally:tts.close(wait=True)
    return {'source':'owner_present_microphone_trial','microphone_closed':True,'audio_saved':False,
        'transcripts_saved':False,'cloud_used':False,'tools_executed':False,'asr_load_seconds':round(load_seconds,3),
        'asr_device':asr.active_device,'cases':rows,'interruption':interruption,
        'passed':all(r['may_execute'] and r['recognized_expected_command'] for r in rows) and interruption['cancelled'],
        'limits':'Three short turns and one API stop; not the 60-turn quiet/noisy or acoustic full-duplex acceptance.'}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',action='store_true')
    parser.add_argument('--asr-size',choices=['small','large-v3-turbo'])
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if not args.run:parser.error('Use --run only with the owner present; the test opens the microphone after spoken cues.')
    if args.output.exists():parser.error('Choose a new report path.')
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1]/'.env')
    from asher.config import AsherConfig
    try:
        config=AsherConfig.load()
        if args.asr_size:
            from dataclasses import replace
            config=replace(config,whisper_model=str(config.runtime.models/('whisper-'+args.asr_size+'-multilingual')))
        report=run(config)
    except Exception as error:
        report={'passed':False,'failure_type':type(error).__name__,'cloud_used':False,
                'audio_saved':False,'transcripts_saved':False,'tools_executed':False}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report));raise SystemExit(0 if report['passed'] else 1)
