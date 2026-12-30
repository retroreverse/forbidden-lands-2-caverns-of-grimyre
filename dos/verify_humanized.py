"""Regenerate and check the presentation contract and the complete DLL, without patches.

    python3 verify_humanized.py --clean
    python3 -m unittest test_humanized.py
"""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'gen'))
import names

TARGET_SHA256 = '436b1963fa3b8a451d2bd4f8706c2399ddb765fe5759df4cc56c892e36f46a2b'
PLACEHOLDER = r'\b(?:sub_\w+|d\d+_\w+|[sg]_\w+|loc_\w+|arg[12]|unk_0x\w+)\b'
QUOTED = r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\''


def code_only(text):
    return re.sub(QUOTED, ' ', text, flags=re.S)


def audit_sources():
    paths = sorted(HERE.glob('[GD][0-9][0-9].C')) + [HERE / 'GRIMYRE.H']
    assert len(paths) == 24, 'missing generated translation units'
    whole = '\n'.join(p.read_text(encoding='latin1') for p in paths)
    code = code_only(whole)
    assert not re.search(PLACEHOLDER, code), 'placeholder returned to active C'
    assert not re.search(r'\b(?:asm|__asm|__emit__)\b', code), 'inline machine code'
    assert not re.search(r'(?:\b0x[0-9a-fA-F]{2}\s*,\s*){2}0x[0-9a-fA-F]{2}\b', code), 'raw byte run'
    addresses = re.findall(r'Original address: ([0-9A-F]{2}):([0-9A-F]{4})\.', whole)
    expected = json.loads((HERE / 'FUNCTIONS.JSON').read_text())
    assert len(addresses) == len(set(addresses)) == len(expected) == 320
    assert {(int(s, 16), int(o, 16)) for s, o in addresses} == {tuple(a) for a in expected.values()}
    for line in whole.splitlines():
        if re.search(r'\bgoto\s+\w+;', code_only(line)):
            assert '(sic)' in line, 'unexplained shared branch'
    header = (HERE / 'GRIMYRE.H').read_text()
    for line in header.splitlines():
        if line.startswith('    ') and ';' in line.split('/*')[0]:
            assert re.search(r'/\* \+0x[0-9A-F]+\b', line), 'missing member offset'
    identifiers = list(names.SYMBOLS.values())
    assert len(set(n[:31] for n in identifiers)) == len(identifiers), 'Borland identifier collision'
    assert all(len(n) <= 31 for n in identifiers), 'Borland identifier exceeds 31 significant characters'
    print('Source audit: 0 placeholders; 320 addressed comments;', len(re.findall(r'\bgoto\b', code)), 'documented gotos')


def main():
    if '--clean' in sys.argv:
        for pattern in ('G[0-9][0-9].C', 'D[0-9][0-9].C', '*.OBJ', 'CPTGRIM.DLL', 'CPTGRIM.MAP'):
            for path in HERE.glob(pattern):
                path.unlink()
        subprocess.run([sys.executable, str(HERE / 'build.py')], cwd=HERE, check=True)
    audit_sources()
    reference = HERE.parent / 'linux/original/CPTGRIM.DLL'
    subprocess.run(['cmp', '-s', str(HERE / 'CPTGRIM.DLL'), str(reference)], check=True)
    digest = hashlib.sha256((HERE / 'CPTGRIM.DLL').read_bytes()).hexdigest()
    assert digest == TARGET_SHA256
    result = subprocess.run([sys.executable, str(HERE / 'fdiff.py')], cwd=HERE, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == '0 of 320 functions differ in size or bytes', 'function comparison failed'
    print(result.stdout.strip())
    print('cmp -s: exit 0; SHA-256:', digest)


if __name__ == '__main__':
    main()
