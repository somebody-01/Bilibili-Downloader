"""Build the NSIS installer only. Never execute the app, generated setup or uninstaller."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from register_upgrade import check_version


def filehash(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def write(path, rows):
    path.write_text('\n'.join(rows) + '\n', encoding='utf-8-sig', newline='\r\n')


def names(root):
    result = []
    for f in root.rglob('*'):
        name = f.relative_to(root)
        if f.is_symlink() or f.lstat().st_file_attributes & 0x400:
            raise ValueError('Link or reparse point: '+str(f))
        if not f.is_file():
            continue
        if any(s in ('..','.git','__pycache__') or re.search(r'[\x00-\x1f$"!?*:<>|]',s) for s in name.parts):
            raise ValueError('Unsupported payload name: '+str(name))
        if str(name).casefold() in {'uninstall.exe','desktop.ini'} or name.suffix.lower() in ('.tmp','.bak','.pdb'):
            raise ValueError('Unexpected payload: '+str(name))
        result.append(str(name))
    if not result or len(set(s.casefold() for s in result)) != len(result):
        raise ValueError('Missing or ambiguous payload')
    return sorted(result)


def build(src, cfg, payload, icon, compiler, out):
    if not compiler.is_file() or not icon.is_file():
        raise FileNotFoundError('Please check the NSIS compiler and app icon paths.')
    if not payload.is_dir() or out.is_relative_to(payload) or out.exists():
        raise ValueError('Use an existing application folder and a separate new output folder.')
    paths=names(payload)
    # Do not label an old application with a new installer version.
    check_version(payload / cfg['main'], cfg['tag'], None)
    for n in cfg['required']:
        if n not in paths:
            raise FileNotFoundError(n)
    if cfg['marker'].casefold() in (n.casefold() for n in paths):
        raise ValueError('Installation marker already present')
    if max(len(n.encode('utf-16le'))//2 for n in paths)>113:
        raise ValueError('Paths too long for the selected destination limit.')
    folders={str(p) for n in paths for p in Path(n).parents if str(p)!='.'}
    out.mkdir(parents=True)
    gen=out/'generated'
    gen.mkdir()
    docs=[]
    for n in paths:
        docs.append('IfFileExists "$INSTDIR\\'+n+'" 0 +2')
        docs.append('Delete "$INSTDIR\\'+n+'"')
    write(gen/'files.nsh',docs)
    write(gen/'folders.nsh',['RMDir "$INSTDIR\\'+n+'"' for n in sorted(folders,key=lambda x:(-x.count('\\'),x))])
    write(gen/'guard.nsh',['!insertmacro GuardFolder "'+n+'"' for n in sorted(folders,key=lambda x:(x.count('\\'),x))])
    size=sum((payload/n).stat().st_size for n in paths)
    compile_upgrade(gen/'Upgrade.exe', payload, cfg['tag'], size)
    target=out/cfg['installer']
    params=dict(APPICON=icon,GENERATED=gen,PAYLOAD=payload,OUTPUT_INSTALLER_FILE=target,SIZE_KIB=(size+1023)//1024)
    args=[str(compiler),'/NOCONFIG','/NOCD','/INPUTCHARSET','UTF8','/OUTPUTCHARSET','UTF8','/V3','/WX']
    args.extend('/D'+k+'='+str(v) for k,v in params.items())
    args.append(str(src/'setup.nsi'))
    env=os.environ.copy()
    env['TEMP']=env['TMP']=str(gen)
    p=subprocess.run(args,cwd=gen,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (out/'build.log').write_bytes(p.stdout)
    if p.returncode or not target.is_file():
        raise RuntimeError(p.stdout.decode('utf-8',errors='replace')[-2500:])
    check_version(target, cfg['tag'], cfg['title'])
    print(target.name,len(paths),'files',target.stat().st_size,'bytes',filehash(target),flush=True)
    return target



def compile_upgrade(output, payload, version, size):
    import importlib.util
    here = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location('upgrade', here / 'upgrade.py')
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    engine.build_upgrade(output, here / 'previous.json', payload, version, (size + 1023) // 1024)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--makensis',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--payload',type=Path)
    ap.add_argument('--seven',type=Path,default=Path('C:/Program Files/7-Zip/7z.exe'))
    args=ap.parse_args()
    out=args.out.resolve()
    if out.exists():raise FileExistsError(out)
    cfg=json.loads((HERE/'product.json').read_text('utf-8-sig'))
    inputs=HERE.parent
    icon=(inputs/cfg['icon']).resolve()
    app=inputs/cfg['installer']
    if args.payload:
        payload=args.payload.resolve()
        if out.is_relative_to(payload):raise ValueError('Choose an output folder outside the input folder.')
    else:
        if filehash(app)!=cfg['installer_sha256']:raise ValueError('Unexpected source installer.')
        payload=out/'payload'
        payload.mkdir(parents=True)
        subprocess.run([str(args.seven.resolve()),'x','-bd','-bso0','-aos','-o'+str(payload),
                        str(app),'-x!$PLUGINSDIR','-x!Uninstall.exe'],check=True)
        actual={n:filehash(payload/n) for n in names(payload)}
        if actual!=cfg['files']:raise ValueError('7-Zip readback does not match the release file list.')
    build(HERE,cfg,payload,icon,args.makensis.resolve(),out/'installer')


if __name__=='__main__':
    main()
