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
}


def _version(value):
    if not re.fullmatch(r'v(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}', value, re.ASCII):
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


def load_sources(previous):
    """Reconstruct every supported release from a fixed base and checked deltas."""
    base = json.loads(previous.read_text('utf-8-sig'), object_pairs_hook=_unique)
    history = json.loads(previous.with_name('upgrade-history.json').read_text('utf-8-sig'),
                         object_pairs_hook=_unique)
    if (base['id'] not in _PRODUCTS or history['base'] != base['version'] or
            base['id'] != history['id']):
        raise ValueError('Wrong upgrade history base')
    result = {}
    for version, record in history['releases'].items():
        _version(version)
        if not re.fullmatch('[0-9a-f]{64}', record['setup_sha256']):
            raise ValueError('Missing or invalid source installer hash: ' + version)
        files = base['files'].copy()
        for name, change in record['changes'].items():
            if change is None:
                if name not in files:
                    raise ValueError('Removed file is not in base: ' + name)
                del files[name]
            else:
                files[name] = change
        if inventory_digest(files) != record['inventory_sha256']:
            raise ValueError('Incorrect reconstructed inventory: ' + version)
        if version == base['version'] and record['changes']:
            raise ValueError('Base release cannot have overrides')
        if any('\\' in path for path in files):
            raise ValueError('Use forward slashes in release inventories')
        _index(files.items())
        result[version] = dict(id=base['id'], version=version, files=files)
    if base['version'] not in result:
        raise ValueError('Missing base release')
    return result


def inventory_digest(files):
    encoded = json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def check_coverage(sources, version, changelog):
    """Never silently ship a wizard missing a previously released upgrade path."""
    releases = re.findall(r'^## \[(v[0-9]+\.[0-9]+\.[0-9]+)\]', changelog, re.M)
    if not releases or releases[0] != version or len(set(releases)) != len(releases):
        raise ValueError('Check the target version and release headings in CHANGELOG.md')
    missing = set(releases[1:]) - sources.keys()
    if missing:
        raise ValueError('Register the published installers for: ' + ', '.join(sorted(missing)))
    if sources.keys() - set(releases[1:]):
        raise ValueError('Unexpected source version or non-upgrade in upgrade history')


def check_target(sources, version, setup):
    """Keep the source product, the packaged version and the wizard in sync."""
    _version(version)
    cfg = json.loads((setup / 'product.json').read_text('utf-8-sig'), object_pairs_hook=_unique)
    product = cfg['slug']
    if any(source['id'] != product for source in sources.values()):
        raise ValueError('Upgrade inventory belongs to another product')
    title, launcher = _PRODUCTS[product]
    filever = version[1:] + '.0'
    if (cfg['tag'] != version or cfg['version'] != version[1:] or cfg['filever'] != filever or
            cfg['main'] != launcher or cfg['title'] != title or
            not cfg['installer'].endswith(f'-{version}-Setup-x64.exe')):
        raise ValueError('Check installer/product.json against the target product and version')
    wizard = (setup / 'setup.nsi').read_text('utf-8-sig').splitlines()
    for key, value in (('VER', version), ('PRODUCT', title), ('LAUNCHER', launcher),
                       ('MARK_ID', f'LocalApps.{product}.1'), ('RELEASE', cfg['date'])):
        if f'!define {key} "{value}"' not in wizard:
            raise ValueError('Mismatched setup.nsi value: ' + key)
    if f'VIProductVersion "{filever}"' not in wizard:
        raise ValueError('Mismatched Windows setup version')


def _inventory(spec, payload_files, version, size_kib):
    product = spec['id']
    title, launcher = _PRODUCTS[product]
    if _version(version) <= _version(spec['version']) or not 0 < int(size_kib) < 2**31:
        raise ValueError('Expected a newer version and valid package size')
    old = _index(spec['files'].items())
    new = payload_files.copy()
    marker = '.' + product + '-nsis.ini'
    if launcher.casefold() not in old or launcher.casefold() not in new:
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


def build_upgrade(out, previous, payload, version, size_kib):
    """Compile the exact same release set into the wizard and its offline helper."""
    out = Path(out).resolve()
    if out.exists():
        raise FileExistsError(out)
    previous = Path(previous).resolve()
    sources = load_sources(previous)
    setup = previous.parent
    check_target(sources, version, setup)
    check_coverage(sources, version, (setup.parent / 'CHANGELOG.md').read_text('utf-8-sig'))
    versions = sorted(sources, key=_version)
    payload_files = _index(_files(Path(payload)))
    compiler = Path(os.environ['SystemRoot']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    if not compiler.is_file():
        raise FileNotFoundError(compiler)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as work:
        work = Path(work)
        shutil.copyfile(Path(__file__).with_name('Upgrade.cs'), work / 'Upgrade.cs')
        args = [str(compiler), '/nologo', '/noconfig', '/target:winexe', '/platform:x64',
                '/optimize+', '/debug-', '/codepage:65001', '/warnaserror+', '/out:Upgrade.exe',
                '/reference:System.dll', '/reference:System.Core.dll']
        for old in versions:
            content = _inventory(sources[old], payload_files, version, size_kib)
            member = 'inventory-' + old + '.txt'
            (work / member).write_text(content, encoding='utf-8')
            args.append('/resource:' + member + ',Upgrade.Inventory.' + old)
        args.append('Upgrade.cs')
        subprocess.run(args, check=True, cwd=work, env=dict(os.environ, TEMP=str(work), TMP=str(work)))
        nsis = ['!define UPGRADE_SOURCES "' + ', '.join(versions) + '"', '!macro CheckUpgradeSource']
        nsis.extend('    StrCmpS $PreviousVersion "' + old + '" recognized' for old in versions)
        nsis.extend(['    Goto unsupported', '    recognized:', '!macroend', ''])
        (out.parent / 'supported.nsh').write_text('\n'.join(nsis), encoding='utf-8-sig')
        (work / 'Upgrade.exe').rename(out)
    return out
