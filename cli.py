"""Reproducible batch entry; same engine and gates as the desktop app."""
import argparse,json,hashlib
from pathlib import Path
from w3cal.photos import read_mpo,auto_corners
from w3cal.calibration import calibrate
from w3cal.exporter import export

def main():
    p=argparse.ArgumentParser(description='W3 colour-only firmware generator')
    p.add_argument('project',help='JSON project saved by the GUI; official samples assumed')
    p.add_argument('--firmware',help='Optional explicit base; defaults to the bundled official 1.21 firmware');p.add_argument('--output',required=True);p.add_argument('--version',default='1.22')
    p.add_argument('--full-arm-check',action='store_true');p.add_argument('--result-json');a=p.parse_args()
    doc=json.loads(Path(a.project).read_text(encoding='utf-8'))
    print('Project loaded',flush=True)
    if doc.get('schema') not in ('w3cal-project-1','w3cal-project-2'):raise ValueError('Unsupported project')
    shots=[]
    for saved in doc['samples']:
        print('Reading MPO',flush=True);s=read_mpo(saved['path']);print('MPO decoded',flush=True)
        if s['sha256']!=saved['sha256']:raise ValueError('Photo changed')
        s.update(corners=saved['corners']);shots.append(s)
    if not shots:raise ValueError('请先添加 MPO 色卡照片。')
    k=doc.get('kelvin','仅对齐左右眼');kelvin=None if k=='仅对齐左右眼' or k.startswith('不选择') else int(k.split()[0])
    print('Calibrating',flush=True);result=calibrate(shots,kelvin,print);print('Calibration completed',flush=True)
    destination=export(result,a.firmware,a.output,Path(shots[0]['name']).stem,a.version,shots[0]['packed'] if a.full_arm_check else None,print)
    if a.result_json:Path(a.result_json).write_text(json.dumps(dict(passed=True,directory=str(destination)),ensure_ascii=False),encoding='utf-8')
    print(destination)

if __name__=='__main__':main()
