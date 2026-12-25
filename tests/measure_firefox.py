"""Compare exact decoded corner pixels. Exclude PNG timestamp metadata."""
import hashlib,json,statistics,sys
from pathlib import Path
from PIL import Image,ImageChops,ImageStat

def measure(root):
    result={}
    for trace in sorted(root.glob('*-trace.json')):
        data=json.loads(trace.read_bytes())
        name=trace.name.removesuffix('-trace.json')
        seen=set()
        intervals=[]
        previous=None
        samples=[]
        events=0
        for row in data['rows']:
            rgb=Image.open(root/(row['file']+'.png')).convert('RGB')
            text=hashlib.sha256(rgb.tobytes()).hexdigest()
            seen.add(text)
            sample=dict(row,sha256=text,changedPixels=0,peak=0)
            if previous is not None:
                delta=ImageChops.difference(previous,rgb)
                box=delta.getbbox()
                if box:
                    sample['box']=box
                    channels=delta.split()
                    max_channel=ImageChops.lighter(channels[0],ImageChops.lighter(*channels[1:]))
                    h=max_channel.histogram()
                    sample.update(peak=max_channel.getextrema()[1],changedPixels=sum(h[1:]),
                        above8=sum(h[9:]),meanPerChannel=sum(ImageStat.Stat(delta).mean)/3)
                    events+=1
                intervals.append(row['after']-samples[-1]['after'])
            samples.append(sample)
            previous=rgb
        result[name]={'region':data['region'],'samples':len(samples),'distinct':len(seen),
            'stagePaintSignals':len(data['frames']),'changeEvents':events,
            'spanMs':samples[-1]['after']-samples[0]['before'],'medianSamplingMs':statistics.median(intervals),
            'maxGapMs':max(intervals),'maxPixels':max(s['changedPixels'] for s in samples),
            'maxPeak':max(s['peak'] for s in samples)}
        (root/(name+'-pixels.json')).write_text(json.dumps(samples,indent=1))
    (root/'corners.json').write_text(json.dumps(result,indent=2))
    print(root.name, sum(r['samples'] for r in result.values()), 'samples',sum(r['changeEvents'] for r in result.values()),
          'transitions',[(n,r['maxPixels'],r['maxPeak']) for n,r in result.items() if r['changeEvents']])
if __name__=='__main__':
    for root in sys.argv[1:]:measure(Path(root))
