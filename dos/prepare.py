"""Generate the whole-DLL build inputs for CPTGRIM.DLL in build/whole-dll/.

    python3 build/whole-dll/prepare.py

Writes G01.C .. G10.C (one per original object: its functions in address order, from the
verified shards, with the records of GRIMYRE.H and the names of gen/names.py), D11.C .. D22.C (the twelve module data segments as C initialisers),
CPTGRIM.DEF, the kernel import DEFs, BUILD.LNK and RUN.BAT.  src/ and build/partNN are only read.
"""
import os
import json, re, shutil, sys
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('RETRO_WORKSPACE', '.'))
sys.path.insert(0, str(HERE / 'gen'))
import wholedll

DEDOS = Path(os.environ.get('RETRO_WORKSPACE', '.'))
SDK = DEDOS / 'research/wg200-patches/work/base200/src'
BCINC = DEDOS / 'toolchains/bc30/INCLUDE'
FL = ROOT.parent / 'forgejo-byte-exact/Forbidden_Lands/SRC'       # read-only: kernel import DEFs
DLL = ROOT / 'build/linux/original/CPTGRIM.DLL'
SHA = '436b1963fa3b8a451d2bd4f8706c2399ddb765fe5759df4cc56c892e36f46a2b'
FLAGS = '-c -ml -2 -O -k- -W-'


class Project:
    src = ROOT / 'src'
    dll = DLL
    out = HERE
    shards = [f'part{n:02}' for n in range(1, 15)]
    sdk_headers = {'gcomm.h', 'majorbbs.h', 'grimyre.h'}
    guards = []
    extra_symbols = {}
    extra_functions = {}
    always_rename = []
    pre_include = ['#define TSC_C 1']
    reset_pragmas = ['#pragma option -a- -Od -O']
    reset_align = ['#pragma option -a-']
    functions_unaligned = True
    flag_members = {'d18_003a': (0x1a,)}      # tested bit by bit: written in hexadecimal
    # original objects in link order: code (segment, start, end) and the data segment each loads
    objects = [
        dict(name='G01', code=(1, 0x069C, 0x1867), data=11, dname='D11'),
        dict(name='G02', code=(2, 0, 0x39BB), data=12, dname='D12'),
        dict(name='G03', code=(3, 0, 0x7CE8), data=13, dname='D13'),
        dict(name='G04', code=(4, 0, 0xCB2C), data=14, dname='D14'),
        dict(name='G05', code=(5, 0, 0x85EE), data=15, dname='D15'),
        dict(name='G06', code=(6, 0, 0x1F49), data=16, dname='D16'),
        dict(name='G07', code=(7, 0, 0x1821), data=17, dname='D17'),
        # the monster table (18:003A, 129 records) and the current-monster pointer (18:0E56) are
        # reached through a segment load by their own object: it names them before it defines them
        dict(name='G08', code=(8, 0, 0x3013), data=18, dname='D18', own_end=0x0E5A, own_static_end=0x003A, own_far_from=0x003A,
             own_spans=[(0x003A, 0x0E56)]),
        dict(name='G09', code=(9, 0, 0x1B6A), data=19, dname='D19'),
        dict(name='G20', code=None, data=20, dname='D20'),
        dict(name='G21', code=(9, 0x1B6A, 0x1B72), data=21, dname='D21'),
        dict(name='G10', code=(10, 0, 0x4787), data=22, dname='D22'),
    ]

    def __init__(self):
        assert sha256(DLL.read_bytes()).hexdigest() == SHA
        sh = json.loads((ROOT / 'shards.json').read_text())
        self.ranges = [(s['id'], r['segment'], r['start'], r['end']) for s in sh['shards'] for r in s['ranges']]
        self.imports = {}
        for mod, f in (('MAJORBBS', 'MAJORBBS.DEF'), ('GALGSBL', 'GALGSBL.DEF'), ('GALMSG', 'GALMSG.DEF')):
            for m in re.finditer(r'^\s+(\S+)\s+@(\d+)', (FL / f).read_text(), flags=re.M):
                self.imports[(mod, int(m.group(2)))] = m.group(1)
        self.header_text = '\n'.join(p.read_text(encoding='latin1') for d in (SDK, BCINC) for p in sorted(d.glob('*.[hH]')))
        self.game_include = 'grimyre.h'
        self.game_header = (HERE / 'GRIMYRE.H').read_text()
        self.header_words = set(re.findall(r'[A-Za-z_]\w*', self.header_text))
        self.header_text = self.game_header + self.header_text       # the game's records first
        self.sdk_typenames = set(re.findall(r'\b([A-Z][A-Z0-9_]{2,})\b', self.header_text)) | {'FILE', 'size_t'}

    def include_dirs(self, sid):
        return [self.src, ROOT / 'build' / sid]

    def owner(self, seg, off):
        for sid, s, a, b in self.ranges:
            if s == seg and a <= off < b: return sid
        return None

    def in_object(self, obj, seg, off):
        c = obj['code']
        return c is not None and c[0] == seg and c[1] <= off < c[2]

    def defines(self, sid, obj):
        return {}

    def import_name(self, module, ordinal):
        name = self.imports[(module, ordinal)]
        assert name.startswith('_')
        return name[1:].lower()

    def known_sdk(self, name):
        return name in self.header_words


