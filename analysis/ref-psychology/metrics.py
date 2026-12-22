import cv2, numpy as np, pandas as pd, librosa, json, os
src='/Users/qhb/Desktop/@心灵迷影 让人忍不住回复的心理学技巧 720P.mp4'
out='analysis/ref-psychology'
cap=cv2.VideoCapture(src)
fps=cap.get(cv2.CAP_PROP_FPS); n=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
rows=[]; prev=None
for f in range(n):
    ok,im=cap.read()
    if not ok: break
    g=cv2.cvtColor(cv2.resize(im,(160,90)),cv2.COLOR_BGR2GRAY).astype(np.float32)
    if prev is None:
        diff=0.0; flow=0.0
    else:
        diff=float(np.mean(np.abs(g-prev)))
        # optical flow magnitude on downscaled grayscale
        flow=float(np.mean(np.abs(cv2.calcOpticalFlowFarneback(prev,g,None,0.5,3,15,3,5,1.2,0))))
    rows.append((f, f/fps, diff, flow, float(g.mean())))
    prev=g
cap.release()
df=pd.DataFrame(rows, columns=['frame','time','diff','flow','brightness'])
df.to_csv(f'{out}/frame-metrics.csv', index=False)
# cut candidates: diff spikes > 18 and > 1.8 * median of neighbors (excluding self)
d=df['diff'].to_numpy()
med=np.median(d); mad=np.median(np.abs(d-med))+1e-6
cut_idx=[]
for i in range(1,len(d)-1):
    if d[i]>max(12,med+8*mad) and d[i]>=d[i-1] and d[i]>=d[i+1]:
        cut_idx.append(i)
cuts=[]
for i in cut_idx:
    cuts.append({'frame':int(df.loc[i,'frame']),'time':round(float(df.loc[i,'time']),3),'diff':round(float(d[i]),2)})
print('fps',fps,'n',n,'median diff',round(float(med),2),'mad',round(float(mad),2))
print('top cuts:')
for c in sorted(cuts,key=lambda x:-x['diff'])[:40]: print(c)
# audio
y,sr=librosa.load(src, sr=22050, mono=True)
tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
print('tempo',float(np.atleast_1d(tempo)[0]),'beats',len(beats))
onset_env=librosa.onset.onset_strength(y=y,sr=sr)
onsets=librosa.onset.onset_detect(onset_envelope=onset_env,sr=sr,units='time')
print('onsets',len(onsets),'first',np.round(onsets[:30],2).tolist())
json.dump({'fps':fps,'frames':n,'duration':n/fps,'tempo':float(np.atleast_1d(tempo)[0]),'beat_times':np.round(librosa.frames_to_time(beats,sr=sr),3).tolist(),'onset_times':np.round(onsets,3).tolist()}, open(f'{out}/audio.json','w'), indent=1)
print('audio saved')
