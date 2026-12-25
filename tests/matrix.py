"""Sequential isolated monitor tests. Does not install, enable, or modify a host shell."""
import argparse,json,subprocess,sys
from pathlib import Path
here=Path(__file__).resolve().parent
matrix={
    'hd':'1280x720','fhd':'1920x1080','qhd':'2560x1440','uhd':'3840x2160',
    'tall':'900x1600','wide':'1920x1200','ultra':'2560x1080','panoramic':'3840x1080',
    'tablet':'768x1024','font125':'1440x900','font150':'1440x900','font200':'1920x1080'}
args=argparse.ArgumentParser()
args.add_argument('trial')
args.add_argument('only',nargs='*')
opt=args.parse_args()
for group in opt.only or matrix:
    display=matrix[group]
    scale=float(group[4:])/100 if group.startswith('font') else 1.0
    name='geometry-'+opt.trial+'-'+group
    dest=here.parent/'evidence'/name
    if dest.exists():
        print('skip recorded',name,flush=True)
        continue
    result=subprocess.run([sys.executable,'-B',str(here/'session.py'),'--case','geometry','--monitor',display,
        '--text-scale',str(scale),'--name',name,'--timeout','105'],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if result.returncode: print('FAILED',name,result.stdout[:174],flush=True)
    else: print(result.stdout.strip(),flush=True)