def segopts(o):
    n = o['name']
    # one data segment per object, as the original's huge-model objects have: the uninitialised
    # and far-data segments carry the same name, so nothing is padded between them
    return (f'-zC{n}_TEXT -zR{n}_DATA -zTFAR_DATA -zS{n}_GRP -zD{n}_DATA -zG{n}_GRP -zBFAR_DATA\n'
            f'-zE{n}_DATA -zFFAR_DATA -zH{n}_GRP')


def main():
    p = Project()
    for stale in list(HERE.glob('G[0-9][0-9].C')) + list(HERE.glob('D[0-9][0-9].C')): stale.unlink()
    g = wholedll.Generator(p)
    report = g.run()
    for r in report: print(r)
    print(f'{len(g.log)} notes in GENERATE.LOG')
    rep = getattr(g, 'data_report', [])
    if rep:
        # what the data units are made of (per unit in DATA.LOG)
        at = next(i for i, l in enumerate(rep) if l.startswith('all data units'))
        for l in rep[at:]:
            if not l: break
            print(l)
    for f in ('MAJORBBS.DEF', 'GALGSBL.DEF', 'GALMSG.DEF'): shutil.copyfile(FL / f, HERE / f)
    crlf = lambda s: s.replace('\n', '\r\n')
    (HERE / 'CPTGRIM.DEF').write_bytes(crlf(
        "; CPTGRIM.DLL\nLIBRARY CPTGRIM\nPROTMODE\nDESCRIPTION 'CPTGRIM.DLL'\nEXPORTS\n"
        "     BCC286_EXE\n     _INIT__GRIM\n").encode())
    bat = ['@echo off']
    objs = []
    for o in p.objects:
        # one options file per object: the DOS command line is too short for the segment names
        (HERE / f'{o["name"]}.CFG').write_bytes(crlf(f'{FLAGS}\n{segopts(o)}\n-Ib:\\include -Is:\\\n').encode())
        if o['code'] is not None:
            bat.append(f'b:\\bin\\bcc @{o["name"]}.CFG {o["name"]}.C > {o["name"]}.LOG')
            objs.append(o['name'])
        bat.append(f'b:\\bin\\bcc @{o["name"]}.CFG {o["dname"]}.C > {o["dname"]}.LOG')
        objs.append(o['dname'])
    bat += ['b:\\bin\\implib GALIMP.LIB MAJORBBS.DEF > IMPLIB.LOG',
            'b:\\bin\\implib MSGIMP.LIB GALMSG.DEF >> IMPLIB.LOG',
            'b:\\bin\\implib GSBLIMP.LIB GALGSBL.DEF >> IMPLIB.LOG',
            'b:\\bin\\tlink @BUILD.LNK > LINK.LOG',
            'if errorlevel 1 goto failed', 'echo 0 > LINK.RC', 'goto done',
            ':failed', 'echo 1 > LINK.RC', ':done', 'exit']
    (HERE / 'RUN.BAT').write_bytes(crlf('\n'.join(bat) + '\n').encode())
    lnk = 'p:\\bc3\\lib\\c0phdll p:\\bc3\\lib\\fpdmy +\n' + ' +\n'.join(objs) + '\nCPTGRIM.DLL\nCPTGRIM.MAP /m\n' \
          'p:\\bc3\\lib\\phapi b:\\lib\\mathh GALIMP MSGIMP GSBLIMP /Twd /s /n\nCPTGRIM.DEF\n'
    (HERE / 'BUILD.LNK').write_bytes(crlf(lnk).encode())


if __name__ == '__main__':
    main()
