"""Local benchmark setup and explicit, optional GPU runs through the official Wan CLI."""
from pathlib import Path
import argparse,json,subprocess,sys
ROOT=Path(__file__).resolve().parent
shots=json.loads((ROOT/'shots.json').read_text(encoding='utf-8'))
prefix=('Original hand-drawn cel animation on a rain-soaked bridge at twilight. Exactly two adults. '
        'Left: short black hair, cyan scarf, one silver sword. Right: tied white hair, ochre mantle, one gold-tipped spear. '
        'Preserve the faces, clothing and weapon ownership. No text, cuts or extra characters. ')
def prompt(key):return prefix+shots[key]
def commands(a):
    ref=str((a.image or ROOT/'bridge.png').resolve())
    output=ROOT/'clips'/f'{a.model}-{a.shot}-{a.seed}.mp4'
    weights=str(a.weights.resolve())
    common=[sys.executable,'generate.py','--ckpt_dir',weights,'--base_seed',str(a.seed),'--save_file',str(output)]
    if a.model=='animate':
        if not (a.motion and a.image):raise ValueError('Supply --image and --motion for a separate single-character test.')
        work=output.with_suffix('.inputs')
        return output,[[sys.executable,'wan/modules/animate/preprocess/preprocess_data.py','--ckpt_path',str(a.weights.resolve()/'process_checkpoint'),'--video_path',str(a.motion.resolve()),'--refer_path',ref,'--save_path',str(work),'--resolution_area','1280','720','--retarget_flag','--use_flux'],common+['--task','animate-14B','--src_root_path',str(work),'--refert_num','1']]
    task,size=('ti2v-5B','1280*704') if a.model=='wan5' else ('i2v-A14B','1280*720')
    return output,[common+['--task',task,'--size',size,'--offload_model','True','--convert_model_dtype','--image',ref,'--prompt',prompt(a.shot)]+(['--t5_cpu'] if a.model=='wan5' else [])]
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--model',choices=['wan5','wan14','animate','anisora','seedance'],default='wan5')
    p.add_argument('--shot',choices=list(shots),default='clash')
    p.add_argument('--seed',type=int,default=42)
    for name in ['repo','weights','image','motion']:p.add_argument('--'+name,type=Path)
    p.add_argument('--run',action='store_true')
    a=p.parse_args()
    if a.model in ['anisora','seedance']:
        if a.run:p.error('Manual generation only. No service is connected.')
        print('Use bridge.png as first frame. Target 5 s. Save as',f'{a.model}-{a.shot}-{a.seed}.mp4')
        print(prompt(a.shot));return
    if a.run and not (a.repo and a.weights):p.error('Set --repo and --weights')
    a.weights=a.weights or Path('WEIGHTS')
    try:out,cmds=commands(a)
    except ValueError as e:p.error(str(e))
    print(json.dumps(cmds,indent=2))
    if not a.run:return
    if out.exists() or out.with_suffix('.inputs').exists():p.error('Output exists. Choose a fresh seed.')
    for path in [a.repo/'generate.py',a.weights,a.image or ROOT/'bridge.png',a.motion]:
        if path and not path.exists():p.error(f'Missing {path}')
    out.parent.mkdir(exist_ok=True)
    for cmd in cmds:subprocess.run(cmd,cwd=a.repo.resolve(),check=True)
    if not out.is_file() or not out.stat().st_size:raise RuntimeError('No video produced')
    out.with_suffix('.json').write_text(json.dumps(cmds,indent=2))
if __name__=='__main__':main()
