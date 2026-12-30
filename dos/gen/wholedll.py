"""Generate whole-DLL build sources from verified function-level shards.

The shards (src/partNN.c) each compile on their own and reproduce their functions of the
original DLL, but they are not link inputs: functions are not in address order, shards repeat
each other's functions for context, every shard has its own names and types for the same
address, and no data is defined.

This generator writes, for every original object (one code range + its data segment):

  * one C translation unit with that object's functions, once each, in address order, taken
    token for token from the shards.  A name a shard declares for a module address becomes a
    cast of the address's one canonical symbol to the shard's own declared type
    (`(*(name__pNN *)&d13_04f9)`), so differently typed views can share a translation unit and
    the compiler still sees the shard's types.
  * one C translation unit that defines the data segment: the original bytes as initialised
    arrays, cut at every address the code names and at every pointer, pointers written as
    initialisers that name their target.

Before that, gen/records.py writes every record access of the shards with the records of the game's
header (GRIMYRE.H), and after it `finish` gives the objects and functions the names of gen/names.py.

Only C is generated.  Nothing is assembled, emitted or patched.
"""
import json, re, struct, sys, collections
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from csplit import split, tokens
import cdecl
import datafmt
import records, names, style
from cdecl import Decl, sig


# ----------------------------------------------------------------------------- NE reader
class NE:
    WIDTH = {0: 1, 2: 2, 3: 4, 5: 2, 11: 6, 13: 4}

    def __init__(self, path):
        b = self.b = Path(path).read_bytes()
        u = lambda p: struct.unpack_from('<H', b, p)[0]
        h = self.h = struct.unpack_from('<I', b, 60)[0]
        assert b[h:h + 2] == b'NE'
        w = lambda p: u(h + p)
        pas = lambda p: b[p + 1:p + 1 + b[p]].decode('latin1')
        self.shift = w(0x32)
        self.mods = [pas(h + w(0x2a) + u(h + w(0x28) + i * 2)) for i in range(w(0x1e))]
        self.entries = {}; p = h + w(4); ordinal = 1
        while b[p]:
            count, seg = b[p], b[p + 1]; p += 2
            if not seg: ordinal += count; continue
            for _ in range(count):
                if seg == 255: es = b[p + 3]; off = u(p + 4); p += 6
                else: es = seg; off = u(p + 1); p += 3
                self.entries[ordinal] = (es, off); ordinal += 1
        self.names = []
        for start in (h + w(0x26), struct.unpack_from('<I', b, h + 0x2c)[0]):
            p = start
            while b[p]:
                s = pas(p); p += 1 + b[p]; self.names.append((s, u(p))); p += 2
        self.segs = []; self.rels = []
        for i in range(w(0x1c)):
            sector, length, flags, alloc = struct.unpack_from('<4H', b, h + w(0x22) + 8 * i)
            start = sector << self.shift; size = (length or 65536) if sector else 0
            self.segs.append(dict(n=i + 1, start=start, size=size, flags=flags, alloc=alloc,
                                  code=not flags & 1, data=b[start:start + size]))
            nrel = 0
            if flags & 0x100 and sector:
                p = start + size; nrel = u(p); p += 2
                for _ in range(nrel):
                    typ, fl, src, a, t = struct.unpack_from('<BBHHH', b, p); p += 8
                    kind = fl & 3
                    if kind == 0:
                        target = ('int',) + (self.entries[t] if a & 255 == 255 else (a & 255, t))
                    elif kind == 1: target = ('imp', self.mods[a - 1], t)
                    elif kind == 2: target = ('impname', self.mods[a - 1], pas(h + w(0x2a) + t))
                    else: target = ('os', a, t)
                    at = src; seen = set()
                    while True:
                        assert at not in seen
                        seen.add(at)
                        self.rels.append(dict(seg=i + 1, off=at, type=typ & 15, add=bool(fl & 4), target=target))
                        if fl & 4: break
                        nxt = u(start + at)
                        if nxt == 0xffff: break
                        at = nxt
            self.segs[-1]['nrel'] = nrel


# ----------------------------------------------------------------------------- shards
def strip_comments(t):
    return re.sub(r'/\*.*?\*/', ' ', t, flags=re.S)


def eval_conditionals(src, defines):
    """Resolve #if/#ifdef/#ifndef/#else/#endif whose condition only uses names in `defines`
    (or `defined`-ness of them); other conditionals are an error."""
    out = []; stack = []
    for line in src.split('\n'):
        s = line.strip()
        m = re.match(r'#\s*(if|ifdef|ifndef|elif|else|endif)\b(.*)', s)
        if not m:
            if all(stack): out.append(line)
            else: out.append('')
            continue
        d, rest = m.group(1), strip_comments(m.group(2)).strip()
        if d == 'ifdef': stack.append(rest in defines)
        elif d == 'ifndef': stack.append(rest not in defines)
        elif d == 'if':
            expr = re.sub(r'defined\s*\(?\s*(\w+)\s*\)?', lambda k: str(int(k.group(1) in defines)), rest)
            expr = re.sub(r'\b[A-Za-z_]\w*\b', lambda k: str(defines.get(k.group(0), 0)), expr)
            expr = expr.replace('||', ' or ').replace('&&', ' and ').replace('!', ' not ').replace(' not =', '!=')
            stack.append(bool(eval(expr, {'__builtins__': {}})))
        elif d == 'else': stack[-1] = not stack[-1]
        elif d == 'endif': stack.pop()
        else: raise ValueError(line)
        out.append('')
    assert not stack
    return '\n'.join(out)


