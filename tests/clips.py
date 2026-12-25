#!/usr/bin/python3
"""Build once for repeated playback trials. The files are generated test patterns."""
import argparse,hashlib,json,os,subprocess,tempfile
from media_worker import BASE,make

cases=[(960,540,15),(1920,1080,24),(1920,1080,60),(3840,2160,24)]
root=BASE/'build'/'test-clips'
def make_dense(path,w,h,fps):
    # Reading texture across the entire frame, rather than an object moving over black.
    subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-filter_threads','1',
        '-f','lavfi','-i',f'testsrc2=size={w}x{h}:rate={fps}',
        '-frames:v',str(3*fps),'-vf','scroll=horizontal=0.004:vertical=0.003',
        '-threads','2','-pix_fmt','yuv420p','-c:v','libx264','-preset','veryfast',
        '-crf','17','-g',str(2*fps),'-an',str(path)],check=True,timeout=140)
def create(dense=False):
    root.mkdir(exist_ok=True)
    evidence={}
    with tempfile.TemporaryDirectory(dir=root) as temp:
        os.environ['GST_REGISTRY']=temp+'/registry.bin'
        for w,h,fps in cases:
            filename=f'{w}-{fps}.'+('mp4' if dense else 'webm')
            target=root/filename
            if not target.is_file():
                candidate=type(root)(temp)/filename
                if dense:make_dense(candidate,w,h,fps)
                else:make(candidate,w,h,fps,fps*3,'ball')
                candidate.rename(target)
            evidence[filename]=dict(source='testsrc2 scroll / H.264' if dense else 'videotestsrc ball / VP8',width=w,height=h,fps=fps,
                sha256=hashlib.sha256(target.read_bytes()).hexdigest())
            print(filename,target.stat().st_size,flush=True)
    (root/('dense.json' if dense else 'inputs.json')).write_text(json.dumps(evidence,indent=2))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--dense',action='store_true')
    create(parser.parse_args().dense)
