import numpy as np, librosa, json, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
# try Chinese font
for fam in ['PingFang SC','Heiti SC','Arial Unicode MS','Songti SC']:
    if any(f.name == fam for f in fm.fontManager.ttflist):
        plt.rcParams['font.sans-serif']=[fam]; break
plt.rcParams['axes.unicode_minus']=False
y,sr=librosa.load('analysis/ref-psychology/audio.wav', sr=22050, mono=True)
meta=json.load(open('analysis/ref-psychology/audio.json'))
beats=np.array(meta['beat_times'])
# RMS and onset env at sr
hop=512
rms=librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
t_rms=librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop)
onset_env=librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
t_on=librosa.frames_to_time(np.arange(len(onset_env)), sr=sr, hop_length=hop)
def plot(start,end,name,events):
    m=(t_rms>=start)&(t_rms<=end); m2=(t_on>=start)&(t_on<=end)
    fig,axs=plt.subplots(4,1,figsize=(14,10),sharex=True,gridspec_kw={'height_ratios':[2,1,1,2]})
    # waveform (sample range)
    s0=int(start*sr); s1=min(int(end*sr),len(y))
    tt=np.arange(s0,s1)/sr
    axs[0].plot(tt,y[s0:s1],color='#777',lw=0.5); axs[0].set_ylabel('waveform')
    axs[1].plot(t_rms[m],rms[m],color='#e67e22'); axs[1].set_ylabel('RMS')
    axs[2].plot(t_on[m2],onset_env[m2],color='#2e86de'); axs[2].set_ylabel('onset strength')
    S=librosa.amplitude_to_db(np.abs(librosa.stft(y[s0:s1],n_fft=1024,hop_length=256)),ref=np.max)
    axs[3].imshow(S,origin='lower',aspect='auto',extent=[start,end,0,S.shape[0]],cmap='magma')
    axs[3].set_ylabel('STFT'); axs[3].set_xlabel('seconds')
    for ax in axs:
        for b in beats[(beats>=start)&(beats<=end)]: ax.axvline(b,color='#aaa',lw=.4,alpha=.6)
        for t,label in events:
            ax.axvline(t,color='#e74c3c',lw=1.2,alpha=.8)
    # labels on top
    for t,label in events:
        axs[0].text(t,axs[0].get_ylim()[1]*.9,label,rotation=90,va='top',ha='right',fontsize=7,color='#e74c3c')
    axs[0].set_title(f'Reference video audio vs visual events: {start:.1f}-{end:.1f}s (gray=beats, red=visual event)')
    fig.tight_layout(); fig.savefig(f'analysis/ref-psychology/{name}',dpi=150); plt.close(fig)
events=[(9.133,'mask cut'),(10.0,'line2'),(11.5,'phone glow'),(13.1,'chest'),(13.2,'cards burst'),(13.8,'cards settle'),(14.4,'scan start'),(15.5,'card IV'),(16.0,'cards fly'),(16.1,'zoom'),(16.833,'title'),(16.9,'title'),(17.667,'white'),(17.767,'cut bed')]
plot(8,18,'audiovisual-08-18.png',events)
events_all=[(1.867,'chat'),(5.933,'bed'),(9.133,'mask'),(13.2,'cards'),(16.833,'title'),(17.767,'bed2'),(19.1,'typing'),(28.667,'woman'),(31.4,'phone'),(33.2,'woman2'),(35.5,'close'),(36.833,'phone2'),(38.667,'think1'),(40.467,'think2'),(42.3,'think3'),(44.1,'chat2'),(45.933,'man'),(47.3,'compare'),(51.4,'couple'),(55.033,'final')]
plot(0,58.7,'audio-full.png',events_all)
print('plots done')