class Shard:
    def __init__(self, proj, sid, defines=None):
        self.proj = proj; self.id = sid; self.tag = sid.replace('part', 'p')
        src = (proj.src / f'{sid}.c').read_text(encoding='latin1').replace('\r\n', '\n')
        self.map = json.loads((proj.src / f'{sid}_map.json').read_text())
        self.includes = []; self.sdk_renames = []

        def inline(text, depth=0):
            def rep(m):
                name = m.group(2)
                if m.group(1) == '<' or name.lower() in proj.sdk_headers:
                    inc = f'#include {m.group(1)}{name}{">" if m.group(1) == "<" else chr(34)}'
                    if inc not in self.includes: self.includes.append(inc)
                    return ''
                for d in proj.include_dirs(sid):
                    if (d / name).exists():
                        t = (d / name).read_text(encoding='latin1').replace('\r\n', '\n')
                        if name in self._seen: return ''
                        self._seen.add(name)
                        return inline(t, depth + 1)
                raise FileNotFoundError(name)
            return re.sub(r'^[ \t]*#[ \t]*include[ \t]*([<"])([^>"]+)[>"][^\n]*$', rep, text, flags=re.M)
        self._seen = set()
        src = inline(src)
        # a record a shard leaves as text bytes, given the members another view of it names
        for old, new in getattr(proj, 'record_types', {}).get(sid, []):
            assert src.count(old) == 1, (sid, old)
            src = src.replace(old, new)
        # include guards and SDK renames are handled per translation unit
        keep = []
        for line in src.split('\n'):
            s = line.strip()
            m = re.match(r'#\s*define\s+(\w+)\s+sdk_(\w+)\s*$', s)
            if m and m.group(1) == m.group(2):
                if m.group(1) not in self.sdk_renames: self.sdk_renames.append(m.group(1))
                keep.append(''); continue
            keep.append(line)
        src = '\n'.join(keep)
        src = re.sub(r'^[ \t]*#[ \t]*undef[ \t]+(' + '|'.join(self.sdk_renames or ['\x00']) + r')[ \t]*$', '', src, flags=re.M)
        self.raw = src
        self.defines = defines

    def parse(self, defines):
        src = eval_conditionals(self.raw, defines)
        self.items = split(src)
        return self


def sym_addr(v):
    if isinstance(v, dict) and 'segment' in v and 'offset' in v: return ('int', v['segment'], v['offset'])
    if isinstance(v, dict) and 'module' in v: return ('imp', v['module'].upper().replace('.DLL', ''), v['ordinal'])
    return None


def far_data(text, d):
    """Is the declared object itself far?  (the modifier just before its name)"""
    before = sig(text[d['a']:d['na']])
    for k, a, b, t in reversed(before):
        if t in ('far', '_far', '__far', 'huge'): return True
        if t in ('near', '_near', '__near'): return False
        if t in cdecl.QUALS: continue
        break
    return False


def shape(d, dd):
    """ptr, array, or the base type words for a plain object."""
    if dd['isfunc']: return 'func'
    after = sig(d.text[dd['nb']:dd['b']]); before = [t[3] for t in sig(d.text[dd['a']:dd['na']]) if t[3] not in cdecl.MODS and t[3] not in cdecl.QUALS]
    if after and after[0][3] == '[': return 'array'
    if after and after[0][3] == ')': return 'ptr'
    if before and before[-1] == '*': return 'ptr'
    return 'obj'


LVALUE_AFTER = re.compile(r'\s*(=[^=]|\+=|-=|\*=|/=|%=|&=|\|=|\^=|<<=|>>=|\+\+|--)')
LVALUE_BEFORE = re.compile(r'(\+\+|--|(?<![&\w)\]])\s*&)\s*$')


OPT_RE = re.compile(r'#\s*pragma\s+option\b(.*)')


