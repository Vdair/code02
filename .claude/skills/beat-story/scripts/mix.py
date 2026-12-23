"""Continuous music + frame-synchronous stereo Foley. Needs numpy and ffmpeg."""
import subprocess as sp, argparse, json, csv, wave
from fractions import Fraction as Q
from pathlib import Path
import numpy as np

SR=48000
# duration, pitch, glide, noise fraction, noise smoothing samples, decay
sounds={'tap':(.1,800,-390,.38,3,9),'thud':(.23,151,-99,.2,10,6),
        'snap':(.125,1550,-977,.76,2,9),'paper':(.31,850,-150,.95,4,3),
        'ping':(.46,1050,0,.015,1,5),'swish':(.32,300,-164,.9,12,2),
        'tick':(.09,1940,-1104,.46,1,10),'slide':(.45,186,64,.76,15,3),
        # card-draw four-stage foley: tight crisp riffle/shuffle, metallic chime impact
        'riffle':(.16,3200,-900,.98,2,10),'shuffle':(.14,1700,-420,.96,8,7),
        'chime_impact':(1.55,620,0,.04,2,3.0)}
SILENT_DB=-50
def pcm(p):
    data=sp.check_output(['ffmpeg','-v','error','-i',str(p),'-ar',str(SR),'-ac','2','-f','f32le','-'])
    return np.frombuffer(data,'<f4').reshape(-1,2)
def foley(kind,pitch,rng):
    length,hz,glide,hiss,k,decay=sounds[kind]
    t=np.arange(round(SR*length))/SR
    tone=np.sin(2*np.pi*pitch*(hz*t+glide*t*t/(2*length)))
    if kind=='ping':tone+=.4*np.sin(2*np.pi*pitch*hz*2.01*t)
    noise=np.convolve(rng.standard_normal(len(t)),np.ones(k)/np.sqrt(k),mode='same')
    y=(tone*(1-hiss)+noise*hiss)*np.exp(-decay*t/length)
    if kind in ('riffle','shuffle'):
        # rapid card-flick clicks: noise flutter with crisp decays
        n_clicks=8 if kind=='riffle' else 5
        env=np.zeros_like(t)
        for c in range(n_clicks):
            tc=length*(0.04+0.90*c/max(1,n_clicks-1))
            env+=np.exp(-((t-tc)/(0.006 if kind=='riffle' else 0.011))**2)*(0.65+0.35*((c*5)%7)/6.0)
        hi=noise-np.convolve(noise,np.ones(24)/24.0,mode='same') if len(noise)>24 else noise
        y=(hi*0.95+tone*0.12*(1-noise))*env
    elif kind=='chime_impact':
        # inharmonic metallic resonance tail (+ small strike transient)
        y=np.zeros_like(t)
        for mult,amp,dec in ((1.0,1.0,3.2),(2.76,.55,4.6),(5.40,.32,6.5),(8.93,.16,9.0),(13.3,.08,12.0)):
            y+=amp*np.sin(2*np.pi*pitch*hz*mult*t+0.37*mult)*np.exp(-dec*t/length)
        y+=0.20*noise*np.exp(-14*t/length)
        y*=np.minimum(1.0,t/0.004)
    if kind in ('paper','slide','swish'):y*=np.sin(np.pi*t/length)**1.7
    if kind in ('riffle','shuffle','chime_impact'):
        y[-int(SR*0.01):]*=np.linspace(1,0,int(SR*0.01))
    else:
        y[:18]*=np.linspace(0,1,18);y[-280:]*=np.linspace(1,0,280)
    return y/max(np.max(abs(y)),1e-9)
def write(dest,x):
    with wave.open(str(dest),'wb') as fd:
        fd.setparams((2,2,SR,0,'NONE','NONE'))
        fd.writeframes((x.clip(-1,1)*32767).astype('<i2').tobytes())
def num(x):return isinstance(x,(int,float)) and not isinstance(x,bool)
def silences(m,fps,n):
    """Film-frame spans where the music stem stays under SILENT_DB for 0.3 s or more."""
    hop=SR//100;k=len(m)//hop
    db=10*np.log10(np.mean(m[:k*hop].reshape(k,hop,2)**2,axis=(1,2))+1e-12)
    quiet=db<SILENT_DB;spans=[];i=0
    while i<k:
        if not quiet[i]:i+=1;continue
        j=i
        while j<k and quiet[j]:j+=1
        if j-i>=30:spans.append((int(i/100*fps),min(n,int(j/100*fps+.999))))
        i=j
    return db,spans
