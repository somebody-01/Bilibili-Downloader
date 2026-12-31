"""Register a verified, published Windows installer for future in-place upgrades."""

import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import upgrade


def check_version(program, version, title):
    """Read PE metadata without running the old installer or the application."""
    api = ctypes.WinDLL('version.dll', use_last_error=True)
    size = api.GetFileVersionInfoSizeW(str(program), None)
    if not size:
        raise ValueError(f'Missing version resource: {program}')
    blob = ctypes.create_string_buffer(size)
    if not api.GetFileVersionInfoW(str(program), 0, size, blob):
        raise ctypes.WinError(ctypes.get_last_error())
    data, length = ctypes.c_void_p(), ctypes.c_uint()
    if not api.VerQueryValueW(blob, '\\', ctypes.byref(data), ctypes.byref(length)) or length.value < 16:
        raise ValueError(f'Invalid file version: {program}')
    info = ctypes.cast(data, ctypes.POINTER(ctypes.c_uint32))
    found = (info[2] >> 16, info[2] & 65535, info[3] >> 16, info[3] & 65535)
    if info[0] != 0xFEEF04BD or found != (*upgrade._version(version), 0):
        raise ValueError(f'{program} does not match {version}')
    if title is None:
        return
    if not api.VerQueryValueW(blob, r'\VarFileInfo\Translation', ctypes.byref(data), ctypes.byref(length)) or length.value < 4:
        raise ValueError(f'Missing product metadata: {program}')
    translation = ctypes.cast(data, ctypes.POINTER(ctypes.c_uint16))
    key = fr'\StringFileInfo\{translation[0]:04x}{translation[1]:04x}\ProductName'
    if not api.VerQueryValueW(blob, key, ctypes.byref(data), ctypes.byref(length)) or \
            ctypes.wstring_at(data, length.value).rstrip('\0') != title:
        raise ValueError(f'Wrong product: {program}')


def register(base, history, version, setup_sha256, folder):
    upgrade._version(version)
    if base['id'] != history['id'] or base['version'] != history['base']:
        raise ValueError('History must use the same product and fixed base')
    files = {name.replace('\\', '/'): digest for name, digest in upgrade._files(folder)
             if not name.startswith('$PLUGINSDIR\\')}
    indexed = upgrade._index(files.items())
    launcher = upgrade._PRODUCTS[base['id']][1]
    if not {launcher.casefold(), 'uninstall.exe'} <= indexed.keys():
        raise ValueError('Incomplete installer')
    if version == base['version'] and files != base['files']:
        raise ValueError('The fixed base differs from the published installer')
    changes = {name: files.get(name) for name in sorted(files.keys() | base['files'].keys())
               if files.get(name) != base['files'].get(name)}
    record = dict(setup_sha256=setup_sha256, inventory_sha256=upgrade.inventory_digest(files), changes=changes)
    if history['releases'].setdefault(version, record) != record:
        raise ValueError('Refusing to replace an existing release inventory: ' + version)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', required=True)
    parser.add_argument('--setup', type=Path, required=True)
    parser.add_argument('--sha256', required=True, help='SHA-256 from the published SHA256SUMS.txt')
    parser.add_argument('--seven', type=Path, default=Path('C:/Program Files/7-Zip/7z.exe'))
    args = parser.parse_args()
    with args.setup.open('rb') as src:
        digest = hashlib.file_digest(src, 'sha256').hexdigest()
    if digest != args.sha256.lower():
        raise ValueError('Installer hash mismatch')
    here = Path(__file__).resolve().parent
    cfg = json.loads((here / 'product.json').read_text('utf-8-sig'), object_pairs_hook=upgrade._unique)
    expected = cfg['installer'].replace('-' + cfg['tag'] + '-', '-' + args.version + '-')
    if args.setup.name != expected:
        raise ValueError('Expected the published installer filename: ' + expected)
    check_version(args.setup, args.version, upgrade._PRODUCTS[cfg['slug']][0])
    previous = here / 'previous.json'
    history_file = here / 'upgrade-history.json'
    upgrade.load_sources(previous)
    base = json.loads(previous.read_text('utf-8-sig'))
    history = json.loads(history_file.read_text('utf-8-sig'))
    if base['id'] != cfg['slug']:
        raise ValueError('Upgrade history belongs to another product')
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run([args.seven, 'x', '-o' + folder, args.setup, '-bd', '-aos'], check=True)
        register(base, history, args.version, digest, Path(folder))
    history_file.write_text(json.dumps(history, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