class Generator:
    def __init__(self, proj):
        self.p = proj
        self.ne = NE(proj.dll)
        self.log = []

    def note(self, *a):
        self.log.append(' '.join(str(x) for x in a))

    # ---- shard analysis for one preprocessor setting
    def analyse(self, sh):
        p = self.p
        sh.typedefs = set(); sh.tags = set(); sh.enums = set()
        sh.aliases = {}      # name -> dict(kind='data'|'func', addr, far, typedef_text, canonical)
        sh.funcs = {}        # name -> dict(addr, head, text, owned, opts)
        sh.declstream = []   # (kind, text) to emit in the declaration section
        sh.own_protos = []
        sh.unmapped = set()
        sh.typedef_decl = {}
        opts = []            # pragma option lines seen so far
        symbols = {k[1:] if k.startswith('_') else k: sym_addr(v) for k, v in sh.map['symbols'].items()}
        symbols.update(p.extra_symbols.get(sh.id, {}))
        for it in sh.items:
            kind, text = it[0], it[1]
            if kind == 'ws': continue
            if kind == 'pp':
                s = strip_comments(text).strip()
                m = OPT_RE.match(s)
                if m:
                    opts.append(s)
                    flags = m.group(1).split()
                    if all(f in ('-a', '-a-', '-a1', '-a2') for f in flags): sh.declstream.append(('pp', s))
                    continue
                if re.match(r'#\s*pragma\s+codeseg\b', s): continue
                if re.match(r'#\s*pragma\s+pack\b', s): opts.append(s); sh.declstream.append(('pp', s)); continue
                if re.match(r'#\s*pragma\s+warn\b', s): sh.declstream.append(('pp', s)); continue
                if re.match(r'#\s*(define|undef)\b', s): sh.declstream.append(('macro', text)); continue
                raise ValueError(f'{sh.id}: unhandled preprocessor line {s!r}')
            if kind == 'func':
                name, head = it[2], it[3]
                addr = symbols.get(name)
                if addr is None or addr[0] != 'int':
                    raise ValueError(f'{sh.id}: function {name} has no module address in the map')
                owned = p.owner(addr[1], addr[2]) == sh.id
                if name in sh.funcs and sh.funcs[name]['owned']:
                    raise ValueError(f'{sh.id}: {name} defined twice')
                if owned:
                    sh.funcs[name] = dict(addr=addr, head=head, text=text, owned=True, opts=list(opts))
                    sh.declstream.append(('ownproto', name))
                else:
                    # a context copy: only its type is kept
                    d = Decl(strip_comments(head).strip() + ';')
                    assert len(d.decls) == 1 and d.decls[0]['isfunc'], head
                    self.add_alias(sh, d, d.decls[0], addr, name)
                continue
            # declarations
            clean = strip_comments(text)
            d = Decl(clean)
            for kw, tag in cdecl.all_tagdefs(clean): sh.tags.add(tag)
            for c in cdecl.enum_constants(clean): sh.enums.add(c)
            if 'typedef' in d.storage:
                for dd in d.decls:
                    sh.typedefs.add(dd['name'])
                    sh.typedef_decl[dd['name']] = (d, dd, self.aligned(opts))
                sh.declstream.append(('decl', text)); continue
            if not d.decls:
                sh.declstream.append(('decl', text)); continue
            if any(dd['isfunc'] is False and 'extern' not in d.storage for dd in d.decls):
                raise ValueError(f'{sh.id}: data definition in a shard: {clean.strip()[:80]!r}')
            if len(d.decls) > 1 and d.tagdefs:
                raise ValueError(f'{sh.id}: cannot split {clean.strip()[:80]!r}')
            for dd in d.decls:
                name = dd['name']; addr = symbols.get(name)
                if addr is None:
                    if dd['isfunc'] and p.known_sdk(name):
                        sh.declstream.append(('decl', d.single(dd))); continue
                    # declared (usually by the shared header) but not used by this shard's verifier
                    cands = {a for a in self.global_symbols.get(name, ()) if a}
                    if len(cands) != 1:
                        sh.unmapped.add(name); self.note(f'{sh.id}: {name} is declared but has no address; declaration dropped'); continue
                    addr = next(iter(cands))
                if dd['isfunc'] and addr[0] == 'int' and p.owner(addr[1], addr[2]) == sh.id and self.defined_here(sh, name):
                    sh.declstream.append(('decl', d.single(dd))); continue
                self.add_alias(sh, d, dd, addr, name)

    def defined_here(self, sh, name):
        return any(it[0] == 'func' and it[2] == name for it in sh.items)

    def add_alias(self, sh, d, dd, addr, name):
        tname = f'{name}__{sh.tag}'
        td = d.single(dd, storage='typedef', newname=tname)
        prev = sh.aliases.get(name)
        if prev:
            if prev['addr'] != addr: raise ValueError(f'{sh.id}: {name} declared for two addresses')
            if re.sub(r'\s+', '', prev['td']) == re.sub(r'\s+', '', td): return
            self.note(f'{sh.id}: {name} redeclared; first declaration kept: {prev["td"]}  |  {td}')
            return
        sh.aliases[name] = dict(kind='func' if dd['isfunc'] else 'data', addr=addr, td=td, tname=tname, orig=d.single(dd),
                                far=far_data(d.text, dd) if not dd['isfunc'] else True, name=name, sh=sh,
                                shape=shape(d, dd), mk=lambda new, d=d, dd=dd: d.single(dd, newname=new),
                                mkdef=lambda new, d=d, dd=dd: d.single(dd, storage='', newname=new), d=d, dd=dd)
        sh.declstream.append(('aliasdecl', name))

    # ---- token rewriting
    def rewrite(self, sh, text, shadows=frozenset(), aliases=True, used=None, owners=None, bases=None):
        """Rename the shard's private types and, with aliases, replace the shard's names for
        module addresses.  Without `owners` only the uses are collected."""
        out = []; pos = 0; prev = prev2 = None
        for k, a, b in tokens(text):
            t = text[a:b]
            if k in ('ws', 'comment'): continue
            if k == 'word':
                member = prev == '.' or (prev == '>' and prev2 == '-')
                new = None
                if prev in cdecl.TAGKW:
                    if t in sh.tags: new = f'{sh.tag}_{t}'
                elif not member and t not in shadows:
                    if t in sh.unmapped: raise ValueError(f'{sh.id}: {t} is used but has no address in the map')
                    if t in sh.typedefs or t in sh.enums: new = f'{sh.tag}_{t}'
                    elif aliases and t in sh.aliases:
                        al = sh.aliases[t]
                        base, delta = self.locate(al, bases)
                        if delta:
                            canon = self.canonical(base)
                            if used is not None: used.setdefault(canon, []).append(self.anchor(base, al['far']))
                            if owners is not None:
                                new = f'(*({al["tname"]} *)((char {"far " if al["far"] else ""}*)&{canon} + {delta}))'
                        else:
                            canon = self.canonical(al['addr'])
                            if used is not None: used.setdefault(canon, []).append(al)
                            if owners is not None:
                                new = self.use(sh, al, canon, owners, text[max(0, a - 12):a], text[b:b + 6])
                if new is not None:
                    out.append(text[pos:a]); out.append(new); pos = b
            prev2, prev = prev, t
        out.append(text[pos:])
        return ''.join(out)

    def locate(self, al, bases):
        """The symbol the original names at this use: (address of its start, offset into it)."""
        addr = al['addr']
        if al['kind'] != 'data' or addr[0] != 'int': return addr, 0
        seg, off = addr[1], addr[2]
        b = self.swallow.get((seg, off))
        if b is None and bases and al['far'] and bases.get(seg) and off not in bases[seg]:
            lower = [x for x in bases[seg] if x <= off]
            if lower: b = max(lower)
        if b is None or b == off: return addr, 0
        return ('int', seg, b), off - b

    def anchor(self, addr, far):
        """A plain view of a symbol that code reaches only with an offset."""
        key = (addr, far)
        if key not in self.anchors:
            self.anchors[key] = dict(kind='data', addr=addr, far=far, shape='array', name=None, sh=None, tname=None,
                                     mk=lambda new, far=far: f'extern char {"far " if far else ""}{new}[];')
        return self.anchors[key]

    def aligned(self, opts):
        on = False
        for o in opts:
            m = OPT_RE.match(o)
            if m:
                for f in m.group(1).split():
                    if f == '-a': on = True
                    elif f == '-a-': on = False
        return on

    def typekey(self, al):
        if al['sh'] is None: return al['mk']('@')
        t = re.sub(r'\b(extern|_loadds|register)\b', ' ', self.rewrite(al['sh'], al['mk']('@'), aliases=False))
        # (a pointer is far in the large model unless it says otherwise)
        return re.sub(r'\s+', '', re.sub(r'(?<!far)(?<!near)\s*\*', ' far *', re.sub(r'\s+\*', '*', t)))

    def use(self, sh, al, canon, owners, before, after):
        own = owners[canon]
        if own is None and canon in names.SDK_CALLS: return canon
        if own is None:                       # a function with no typed owner here: neutral declaration
            return f'(*({al["tname"]} *){canon})'
        if own is al or self.typekey(own) == self.typekey(al): return canon
        if al['kind'] == 'func': return f'(*({al["tname"]} *){canon})'
        if al['shape'] == 'ptr' and own['shape'] == 'ptr':
            if not (LVALUE_AFTER.match(after) or LVALUE_BEFORE.search(before)):
                return f'(({al["tname"]}){canon})'
        return f'(*({al["tname"]} *)&{canon})'

    def canonical(self, addr):
        if addr[0] == 'imp':
            return self.p.import_name(addr[1], addr[2])
        seg, off = addr[1], addr[2]
        if self.ne.segs[seg - 1]['code']:
            return self.fn_name[(seg, off)]
        self.data_points[seg].add(off)
        return f'd{seg:02}_{off:04x}'

    def name_records(self, base):
        """Write every shard's record accesses with the records of the game's header."""
        p = self.p
        plain = lambda k: k[1:] if k.startswith('_') else k
        syms = {sid: {plain(k): sym_addr(v) for k, v in sh.map['symbols'].items()} for sid, sh in base.items()}
        rec = records.Records(p.game_header, p.import_name, lambda a: a and p.owner(*a))
        res = rec.rewrite({sid: sh.raw for sid, sh in base.items()}, syms)
        if rec.errors: raise ValueError('record accesses not understood:\n' + '\n'.join(rec.errors))
        for u in rec.units: self.log += [f'{u.id}: {x}' for x in sorted(set(u.log))]
        for sid, (raw, added) in res.items():
            sh = base[sid]; sh.raw = raw; sh.includes.append(f'#include "{p.game_include}"')
            for name, a in added.items(): sh.map['symbols']['_' + name] = dict(segment=a[1], offset=a[2])

    def finish(self):
        """The last pass over the written units: the names of the named objects, and no type
        that nothing uses."""
        files = {f: f.read_text(encoding='latin1') for o in self.p.objects for f in (self.p.out / f'{o["name"]}.C', self.p.out / f'{o["dname"]}.C') if f.exists()}
        for f, t in files.items():
            words = set(re.findall(r'[A-Za-z_]\w*', t))
            here = {k: v for k, v in names.SYMBOLS.items() if k in words}
            code = re.sub(r'/\*.*?\*/|"(?:\\.|[^"\\\n])*"|(?:\.|->)\s*\w+', ' ', t, flags=re.S)
            clash = set(re.findall(r'[A-Za-z_]\w*', code)) & set(here.values())
            if clash: raise ValueError(f'{f.name}: names already in use: {sorted(clash)}')
            t = style.finish(names.rename_c(t))
            while True:
                count = collections.Counter(re.findall(r'[A-Za-z_]\w*', t))
                u = re.sub(r'^typedef [^\n{}]*?\b(\w+__p\d\d)\b[^\n{}]*;\n', lambda m: '' if count[m.group(1)] == 1 else m.group(0), t, flags=re.M)
                if u == t: break
                t = u
            f.write_text(t, encoding='latin1')

    # ---- main
    def run(self):
        p = self.p; ne = self.ne
        out = p.out; out.mkdir(parents=True, exist_ok=True)
        self.data_points = collections.defaultdict(set)
        self.fn_name = {}
        self.anchors = {}
        # variables the code unit defines itself and that span several named offsets
        self.swallow = {}
        self.spans = {}
        # every definition of every shard, per preprocessor setting of each object
        views = {}   # (shard id, frozenset(defines)) -> analysed Shard
        base = {sid: Shard(p, sid) for sid in p.shards}
        self.name_records(base)
        self.global_symbols = collections.defaultdict(set)
        for sid in p.shards:
            for k, v in base[sid].map['symbols'].items():
                self.global_symbols[k[1:] if k.startswith('_') else k].add(sym_addr(v))

        def view(sid, obj):
            defs = p.defines(sid, obj)
            key = (sid, tuple(sorted(defs.items())))
            if key not in views:
                sh = Shard.__new__(Shard); sh.__dict__.update(base[sid].__dict__)
                sh.parse(defs); views[key] = sh
            return views[key]
        # canonical function names: the owner's definition name
        for obj in p.objects:
            if obj.get('code') is None: continue
            for sid in p.shards:
                sh = view(sid, obj)
                symbols = {k[1:] if k.startswith('_') else k: sym_addr(v) for k, v in sh.map['symbols'].items()}
                symbols.update(p.extra_symbols.get(sid, {}))
                for it in sh.items:
                    if it[0] != 'func': continue
                    addr = symbols.get(it[2])
                    if addr and addr[0] == 'int' and p.owner(addr[1], addr[2]) == sid and p.in_object(obj, addr[1], addr[2]):
                        prev = self.fn_name.get((addr[1], addr[2]))
                        if prev and prev != it[2]: raise ValueError(f'{addr}: defined as {prev} and {it[2]}')
                        self.fn_name[(addr[1], addr[2])] = it[2]
        for name, (seg, off) in p.extra_functions.items(): self.fn_name[(seg, off)] = name
        analysed = set()
        tus = []
        for obj in p.objects:
            if obj.get('code') is None: continue
            shards = []
            for sid in p.shards:
                sh = view(sid, obj)
                if id(sh) not in analysed: self.analyse(sh); analysed.add(id(sh))
                mine = [f for f in sh.funcs.values() if p.in_object(obj, f['addr'][1], f['addr'][2])]
                if mine: shards.append((sh, mine))
            tus.append((obj, shards))
        # reloc targets and reloc sites cut the data too
        for r in ne.rels:
            if not ne.segs[r['seg'] - 1]['code']:
                self.data_points[r['seg']].add(r['off']); self.data_points[r['seg']].add(r['off'] + 4)
                assert r['type'] == 3 and not r['add'], r
                t = r['target']
                if t[0] == 'int' and not ne.segs[t[1] - 1]['code']: self.data_points[t[1]].add(t[2])
        # every address any shard names (used or not) is a cut, so data symbols are stable
        for sid in p.shards:
            for k, v in base[sid].map['symbols'].items():
                a = sym_addr(v)
                if a and a[0] == 'int' and not ne.segs[a[1] - 1]['code'] and a[2] < ne.segs[a[1] - 1]['size']:
                    self.data_points[a[1]].add(a[2])
        for obj in p.objects:
            for a, b in obj.get('own_spans', ()):
                self.spans[(obj['data'], a)] = b
                self.data_points[obj['data']] |= {a, b}
        for (seg, a), b in self.spans.items():
            for x in list(self.data_points[seg]):
                if a < x < b: self.swallow[(seg, x)] = a
        # where the original's segment-selector relocations point, per function
        starts = collections.defaultdict(list)
        for (seg, off) in self.fn_name: starts[seg].append(off)
        self.fn_bases = {}
        for obj in p.objects:
            if obj.get('code') is None: continue
            seg, lo, hi = obj['code']
            offs = sorted(o for o in starts[seg] if lo <= o < hi)
            for i, o in enumerate(offs):
                end = offs[i + 1] if i + 1 < len(offs) else hi
                bases = collections.defaultdict(set)
                for r in ne.rels:
                    # (the object's own segment is named as a segment, not through a symbol)
                    if r['seg'] == seg and o <= r['off'] < end and r['type'] == 2 and r['target'][0] == 'int' and r['target'][1] != obj['data']:
                        bases[r['target'][1]].add(r['target'][2])
                self.fn_bases[(seg, o)] = bases
        report = []; self.obj_used = {}
        self.du = datafmt.DataUnits(self)     # the data units: typed C from the code units' declarations
        for obj, shards in tus:
            report.append(self.emit_code_tu(obj, shards))
        for obj in p.objects:
            # a function's static variable has no name outside its object
            if not obj.get('own_static_end'): continue
            for other, syms in self.obj_used.items():
                bad = [n for n in syms if other != obj['name'] and re.fullmatch(r'd%02d_[0-9a-f]{4}' % obj['data'], n) and int(n[4:], 16) < obj['own_static_end']]
                if bad: raise ValueError(f'{other} names static variables of {obj["name"]}: {bad}')
        for obj in p.objects:
            if obj.get('data') is None: continue
            if getattr(p, 'hex_data', False): self.emit_data_tu(obj)      # every object as bytes
        if not getattr(p, 'hex_data', False):
            self.du.plan()
            for obj in p.objects:
                if obj.get('data') is not None: self.du.emit(obj)
            self.data_report = self.du.report()
        self.finish()
        (out / 'GENERATE.LOG').write_text('\n'.join(self.log) + '\n')
        (out / 'FUNCTIONS.JSON').write_text(json.dumps({names.SYMBOLS.get(v, v): list(k) for k, v in sorted(self.fn_name.items())}, indent=0))
        return report

    def option_block(self, opts):
        lines = list(self.p.reset_pragmas)
        for o in opts:
            m = OPT_RE.match(o)
            if m and self.p.functions_unaligned:
                # the shared header leaves word alignment on; in a function that only pads switch
                # tables, by the parity of an offset the compiler has before it shortens jumps
                flags = [f for f in m.group(1).split() if f not in ('-a', '-a-')]
                if not flags: continue
                o = '#pragma option ' + ' '.join(flags)
            elif self.p.functions_unaligned and 'pack' in o: continue
            lines.append(o)
        # drop consecutive duplicates only
        res = []
        for l in lines:
            if not res or res[-1] != l: res.append(l)
        return '\n'.join(res)

    def emit_code_tu(self, obj, shards):
        p = self.p; ne = self.ne; own_seg = obj['data']
        L = [f'/* {obj["name"]}.C: generated by gen/wholedll.py from the verified shards.  Do not edit.',
             f' * Original code {obj["code"][0]}:{obj["code"][1]:04X}-{obj["code"][2]:04X}, data segment {obj["data"]}. */']

        def macro_params(text):
            m = re.match(r'\s*#\s*define\s+\w+\(([^)]*)\)', text)
            return frozenset(x.strip() for x in m.group(1).split(',')) if m else frozenset()
        # pass 1: which names does this translation unit use, and from which shard
        used = {}; fns = []; fn_used = {}; macro_used = {}; macro_names = set()
        for sh, mine in shards:
            typenames = sh.typedefs | p.sdk_typenames
            words = set()
            for f in mine: words |= set(re.findall(r'[A-Za-z_]\w*', f['text']))
            macros = [(re.match(r'\s*#\s*(?:define|undef)\s+(\w+)', t).group(1), t) for k, t in sh.declstream if k == 'macro']
            grew = True
            while grew:                  # macros used by macros
                grew = False
                for mname, t in macros:
                    if mname in words:
                        more = set(re.findall(r'[A-Za-z_]\w*', t)) - words
                        if more: words |= more; grew = True
            sh._macros = {mname for mname, t in macros if mname in words}
            for kind, text in sh.declstream:
                if kind == 'macro' and re.match(r'\s*#\s*(?:define|undef)\s+(\w+)', text).group(1) in sh._macros:
                    self.rewrite(sh, text.strip()[1:], macro_params(text), True, macro_used)
            for c, users in macro_used.items(): used.setdefault(c, []).extend(users)
            macro_names |= set(macro_used); macro_used = {}
            for f in mine:
                shadows = cdecl.function_locals(strip_comments(f['head']), f['text'][len(f['head']):], typenames)
                clash = shadows & (set(sh.aliases) | sh.typedefs)
                if clash: self.note(f'{obj["name"]} {self.fn_name[(f["addr"][1], f["addr"][2])]}: locals shadow shard names {sorted(clash)}')
                mine_used = {}
                self.rewrite(sh, f['text'], shadows, True, mine_used, None, self.fn_bases.get((f['addr'][1], f['addr'][2])))
                for c, users in mine_used.items():
                    used.setdefault(c, []).extend(users); fn_used.setdefault(c, set()).add((f['addr'][1], f['addr'][2]))
                fns.append((f['addr'], sh, f, shadows))
            # a kernel variable the shard declares under its real name can be reached by SDK macros too
            for name, al in sh.aliases.items():
                if al['kind'] == 'data' and al['addr'][0] == 'imp' and name == self.canonical(al['addr']):
                    used.setdefault(name, []).insert(0, al)
        fns.sort(key=lambda x: x[0])
        # pass 2: one declaration per address: the first shard's own, others cast to their type
        defined_here = {}
        for sh, mine in shards:
            for name, f in sh.funcs.items():
                defined_here[self.fn_name[(f['addr'][1], f['addr'][2])]] = sh
        owners = {}; owner_decl = collections.defaultdict(list); neutral = []
        rank = {'ptr': 0, 'obj': 1, 'array': 2}
        for canon in sorted(used):
            users = used[canon]; al0 = users[0]
            if al0['kind'] == 'func':
                if canon in defined_here:
                    # declared by the defining shard's prototype; that shard calls it directly
                    owners[canon] = dict(sh=defined_here[canon], tname=None, kind='func', shape='func',
                                         mk=lambda new, sh=defined_here[canon], c=canon: strip_comments(sh.funcs[c]['head']).strip().replace(c, new, 1) + ';')
                elif al0['addr'][0] == 'int' and len({self.typekey(u) for u in users}) == 1:
                    owners[canon] = al0; owner_decl[al0['sh'].id].append((canon, al0))      # one type for all its callers
                elif al0['addr'][0] == 'imp' and p.known_sdk(canon):
                    owners[canon] = None; continue      # the SDK header declares it
                else:
                    owners[canon] = None; neutral.append(f'extern void far {canon}();')
                continue
            shapes = {u['shape'] for u in users}
            wrong = lambda u: u['addr'][0] == 'int' and u['far'] == (u['addr'][1] == own_seg)
            pick = min(users, key=lambda u: (u['sh'] is None, u['addr'][0] == 'imp' and u['name'] != canon, wrong(u), rank[u['shape']]))
            if len({u['shape'] for u in users if u['sh'] is not None}) > 1: self.note(f'{obj["name"]}: {canon} is seen as {sorted(shapes)}; declared as {pick["shape"]}')
            owners[canon] = pick
            if pick['sh'] is not None: owner_decl[pick['sh'].id].append((canon, pick))
            fars = {u['far'] for u in users}
            if len(fars) > 1: self.note(f'{obj["name"]}: {canon} is declared both near and far by its users; {"far" if pick["far"] else "near"} kept')
            if pick['sh'] is None: owner_decl[None].append((canon, pick))
            if pick['addr'][0] == 'int' and pick['far'] == (pick['addr'][1] == own_seg):
                self.note(f'{obj["name"]}: {canon} is {"far" if pick["far"] else "near"} but lies in segment {pick["addr"][1]} (own {own_seg})')
        statics = self.own_statics(obj, owners, fn_used, macro_names)
        self.obj_used[obj['name']] = set(used)
        self.du.collect(used)
        # head: SDK headers, with the kernel variables the module declares itself renamed away
        renames = []; includes = []
        for sh, _ in shards:
            for r in sh.sdk_renames:
                if r not in renames: renames.append(r)
            for inc in sh.includes:
                if inc not in includes: includes.append(inc)
        for canon, al in sorted((c, a) for c, a in owners.items() if a and a['kind'] == 'data' and a['addr'][0] == 'imp'):
            if canon not in renames: renames.append(canon)
        for r in p.always_rename:
            if r not in renames: renames.append(r)
        L += [f'#define {r} sdk_{r}' for r in renames] + p.pre_include + includes + [f'#undef {r}' for r in renames]
        if neutral:
            L.append('\n/* functions of other objects: each shard calls them through its own prototype type */')
            L += neutral
        if owner_decl[None]:
            L.append('\n/* symbols the code reaches only with an offset */')
            L += [al['mk'](canon) for canon, al in owner_decl[None]]
        # declaration sections
        for sh, mine in shards:
            L.append(f'\n/* ---- {sh.id}: types and declarations ---- */'); at = len(L)
            L += p.reset_align
            late = []
            for kind, text in sh.declstream:
                if kind == 'pp': L.append(text)
                elif kind == 'macro':
                    if re.match(r'\s*#\s*(?:define|undef)\s+(\w+)', text).group(1) in sh._macros:
                        late.append('#' + self.rewrite(sh, text.strip()[1:], macro_params(text), True, None, owners))
                elif kind == 'decl': L.append(self.rewrite(sh, text.strip(), aliases=False))
                elif kind == 'aliasdecl': L.append(self.rewrite(sh, sh.aliases[text]['td'], aliases=False))
                elif kind == 'ownproto':
                    f = sh.funcs[text]
                    L.append(self.rewrite(sh, strip_comments(f['head']).strip(), aliases=False) + ';')
            if owner_decl[sh.id]:
                L.append(f'/* addresses first named by {sh.id}: declared with its types */')
                for canon, al in owner_decl[sh.id]:
                    if canon not in statics: L.append(self.rewrite(sh, al['mk'](canon), aliases=False))
            sh._late = late
            if '{' not in '\n'.join(L[at:]): L[at:] = [x for x in L[at:] if not re.match(r'#\s*pragma\s+option\s+-a-?$', x)]     # no record to align
        L.append('\n/* macros of the shards */')
        for sh, mine in shards: L += sh._late
        # functions
        for addr, sh, f, shadows in fns:
            L.append(f'\n/* {names.function_comment(addr[1], addr[2], self.fn_name[(addr[1], addr[2])])}\n * Original address: {addr[1]:02X}:{addr[2]:04X}.\n */')
            L.append(self.option_block(f['opts']))
            text = self.rewrite(sh, f['text'], shadows, True, None, owners, self.fn_bases.get((addr[1], addr[2])))
            local = [c for c in sorted(statics) if statics[c] == (addr[1], addr[2])]
            if local:
                # the function's own static variables, in the order of their offsets
                at = text.index('{') + 1
                decls = ''.join('\n static ' + self.rewrite(owners[c]['sh'], owners[c]['mkdef'](c), aliases=False).strip() for c in local)
                text = text[:at] + decls + text[at:]
            L.append(text)
        if obj.get('own_end'):
            L += self.own_definitions(obj, owners, statics)
        (p.out / f'{obj["name"]}.C').write_text('\n'.join(L) + '\n', encoding='latin1')
        return dict(object=obj['name'], functions=len(fns), shards=[sh.id for sh, _ in shards])

    def emit_data_tu(self, obj):
        p = self.p; ne = self.ne; segn = obj['data']; seg = ne.segs[segn - 1]
        data = seg['data']; size = seg['size']
        first = obj.get('own_end', 0)
        pts = sorted(x for x in self.data_points[segn] | {0} if first <= x < size)
        rel = {r['off']: r for r in ne.rels if r['seg'] == segn}
        L = [f'/* {obj["dname"]}.C: generated by gen/wholedll.py.  Do not edit.',
             f' * Data segment {segn} of the original ({size} bytes, {len(rel)} pointers), as C initialisers.',
             ' * Each object is named for its offset; pointers name their targets. */']
        decl = []; body = []; ext = set()
        for i, a in enumerate(pts):
            b = pts[i + 1] if i + 1 < len(pts) else size
            name = f'd{segn:02}_{a:04x}'
            if a in rel:
                assert b - a == 4, (segn, hex(a), b - a)
                t = rel[a]['target']
                if t[0] == 'int' and ne.segs[t[1] - 1]['code']:
                    fn = self.fn_name.get((t[1], t[2]))
                    if fn is None: raise ValueError(f'data {segn}:{a:04x} points into code {t[1]}:{t[2]:04x}, not a function start')
                    ext.add(f'extern void far {fn}();')
                    decl.append(f'extern void (far *{name})();'); body.append(f'void (far *{name})() = {fn};')
                elif t[0] == 'int':
                    decl.append(f'extern void far *{name};'); body.append(f'void far *{name} = {self.data_target(segn, t, ext, first)};')
                else:
                    fn = p.import_name(t[1], t[2])
                    ext.add(f'extern void far {fn}();')
                    decl.append(f'extern void (far *{name})();'); body.append(f'void (far *{name})() = {fn};')
                continue
            assert not any(a < r < b for r in rel), (segn, hex(a))
            decl.append(f'extern unsigned char {name}[{b - a}];')
            chunk = data[a:b]
            rows = [', '.join(f'0x{v:02x}' for v in chunk[j:j + 16]) for j in range(0, len(chunk), 16)]
            body.append(f'unsigned char {name}[{b - a}] = {{\n  ' + ',\n  '.join(rows) + '\n};')
        if first: L.insert(2, f' * Offsets 0000-{first:04X} are defined by {obj["name"]}.C, which names them before it defines them.')
        L += sorted(ext) + decl + [''] + body
        (p.out / f'{obj["dname"]}.C').write_text('\n'.join(L) + '\n')

    def data_target(self, segn, t, ext, first):
        """C initialiser for a far pointer to data address t, written in the unit of segment segn."""
        b = self.swallow.get((t[1], t[2]), t[2]); delta = t[2] - b
        tn = f'd{t[1]:02}_{b:04x}'
        own_end = next((o.get('own_end', 0) for o in self.p.objects if o.get('data') == t[1]), 0)
        if t[1] != segn or b < first or (first == 0 and b < own_end): ext.add(f'extern char far {tn}[];')
        return f'(void far *){tn}' if not delta else f'(void far *)((char far *){tn} + {delta})'

    # ---- typed definitions of the data a code unit defines itself
    def sizeof_spec(self, sh, spec_toks):
        words = [t[3] for t in spec_toks if t[3] not in cdecl.STORAGE and t[3] not in cdecl.QUALS]
        for w in words:
            if w in sh.typedef_decl:
                d, dd, aligned = sh.typedef_decl[w]
                return self.fields(sh, d, dd, aligned)
        if words[0] == 'struct' and len(words) == 2:
            m = re.search(r'\bstruct\s+%s\s*(\{.*?\n\});' % words[1], strip_comments(self.p.game_header), flags=re.S)
            if m: d = Decl(f'struct {words[1]} {m.group(1)} x;'); return self.fields(sh, d, d.decls[0])
        if any(w in cdecl.TAGKW for w in words): raise ValueError(f'untyped struct in {words}')
        if 'char' in words: return [(0, 1, 'int')], 1
        if 'long' in words: return [(0, 4, 'int')], 4
        if 'double' in words or 'float' in words: raise ValueError('floating data')
        return [(0, 2, 'int')], 2

    def fields(self, sh, d, dd, aligned=False):
        """Flat scalar layout [(offset, size, kind)] and size of one declared object (arrays expanded;
        an unsized array gives one element)."""
        text = d.text
        before = [t[3] for t in sig(text[dd['a']:dd['na']])]
        after = text[dd['nb']:dd['b']]
        if '*' in before or after.strip().startswith(')'):
            near = 'near' in before and before.index('near') > max(i for i, t in enumerate(before) if t == '*') - 2 and False
            el, size = [(0, 4, 'ptr')], 4
        else:
            body = None
            toks = d.spec_toks
            for i, t in enumerate(toks):
                if t[3] == '{':
                    depth = 0
                    for j in range(i, len(toks)):
                        if toks[j][3] == '{': depth += 1
                        elif toks[j][3] == '}':
                            depth -= 1
                            if depth == 0: body = text[toks[i][2]:toks[j][1]]; break
                    break
            if body is not None:
                el = []; size = 0
                for member in body.split(';'):
                    if not member.strip(): continue
                    md = Decl(member + ';')
                    for mdd in md.decls:
                        f, n = self.fields(sh, md, mdd, aligned)
                        if aligned and size % 2 and not (n == 1 or all(x[1] == 1 for x in f)): size += 1
                        el += [(size + o, sz, k) for o, sz, k in f]; size += n
                if aligned and size % 2: size += 1
            else:
                el, size = self.sizeof_spec(sh, d.spec_toks)
        dims = [x for x in re.findall(r'\[([^\]]*)\]', after.split(')')[0])]
        for dim in reversed(dims):
            if not dim.strip(): continue
            n = int(eval(dim, {'__builtins__': {}}))
            el = [(i * size + o, sz, k) for i in range(n) for o, sz, k in el]; size *= n
        return el, size

    def own_statics(self, obj, owners, fn_used, macro_names):
        """The leading zero variables of the object's data segment that one function alone uses:
        {name: function address}.  They are written as static variables of that function, with no
        initial value: the compiler then places them in front of the initialised data, in the
        order of the functions, and starts the data record of what follows at its first byte
        (which decides the order of the relocation records of the linked segment)."""
        end = obj.get('own_static_end')
        if not end: return {}
        segn = obj['data']; data = self.ne.segs[segn - 1]['data']
        pts = sorted(x for x in self.data_points[segn] | {0} if x < end)
        res = {}; last = None
        for i, a in enumerate(pts):
            b = pts[i + 1] if i + 1 < len(pts) else end
            name = f'd{segn:02}_{a:04x}'; own = owners.get(name)
            fns = fn_used.get(name, set())
            if own is None or own['sh'] is None or own['far'] or len(fns) != 1 or name in macro_names:
                raise ValueError(f'{name}: not a variable of one function ({sorted(fns)})')
            if any(data[a:b]): raise ValueError(f'{name}: a static variable with a value')
            el, size = self.fields(own['sh'], own['d'], own['dd'])
            if size != b - a: raise ValueError(f'{name}: {size} bytes declared, {b - a} in the segment')
            fn = next(iter(fns))
            if last is not None and fn < last: raise ValueError(f'{name}: out of the order of the functions')
            last = fn; res[name] = fn
        return res

    def own_definitions(self, obj, owners, statics=()):
        """Definitions, after the functions, of the leading part of the object's data segment."""
        p = self.p; ne = self.ne; segn = obj['data']; seg = ne.segs[segn - 1]; data = seg['data']
        end = obj['own_end']; far_from = obj.get('own_far_from', end)
        rel = {r['off']: r for r in ne.rels if r['seg'] == segn}
        pts = sorted(x for x in self.data_points[segn] | {0} if x < end and (segn, x) not in self.swallow)
        L = [f'\n/* The object\'s own variables, offsets 0000-{end:04X} of data segment {segn}.  The original',
             ' * defines them after it has named them, so its code reaches some of them through a',
             ' * segment load; they are defined here, after the functions, for the same reason. */']
        ext = []
        for i, a in enumerate(pts):
            b = pts[i + 1] if i + 1 < len(pts) else end
            name = f'd{segn:02}_{a:04x}'; far = a >= far_from
            if name in statics: continue
            own = owners.get(name)
            if own is None or own['sh'] is None:
                assert not any(a <= r < b for r in rel), (segn, hex(a))
                rows = ', '.join(f'0x{v:02x}' for v in data[a:b])
                L.append(f'unsigned char {"far " if far else ""}{name}[{b - a}] = {{ {rows} }};'); continue
            if own['far'] != far: raise ValueError(f'{name}: declared {"far" if own["far"] else "near"} but defined {"far" if far else "near"}')
            sh = own['sh']
            el, size = self.fields(sh, own['d'], own['dd'])
            if (b - a) % size: raise ValueError(f'{name}: {b - a} bytes do not hold objects of {size}')
            count = (b - a) // size
            vals = []; records = []; flags = p.flag_members.get(name, ()) if hasattr(p, 'flag_members') else ()
            for k in range(count):
                covered = 0; start = len(vals)
                for o, sz, kind in el:
                    at = a + k * size + o
                    if kind == 'ptr' and at in rel:
                        t = rel[at]['target']
                        if t[0] == 'int' and ne.segs[t[1] - 1]['code']: vals.append(self.fn_name[(t[1], t[2])])
                        elif t[0] == 'int':
                            tb = self.swallow.get((t[1], t[2]), t[2]); tn = f'd{t[1]:02}_{tb:04x}'
                            decl = f'extern char {"far " if t[1] != segn else ""}{tn}[];'
                            if tn not in owners and decl not in ext: ext.append(decl)
                            vals.append(f'(void far *){tn}' if tb == t[2] else f'(void far *)((char far *){tn} + {t[2] - tb})')
                        else: vals.append(p.import_name(t[1], t[2]))
                        if own['mk']('@').startswith('extern struct '): vals[-1] = vals[-1].replace('(void far *)', '')
                    else:
                        assert not any(at <= r < at + sz for r in rel), (name, hex(at))
                        v = int.from_bytes(data[at:at + sz], 'little')
                        vals.append(('(void far *)' if kind == 'ptr' and v else '') + (f'0x{v:x}' + ('L' if sz == 4 else '') if v and (kind == 'ptr' or o in flags)
                                     else datafmt.cint(v, sz, False)))
                    covered += sz
                records.append('{ ' + ', '.join(vals[start:]) + ' }')
                if covered != size and any(data[a + k * size + x] for x in range(size) if not any(o <= x < o + sz for o, sz, _ in el)):
                    raise ValueError(f'{name}: padding is not zero')
            text = self.rewrite(sh, own['mkdef'](name), aliases=False).rstrip().rstrip(';')
            if count == 1 and own['shape'] != 'array': L.append(f'{text} = {vals[0]};')
            else:
                rows = records if len(el) > 1 else [', '.join(vals[j:j + 14]) for j in range(0, len(vals), 14)]
                L.append(f'{text} = {{\n  ' + ',\n  '.join(rows) + '\n};')
        return ext + L
