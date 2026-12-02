"""Reproducible batch entry; same engine and gates as the desktop app."""
import argparse,json,hashlib
from pathlib import Path
from w3cal.photos import read_mpo,auto_corners
from w3cal.calibration import calibrate
from w3cal.exporter import export
from w3cal.i18n import project_kelvin,translate,load_language,msg

def main():
    p=argparse.ArgumentParser(description='W3 colour-only firmware generator')
    p.add_argument('project',help='JSON project saved by the GUI; official samples assumed')
    p.add_argument('--firmware',help='Optional explicit base; defaults to the bundled official 1.21 firmware');p.add_argument('--output',required=True);p.add_argument('--version',default='1.22')
    p.add_argument('--full-arm-check',action='store_true');p.add_argument('--result-json');p.add_argument('--language',choices=['zh','en'],default=load_language());a=p.parse_args()
    doc=json.loads(Path(a.project).read_text(encoding='utf-8'))
    print('Project loaded',flush=True)
    if doc.get('schema') not in ('w3cal-project-1','w3cal-project-2','w3cal-project-3'):raise ValueError('Unsupported project')
    shots=[]
    for saved in doc['samples']:
        print('Reading MPO',flush=True);s=read_mpo(saved['path']);print('MPO decoded',flush=True)
        if s['sha256']!=saved['sha256']:raise ValueError('Photo changed')
        s.update(corners=saved['corners']);shots.append(s)
    if not shots:raise ValueError(msg('请导入同一台相机的色卡 MPO。',language=a.language))
    kelvin=project_kelvin(doc.get('kelvin'))
    progress=lambda message:print(translate(message,a.language),flush=True)
    print('Calibrating',flush=True);result=calibrate(shots,kelvin,progress);print('Calibration completed',flush=True)
    destination=export(result,a.firmware,a.output,Path(shots[0]['name']).stem,a.version,shots[0]['packed'] if a.full_arm_check else None,progress,language=a.language)
    if a.result_json:Path(a.result_json).write_text(json.dumps(dict(passed=True,directory=str(destination)),ensure_ascii=False),encoding='utf-8')
    print(destination)

if __name__=='__main__':main()