def video_frames(video):
    q=['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=nb_frames,avg_frame_rate,start_time','-of','json',str(video)]
    meta=json.loads(sp.check_output(q))['streams']
    if not meta:raise ValueError(f'{video}: no video stream')
    meta=meta[0]
    if not str(meta.get('nb_frames','')).isdigit():
        # MKV/WebM do not store a frame count: count the packets instead.
        c=json.loads(sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-count_packets',
                                      '-show_entries','stream=nb_read_packets','-of','json',str(video)]))
        meta['nb_frames']=c['streams'][0]['nb_read_packets']
    return meta
def mix(plan,bgm,out,video=None):
    fps=Q(str(plan['fps']));n=plan['frames']
    if fps<=0 or type(n)!=int or n<=0:raise ValueError('fps/frames')
    pos=lambda f:round(Q(f)*SR/fps)
    start=round(Q(str(plan.get('start',0)))*SR)
    m=pcm(bgm); count=pos(n)
    if start<0 or start+count>len(m):
        have=max(0,len(m)-start)/SR
        raise ValueError(f'continuous track too short: need {count/SR:.3f} s from {start/SR:.3f} s, the song has {have:.3f} s left. Move start or shorten the picture; nothing is looped or padded.')
    m=m[start:start+count].astype(float)*plan.get('gain',.78)
    fx=np.zeros_like(m);rows=[];rng=np.random.default_rng(42)
    for event in plan['events']:
        if not isinstance(event,list) or len(event)<3:raise ValueError(f'invalid event {event}')
        f,name,level,*options=event
        if not all(num(v) for v in [level,*options]):raise ValueError(f'invalid event {event}: level, pan and pitch must be numbers')
        pan,pitch=(options+[0,1])[:2] if len(options)!=1 else (options[0],1)
        if type(f)!=int or not 0<=f<n or name not in sounds or abs(pan)>1 or pitch<=0 or level<0 or len(options)>2:raise ValueError(f'invalid event {event}')
        a=pos(f); y=foley(name,pitch,rng)[:count-a]
        fx[a:a+len(y)]+=y[:,None]*level*np.sqrt([1-pan,1+pan])
        rows.append((f,a,name,level,pan,pitch))
    norm=max(1,float(abs(m+fx).max())/.91,float(abs(fx).max()),float(abs(m).max()))
    warnings=[]
    db,spans=silences(m,fps,n)
    head=float(db[:10].max()) if len(db) else -120
    if head<SILENT_DB:
        warnings.append(f'first frame has no music: first 100 ms peak RMS {head:.1f} dBFS. Move start past the silence unless the user asked for it.')
    for a_,b_ in spans:
        warnings.append(f'music silent from film frame {a_} to {b_} (source {float(Q(start,SR)+Q(a_)/fps):.3f}-{float(Q(start,SR)+Q(b_)/fps):.3f} s). Intended gap?')
    out=Path(out)
    out.mkdir(exist_ok=False,parents=True)
    for name,s in [('music',m),('fx',fx),('mix',m+fx)]:write(out/(name+'.wav'),s/norm)
    with open(out/'sync.csv','w',encoding='utf-8-sig',newline='') as h:
        w=csv.writer(h);w.writerow(['frame','sample48k','fx','level','pan','pitch']);w.writerows(sorted(rows))
    if warnings:
        (out/'warnings.txt').write_text('\n'.join(warnings)+'\n',encoding='utf8')
        for line in warnings:print('WARN',line)
    if video:
        meta=video_frames(video)
        got=(int(meta['nb_frames']),Q(meta['avg_frame_rate']),float(meta.get('start_time',0) or 0))
        if got[0]!=n or got[1]!=fps or abs(got[2])>.0001:
            raise ValueError(f'Video timing mismatch: need {n} frames at {fps} fps from 0 s, got {got[0]} frames at {got[1]} fps from {got[2]} s. Stems are kept in {out}.')
        sp.run(['ffmpeg','-v','error','-n','-i',str(video),'-i',str(out/'mix.wav'),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','256k','-movflags','+faststart',str(out/'film.mp4')],check=True)
    print(n,'frames,',count,'samples,',len(rows),'cues, gain factor',round(1/norm,4))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for k in ['plan','bgm','out']:a.add_argument(k,type=Path)
    a.add_argument('--video',type=Path);p=a.parse_args()
    try:
        mix(json.loads(p.plan.read_text(encoding='utf-8-sig')),p.bgm,p.out,p.video)
    except ValueError as exc:
        raise SystemExit(f'ValueError: {exc}')
