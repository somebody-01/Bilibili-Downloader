"""Build the offline, single-product upgrade helper used by the NSIS wizard."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


# The build selects one identity. No product, registry path or file list is
# accepted from command-line arguments at installation time.
_PRODUCTS = {
    'BUPTRunSimulator': ('北邮校园跑模拟器', '北邮校园跑模拟器.exe'),
    'BilibiliDownloader': ('B站下载器', 'b站downloader.exe'),
    'Xiaomi14ProInput': ('小米笔记本 14 Pro 2026 键盘触控板开关', '小米笔记本14pro_2026键盘触控板关闭与启动程序.exe'),
    'XournalPP-Personal': ('Xournal++ Personal', r'bin\XournalPP-Personal.exe'),
}


def _version(value):
    if not re.fullmatch(r'v\d+\.\d+\.\d+', value, re.ASCII):
        raise ValueError('Invalid release version')
    return tuple(map(int, value[1:].split('.')))


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('Duplicate key in inventory: ' + key)
        result[key] = value
    return result


def _relative(name):
    name = name.replace('/', '\\')
    for part in name.split('\\'):
        if not part or part.endswith((' ', '.')) or re.search(r'[\x00-\x1f<>:"|?*]', part):
            raise ValueError('Invalid inventory path: ' + name)
        if re.fullmatch(r'CON|PRN|AUX|NUL|(?:COM|LPT)[0-9¹²³]', part.split('.')[0].rstrip(), re.I):
            raise ValueError('Reserved inventory path: ' + name)
    return name


def _files(folder, prefix=''):
    if not folder.is_dir() or folder.lstat().st_file_attributes & 0x400:
        raise ValueError('Invalid input directory: ' + str(folder))
    for child in folder.iterdir():
        if child.lstat().st_file_attributes & 0x400:
            raise ValueError('Unexpected link in payload: ' + str(child))
        if child.is_dir():
            yield from _files(child, prefix + child.name + '\\')
        else:
            with child.open('rb') as stream:
                digest = hashlib.sha256()
                for block in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(block)
            yield prefix + child.name, digest.hexdigest()


def _index(items):
    result = {}
    for path, digest in items:
        name = _relative(path)
        key = name.casefold()
        if key in result or not re.fullmatch('[0-9a-fA-F]{64}', digest):
            raise ValueError('Invalid or ambiguous inventory entry: ' + name)
        result[key] = (name, digest.lower())
    return result


def _inventory(previous, payload, version, size_kib, defaults):
    spec = json.loads(previous.read_text('utf-8-sig'), object_pairs_hook=_unique)
    product = spec['id']
    title, launcher = _PRODUCTS[product]
    personal = product == 'XournalPP-Personal'
    if _version(version) <= _version(spec['version']) or not 0 < int(size_kib) < 2**31:
        raise ValueError('Expected a newer version and valid package size')
    if personal != (defaults is not None):
        raise ValueError('Only Xournal++ Personal requires a separate presets folder')
    old = _index(spec['files'].items())
    files = list(_files(payload))
    if personal:
        files.extend(_files(Path(defaults), 'personal-defaults\\'))
    new = _index(files)
    marker = '.xopp-personal-install.ini' if personal else '.' + product + '-nsis.ini'
    required = [launcher]
    if personal:
        required.extend([r'bin\xournalpp.exe', r'personal-defaults\settings.xml'])
    if any(k.casefold() not in old or k.casefold() not in new for k in required):
        raise ValueError('Incomplete application inventory')
    if marker.casefold() in old or marker.casefold() in new or 'uninstall.exe' in new:
        raise ValueError('Installation metadata must not be included in the payload')
    # NSIS generates the new uninstaller at run time. The old hash is taken
    # from the previous release installed by its own wizard.
    if 'uninstall.exe' not in old:
        raise ValueError('Missing previous installed Uninstall.exe hash')
    new['uninstall.exe'] = ('Uninstall.exe', '*')
    rows = ['\t'.join([product, title, launcher, spec['version'], version, str(int(size_kib))])]
    for key in sorted(old.keys() | new.keys()):
        name = new[key][0] if key in new else old[key][0]
        rows.append('\t'.join([old.get(key, ('', '-'))[1], new.get(key, ('', '-'))[1], name]))
    return '\n'.join(rows) + '\n'


def build_upgrade(out, previous, payload, version, size_kib, defaults=None):
    """Embed both inventories and compile with the Windows .NET Framework compiler."""
    out = Path(out).resolve()
    if out.exists():
        raise FileExistsError(out)
    content = _inventory(Path(previous), Path(payload), version, size_kib, defaults)
    compiler = Path(os.environ['SystemRoot']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    if not compiler.is_file():
        raise FileNotFoundError(compiler)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as work:
        work = Path(work)
        (work / 'inventory.txt').write_text(content, encoding='utf-8')
        shutil.copyfile(Path(__file__).with_name('Upgrade.cs'), work / 'Upgrade.cs')
        args = [str(compiler), '/nologo', '/noconfig', '/target:winexe', '/platform:x64',
                '/optimize+', '/debug-', '/codepage:65001', '/warnaserror+', '/out:Upgrade.exe',
                '/reference:System.dll', '/reference:System.Core.dll',
                '/resource:inventory.txt,Upgrade.Inventory', 'Upgrade.cs']
        subprocess.run(args, check=True, cwd=work, env=dict(os.environ, TEMP=str(work), TMP=str(work)))
        (work / 'Upgrade.exe').rename(out)
    return out
