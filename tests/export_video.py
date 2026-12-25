#!/usr/bin/python3
"""Encode unaltered stage video or a timestamped series of screenshots to VFR MP4.

No repeated frames, in-betweens or postprocessed motion. For PNG capture the
completion timestamp is an upper bound. The JSON trace retains both bounds.
"""
from pathlib import Path
import argparse,hashlib,json,subprocess,tempfile

def probe(file):
    data=subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_frames','-show_streams','-show_entries',
        'frame=best_effort_timestamp_time:stream=codec_name,width,height,pix_fmt,time_base',
        '-of','json',file])
    reader=json.loads(data)
    times=[float(r['best_effort_timestamp_time'])*1000 for r in reader['frames']]
    return reader['streams'][0],[t-times[0] for t in times]

def write_video(src,dst,clip=None):
    dst.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dst.parent) as folder:
        folder=Path(folder).resolve()
        if clip:
            frames=json.loads((src/(clip+'-trace.json')).read_bytes())['rows']
            times=[r['after']-frames[0]['after'] for r in frames]
            series=folder/'series.ffconcat'
            lines=['ffconcat version 1.0']
            prev=0
            for i,row in enumerate(frames):
                image=(src/(row['file']+'.png')).resolve(strict=True)
                if image.parent!=src.resolve() or "'" in str(image):raise ValueError('Unsafe frame name')
                lines+=["file '"+str(image)+"'","option framerate 1000"]
                if i+1<len(frames):
                    stamp=round(times[i+1])
                    if stamp<=prev:raise ValueError('Image spacing below 1ms')
                    lines.append('duration %.6f'%((stamp-prev)/1000))
                    prev=stamp
            series.write_text('\n'.join(lines)+'\n')
            args=['-safe','0','-f','concat','-i',series]
            kind='GNOME Shell.Screenshot, sample completion clock'
        else:
            source=src/'stage.mkv'
            _,times=probe(source)
            args=['-i',source]
            kind='Mutter ScreenCast, PipeWire timestamps'
        out=folder/'out.mp4'
        subprocess.run(['ffmpeg','-hide_banner','-nostdin','-loglevel','error',*args,
            '-map','0:v:0','-an','-fps_mode','passthrough','-enc_time_base','1:1000',
            '-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2:0:0:color=black',
            '-pix_fmt','yuv420p','-c:v','libx264','-threads','3','-bf','0','-preset','fast','-crf','13',
            '-video_track_timescale','1000','-movflags','+faststart',out],check=True)
        stream,observed=probe(out)
        if len(times)!=len(observed):raise RuntimeError((len(times),len(observed)))
        drift=max(abs(a-b) for a,b in zip(times,observed))
        if drift>.51:raise RuntimeError('Presentation time changed by '+str(drift))
        info={'source':src.name,'clip':clip,'method':kind,**stream,'frames':len(times),
              'maxTimestampDeltaMs':round(drift,4),'firstToLastMs':round(times[-1],4),
              'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}
        out.replace(dst)
        dst.with_suffix('.json').write_text(json.dumps(info,indent=2)+'\n')
        print(dst.name,len(times),round(times[-1]),'ms',round(drift,3),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('src',type=Path)
    parser.add_argument('dst',type=Path)
    parser.add_argument('--clip')
    args=parser.parse_args()
    write_video(**vars(args))
