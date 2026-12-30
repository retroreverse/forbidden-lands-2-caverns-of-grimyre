"""The shards' anonymous views of the game's records, rewritten to the records of GRIMYRE.H.

Each shard was recovered on its own and reads the same records through its own types: a player
is `int words[180]` in one, a structure of `u0056`-style members in another, a `char far *` with
offsets added in a third.  This module parses every expression of every shard, follows each
address back to the record it lies in, and writes the access again as a member of that record:

    p05_current->words[43]                          p05_current->room
    *(long far *)&p08_current->words[58]            p08_current->experience
    (char far *)grim_state+0x2e                     grim_state->shown_name
    ((P06_ROOM far *)p06_rooms)[r].words[7]         p06_rooms[r].nmons

What an object points to is known by its address (names.DATA), what a function takes and returns
by its address too (names.RETURNS, and the parameters by what every call passes).  Only the
spelling changes: the offsets, the widths and the order of evaluation stay.  An access that does
not fall on a member of the right width is an error, not a guess.
"""
import re, collections
from csplit import split
import cdecl
from cdecl import Decl, sig, split_spec
import ctype
from ctype import N, Env, const, declare, body_parts, params, NUMBERS
import names

GONE = 'typedef'                       # what a dropped view's declaration starts with


def nocomment(s): return re.sub(r'/\*.*?\*/', ' ', s, flags=re.S)


class P:
    """An address inside a record: base (a C expression), index in records, record tag, byte
    offset, and variable parts [(text, scale)]."""
    __slots__ = ('base', 'arr', 'tag', 'off', 'vars')

    def __init__(self, base, tag, arr=False, off=0, vars=()):
        self.base = base; self.tag = tag; self.arr = arr; self.off = off; self.vars = tuple(vars)

    def add(self, off, vars=()): return P(self.base, self.tag, self.arr, self.off + off, self.vars + tuple(vars))

    def plain(self): return not self.off and not self.vars


class R:
    """A rendered expression: text and precedence; ot, its type in the shard's view; nt, its type
    now; p, the record address it is (a pointer value); at, the record address it lies at (an
    lvalue); long, a pointer the shard reads as a long."""
    __slots__ = ('t', 'prec', 'ot', 'nt', 'p', 'at', 'long', 'src', 'new')

    def __init__(self, t, prec=15, ot=None, nt=None, p=None, at=None, long=False, src=None, new=False):
        self.t = t; self.prec = prec; self.ot = ot; self.nt = nt; self.p = p; self.at = at
        self.long = long; self.src = src; self.new = new


class Bad(Exception): pass


class Unit:
    """One shard being rewritten."""

    def __init__(self, recs, sid, raw, symbols):
        self.recs = recs; self.id = sid; self.symbols = symbols; self.new = recs.new
        self.added = {}; self.log = []
        raw = self.expand(raw)
        for old, new in names.SPELLINGS.get(sid, []):
            assert raw.count(old) == 1, old
            raw = raw.replace(old, new)
        self.items = split(raw)
        self.env = Env(); self.funcs = {}
        for it in self.items:
            if it[0] == 'decl':
                clean = nocomment(it[1]); st = clean.lstrip().startswith('typedef')
                for n, ty in declare(self.env, clean):
                    if n and not st: self.env.vars[n] = ty
            elif it[0] == 'func':
                self.env.vars[it[2]] = declare(self.env, nocomment(it[3]).strip() + ';')[0][1]
        self.gone = {t: names.SHARD_VIEWS.get((sid, t), names.VIEWS.get(t)) for t in self.env.typedefs if t in names.VIEWS}
        self.locals = {}                  # (function, local) -> record tag, for untyped ones

    def expand(self, raw):
        for name, (params_, body) in names.MACROS.items():
            pat = re.compile(r'^[ \t]*#[ \t]*define[ \t]+%s\b[^\n]*\n' % name, re.M)
            if not pat.search(raw): continue
            raw = pat.sub('\n', raw)
            if params_ == 0: raw = re.sub(r'\b%s\b' % name, lambda m: body, raw); continue
            out = ''; i = 0
            for m in re.finditer(r'\b%s\(' % name, raw):
                d = 0
                for j in range(m.end() - 1, len(raw)):
                    d += raw[j] == '('; d -= raw[j] == ')'
                    if d == 0: break
                args = [a.strip() for a in raw[m.end():j].split(',')]
                assert len(args) == params_, raw[m.start():j]
                out += raw[i:m.start()] + body.format(*args); i = j + 1
            raw = out + raw[i:]
        return raw

    # ---- types
    def tagof(self, ty):
        """The record a pointer (or array) of the shard's view points to, if its type names one."""
        return self.gone.get(self.tname(ty))

    def tname(self, ty):
        for n, t in self.env.typedefs.items():
            if t == ty and n in self.gone: return n
        return None

    def retype(self, text):
        """Type text with the names of dropped views replaced."""
        return re.sub(r'\b[A-Za-z_]\w*\b', lambda m: 'struct ' + self.gone[m.group(0)] if m.group(0) in self.gone else m.group(0), text)

    def data(self, name):
        """The key of names.DATA for a data symbol of the shard: its address, or a kernel variable."""
        a = self.symbols.get(name)
        if a and a[0] == 'int' and a[1] > 10: return (a[1], a[2])
        if a and a[0] == 'imp': return self.recs.kernel.get((a[1], a[2]))
        return None

    def symbol(self, name, seg, off):
        """A name for an address the shard has not named itself."""
        for k, v in list(self.symbols.items()) + list(self.added.items()):
            if v == ('int', seg, off) and k in self.env.vars and self.kind_ok(k, seg, off): return k
        self.added[name] = ('int', seg, off); return name

    def kind_ok(self, k, seg, off):
        text = self.env.vars[k] == ('array', None, ('char',))
        return not text if (seg, off) in names.DATA else text

    # ---- addresses to text
    def place(self, p, ot):
        """The lvalue of type ot at p."""
        env = self.new; size = env.size(('struct', p.tag)); idx = []; vars_ = []; rec, off = divmod(p.off, size)
        for t, s in p.vars:
            if s % size == 0: idx.append(self.scaled(t, s // size))
            else: vars_.append((t, s))
        if rec: idx.append(str(rec))
        base = p.base
        if idx: obj = f'{base}[{" + ".join(idx).replace("+ -", "- ")}]'; dot = obj + '.'
        elif p.arr: obj = f'{base}[0]'; dot = obj + '.'
        else: obj = '*' + base; dot = base + '->'
        if ot is not None and ot[0] == 'struct' and not off and not vars_: return obj, (15 if idx or p.arr else 14), ('struct', p.tag), None
        for name, (foff, ft) in env.tags[p.tag]['mem'].items():
            if foff <= off < foff + env.size(ft): break
        else: raise Bad(f'no member of {p.tag} at {off:#x}')
        if ft[0] == 'array': et = ft[2]; es = env.size(et)
        else: et = ft; es = env.size(ft)
        q, rem = divmod(off - foff, es); sub = []
        for t, s in vars_:
            if s % es or ft[0] != 'array': raise Bad(f'{p.tag}.{name}: step {s} in members of {es}')
            sub.append(self.scaled(t, s // es))
        if q or not sub: sub.append(str(q))
        text = dot + name
        if ot is None: return dot, name, ft, et, q, rem, sub      # (for `address`)
        if ft[0] == 'array': text += f'[{" + ".join(sub).replace("+ -", "- ")}]'
        want = env.size(ot) if ot[0] != 'struct' else None
        if want != es or rem:
            if ot[0] in NUMBERS and et[0] in NUMBERS and want < es and not rem % want:
                self.log.append(f'{p.tag}.{name}: read in part as {ot[0]} at {off:#x}')
                return f'((int far *)&{text})[{rem // want}]' if want == 2 else f'((char far *)&{text})[{rem // want}]', 15, ot, None
            raise Bad(f'{p.tag}.{name} (+{off:#x}, {et}) read as {ot}')
        if (ot[0] == 'ptr') != (et[0] == 'ptr'):
            if ot[0] in ('long', 'ulong') and et[0] == 'ptr': return text, 15, et, 'long'
            raise Bad(f'{p.tag}.{name} (+{off:#x}, {et}) read as {ot}')
        if ot[0] in NUMBERS and ot != et: self.log.append(f'{p.tag}.{name}: {et[0]} read as {ot[0]}')
        return text, 15, et, None

    def scaled(self, t, k):
        if k == 1: return t
        return (t if re.fullmatch(r'\w+', t) else f'({t})') + f' * {k}'

    def address(self, p, first=False):
        """The pointer value p; first: as the text its first member holds."""
        size = self.new.size(('struct', p.tag)); rest = p.off % size; small = [v for v in p.vars if v[1] % size]
        if not rest and not small and not first:
            obj, prec, nt, _ = self.place(p, ('struct', p.tag))
            if obj.startswith('*'): return obj[1:], 15
            if obj.endswith('[0]') and p.arr and not p.off and not p.vars: return p.base, 15
            return '&' + obj, 14
        dot, name, ft, et, q, rem, sub = self.place(p, None)
        if rem: raise Bad(f'address inside {p.tag}.{name}')
        if ft[0] != 'array': return f'&{dot}{name}', 14
        if sub == ['0']: return dot + name, 15
        return f'&{dot}{name}[{" + ".join(sub)}]', 14

    def value(self, r):
        """r as a value: an lvalue in a record is written as its member."""
        if r.src and r.src[0] == 'pool': r = self.pool(r, 0, None)         # the table in front of the literals
        if r.at is None:
            tag = self.tagof(r.ot[1]) if r.p is None and r.ot and r.ot[0] == 'ptr' else None
            if tag: return R(r.t, r.prec, r.ot, ('ptr', ('struct', tag)), P(self.prim(r), tag), long=r.long, src=r.src, new=False)
            if r.p is not None and r.new:
                t, prec = self.address(r.p); return R(t, prec, r.ot, r.nt, r.p, long=r.long, new=True)
            return r
        if r.ot[0] == 'array': return self.value(R('', ot=('ptr', r.ot[2]), p=r.at, new=True))
        t, prec, nt, how = self.place(r.at, r.ot)
        p = P(t, nt[1][1]) if nt[0] == 'ptr' and nt[1][0] == 'struct' and nt[1][1] in names.RECORDS else None
        return R(t, prec, r.ot, nt, p, long=how == 'long', new=True)

    def pointer(self, r):
        """(record address, the shard's pointee type) of a pointer value, or None."""
        if r.at is not None:
            if r.ot[0] == 'array': return r.at, r.ot[2]
            r = self.value(r)
        elif r.p is None: r = self.value(r)
        if r.p is None or r.ot is None: return None
        if r.ot[0] == 'ptr': return r.p, r.ot[1]
        if r.ot[0] == 'array': return r.p, r.ot[2]
        return None

    # ---- expressions
    def src(self, n): return self.text[n.a:n.b]

    def splice(self, n, kids, ot=None, nt=None, p=None):
        out = []; pos = n.a; new = False
        for i, (k, r) in enumerate(zip(n.kids, kids)):
            r = self.value(r); t = r.t; need = min(k.prec, self.need(n, i))
            if r.long: t = '(long)' + (t if r.prec >= 14 else f'({t})'); r = R(t, 14, r.ot, r.nt, new=True)
            if r.prec < need and r.new: t = f'({t})'
            out.append(self.text[pos:k.a]); out.append(t); pos = k.b; new = new or r.new or t != self.src(k)
        out.append(self.text[pos:n.b])
        return R(''.join(out), n.prec, ot, nt if nt is not None else ot, p, new=new)

    def need(self, n, i):
        """The lowest precedence child i of n may have without parentheses."""
        if n.k in ('unary', 'cast'): return 14
        if n.k == 'bin': return n.prec + i
        if n.k == 'assign': return 14 if i == 0 else 2
        if n.k == 'call' and i: return 2
        if n.k == 'paren' or n.k == 'index' and i: return 1
        return 15

    def render(self, n):
        return getattr(self, 'r_' + n.k)(n)

    def r_num(self, n): return R(self.src(n), ot=('long',) if re.search(r'[0-9a-fA-F][lL]$', self.src(n)) else ('int',))
    def r_str(self, n): return R(self.src(n), ot=('ptr', ('char',)))

    def r_id(self, n):
        name = n.v
        if name in self.loc:
            ot = self.loc[name]; tag = self.loctag(name)
            nt = ('ptr', ('struct', tag)) if tag else ot
            return R(name, ot=ot, nt=nt, p=P(name, tag) if tag else None)
        ot = self.env.vars.get(name); key = self.data(name)
        if key and ot:
            if key in names.DATA:
                nt = names.TYPES[key]
                if key in names.POOLS and ot == ('array', None, ('char',)): return R(name, ot=ot, nt=ot, src=('pool', key[0]))
                if nt[0] == 'ptr' and nt[1][0] == 'struct' and nt[1][1] in self.new.tags: return R(name, ot=ot, nt=nt, p=P(name, nt[1][1]))
                if nt[0] == 'array' and nt[2][0] == 'struct' and nt[2][1] in names.RECORDS: return R(name, ot=ot, nt=nt, p=P(name, nt[2][1], True))
                return R(name, ot=ot, nt=nt)
            if key in names.INSIDE:
                sym, seg, off, i = names.INSIDE[key]; tag = names.TYPES[(seg, off)][2][1]; b = self.symbol(sym, seg, off)
                return R('', ot=ot, nt=('ptr', ('struct', tag)), p=P(b, tag, True, i * self.new.size(('struct', tag))), new=True)
        return R(name, ot=ot, nt=ot)

    def r_paren(self, n):
        c = self.render(n.kids[0])
        if c.at is not None or c.src and c.src[0] == 'pool': return c
        c = self.value(c)
        if n.kids[0].prec == 15 and c.prec == 15 and c.t.strip(): return c          # (name): the parentheses do nothing
        if c.new and c.prec == 15 and n.kids[0].prec < 15: return c
        p = c.p
        t = self.text[n.a:n.kids[0].a] + c.t + self.text[n.kids[0].b:n.b]
        if p is not None and p.plain() and not p.arr: p = P(t, p.tag)
        return R(t, 15, c.ot, c.nt, p, long=c.long, src=c.src, new=c.new and p is None or c.new and not (p and p.plain()))

    def r_cast(self, n):
        c = self.render(n.kids[0]); ty = n.v
        if ty[0] == 'ptr':
            if c.src and c.src[0] == 'pool': return R(c.t, ot=('ptr', ty[1]), nt=c.nt, src=c.src)
            got = self.pointer(c)
            if got: return R('', ot=ty, p=got[0], new=True, src=('cast', ty))
            c = self.value(c); tag = self.tagof(ty[1])
            if c.long and c.p: return R(c.t, c.prec, ty, c.nt, c.p, new=True)
            if tag:
                if c.nt and c.nt[0] in ('ptr', 'array') and c.nt[1] == ('void',): return R(c.t, c.prec, ty, ('ptr', ('struct', tag)), P(self.prim(c), tag), new=True)
                t = f'(struct {tag} far *)' + (c.t if c.prec >= 14 else f'({c.t})')
                return R(t, 14, ty, ('ptr', ('struct', tag)), P(f'({t})', tag))
            r = self.splice(n, [c], ty)
            t = self.retype(self.text[n.ta[0]:n.ta[1]])
            if t != self.text[n.ta[0]:n.ta[1]]: r.t = '(' + t + r.t[r.t.index(')', len('(')) :] if '(' not in t else r.t; r.new = True
            return r
        v = self.value(c)
        if ty[0] in ('long', 'ulong') and (v.p is not None or v.nt and v.nt[0] in ('ptr', 'array') or v.long):
            t = v.t if v.prec >= 14 else f'({v.t})'
            return R(f'({ty[0].replace("ulong", "unsigned long")}){t}', 14, ty, ty, src=('ptr', v), new=v.new)
        return self.splice(n, [c], ty)

    def prim(self, r): return r.t if r.prec == 15 else f'({r.t})'

    def r_unary(self, n):
        c = self.render(n.kids[0]); op = n.v
        if op == '*':
            got = self.pointer(c)
            if got: return R('', ot=got[1], at=got[0], new=True)
            ot = ctype_deref(c.ot); return self.splice(n, [c], ot, ctype_deref(c.nt))
        if op == '&':
            if c.at is not None: return R('', ot=('ptr', c.ot), p=c.at, new=True)
            return self.splice(n, [c], ('ptr', c.ot) if c.ot else None, ('ptr', c.nt) if c.nt else None)
        if op in ('++', '--') and self.value(c).p is not None: self.step(n, c)
        if op == '!': return self.splice(n, [c], ('int',))
        return self.splice(n, [c], self.value(c).ot)

    def step(self, n, c):
        c = self.value(c)
        if c.ot[0] != 'ptr' or self.env.size(c.ot[1]) != self.new.size(('struct', c.p.tag)): raise Bad('step of a record pointer: ' + self.src(n))

    def r_post(self, n):
        c = self.render(n.kids[0]); v = self.value(c)
        if v.p is not None: self.step(n, c)
        return self.splice(n, [c], v.ot, v.nt)

    def r_sizeof(self, n):
        if n.kids: return R(self.src(n), 14, ('uint',))
        t = self.retype(self.text[n.ta[0]:n.ta[1]])
        tag = self.tagof(n.v)
        if tag and self.env.size(n.v) != self.new.size(('struct', tag)): raise Bad('sizeof ' + self.src(n))
        return R(f'sizeof({t})', 14, ('uint',), new=tag is not None)

    def linear(self, n):
        """n as constant + sum of (text, scale)."""
        v = const(self.src(n))
        if v is not None: return v, []
        if n.k == 'paren': return self.linear(n.kids[0])
        if n.k == 'bin' and n.v in '+-':
            a, va = self.linear(n.kids[0]); b, vb = self.linear(n.kids[1])
            return (a + b, va + vb) if n.v == '+' else (a - b, va + [(t, -s) for t, s in vb])
        if n.k == 'bin' and n.v == '*':
            for x, y in ((0, 1), (1, 0)):
                k = const(self.src(n.kids[x]))
                if k is not None: c, vs = self.linear(n.kids[y]); return c * k, [(t, s * k) for t, s in vs]
        r = self.splice_one(n)
        return 0, [(r.t if r.prec >= 12 else f'({r.t})', 1)]

    def splice_one(self, n):
        r = self.value(self.render(n))
        if r.long: raise Bad('a pointer as a number: ' + self.src(n))
        return r

    def moved(self, base, node, sign, el):
        size = self.env.size(el); c, vs = self.linear(node)
        return base.add(sign * c * size, [(t, sign * s * size) for t, s in vs])

    def pool(self, r, off, node):
        """A string of an object's literals, or a record of the table in front of them."""
        seg = r.src[1]; end, sym, tag = names.POOLS[(seg, 0)]
        if off is None: raise Bad('variable offset into the literals: ' + self.src(node))
        if off < end:
            return R('', ot=('ptr', ('char',)), p=P(self.symbol(sym, seg, 0), tag, True, off), new=True)
        s = self.symbol(f's{seg}_{off:04x}', seg, off); return R(s, 15, ('ptr', ('char',)), new=True)

    def r_index(self, n):
        a = self.render(n.kids[0])
        if a.src and a.src[0] == 'pool': return R(f'(*{self.value(self.pool(a, const(self.src(n.kids[1])), n)).t})', 15, ('char',), new=True)
        got = self.pointer(a)
        if got:
            return R('', ot=got[1], at=self.moved(got[0], n.kids[1], 1, got[1]), new=True)
        i = self.render(n.kids[1]); v = self.value(a)
        return self.splice(n, [v, i], ctype_deref(v.ot), ctype_deref(v.nt))

    def member(self, n, p, st):
        if st[0] != 'struct' or st[1] not in self.env.tags: raise Bad('member of an unknown type: ' + self.src(n))
        off, ty = self.env.tags[st[1]]['mem'][n.v]
        return R('', ot=ty, at=p.add(off), new=True)

    def r_member(self, n):
        c = self.render(n.kids[0])
        if c.at is not None: return self.member(n, c.at, c.ot)
        return self.splice(n, [c], self.old_member(c.ot, n.v))

    def r_arrow(self, n):
        c = self.render(n.kids[0]); got = self.pointer(c)
        if got: return self.member(n, got[0], got[1])
        return self.splice(n, [c], self.old_member(ctype_deref(c.ot), n.v))

    def old_member(self, ty, name):
        if not ty or ty[0] != 'struct': return None
        m = self.env.tags.get(ty[1], {}).get('mem', {}).get(name); return m[1] if m else None

    def r_call(self, n):
        f = n.kids[0]; fr = self.render(f); fn = f.v if f.k == 'id' else None
        kids = [fr]; addr = self.symbols.get(fn) if fn and fn not in self.loc else None
        for i, a in enumerate(n.kids[1:]):
            r = self.render(a); got = self.pointer(r)
            if addr and addr[0] == 'int' and addr[1] <= 10:
                self.recs.passed((addr[1], addr[2]), i, got[0].tag if got and got[0].plain() else None, self, a)
            if got and fn in names.TEXT_ARGS and got[0].tag in ('item', 'spell', 'player', 'usracc') \
                    and not got[0].off % self.new.size(('struct', got[0].tag)):
                t, prec = self.address(got[0], True); r = R(t, prec, r.ot, new=True)
            elif (r.src and r.src[0] == 'ptr' or self.value(r).long) and addr and addr[0] == 'int' and i in names.PARAMS.get((addr[1], addr[2]), {}):
                r = self.value(r)               # a pointer passed as a long
                r = R(r.t, r.prec, r.ot, r.nt, new=True) if r.long else r.src[1]
            kids.append(r)
        ft = fr.ot; ret = None
        if ft: ret = ft[1] if ft[0] == 'func' else ft[1][1] if ft[0] == 'ptr' and ft[1][0] == 'func' else None
        tag = names.RETURNS.get((addr[1], addr[2])) if addr and addr[0] == 'int' else None
        r = self.splice(n, kids, ret)
        if tag: r.p = P(r.t, tag); r.nt = ('ptr', ('struct', tag)); r.new = False
        return r

    def r_bin(self, n):
        a = self.render(n.kids[0]); b = self.render(n.kids[1]); op = n.v
        if op in '+-':
            for x, y, k in ((a, b, 1), (b, a, 0)):
                if x.src and x.src[0] == 'pool' and op == '+':
                    return self.pool(x, const(self.src(n.kids[k])), n)
            ga = self.pointer(a); gb = self.pointer(b)
            if ga and gb and op == '-':
                out = []
                for g, r, k in ((ga, a, n.kids[0]), (gb, b, n.kids[1])):
                    t, prec = self.address(g[0]); size = self.env.size(g[1])
                    if size == 1: t = '(char far *)' + (t if prec >= 14 else f'({t})')
                    elif size != self.new.size(('struct', g[0].tag)): raise Bad('difference of record pointers: ' + self.src(n))
                    out.append(t)
                return R(out[0] + self.text[n.kids[0].b:n.kids[1].a] + out[1], n.prec, ('int',), new=True)
            if ga and not gb: return R('', ot=('ptr', ga[1]), p=self.moved(ga[0], n.kids[1], 1 if op == '+' else -1, ga[1]), new=True)
            if gb and not ga and op == '+': return R('', ot=('ptr', gb[1]), p=self.moved(gb[0], n.kids[0], 1, gb[1]), new=True)
            va, vb = self.value(a), self.value(b)
            for v in (va, vb):
                if v.ot and v.ot[0] in ('ptr', 'array'): return self.splice(n, [va, vb], ('ptr', v.ot[1 if v.ot[0] == 'ptr' else 2]) if op == '+' else ('int',))
            return self.splice(n, [va, vb], self.wider(va, vb))
        if op in ('==', '!=', '<', '>', '<=', '>='):
            va, vb = self.value(a), self.value(b)
            if va.long or vb.long:
                sides = [self.unlong(v, k) for v, k in ((va, n.kids[0]), (vb, n.kids[1]))]
                return self.splice(n, sides, ('int',))
            return self.splice(n, [va, vb], ('int',))
        return self.splice(n, [a, b], self.wider(self.value(a), self.value(b)) if op not in ('&&', '||') else ('int',))

    def wider(self, a, b):
        for t in ('double', 'float', 'ulong', 'long', 'uint'):
            if (a.ot and a.ot[0] == t) or (b.ot and b.ot[0] == t): return (t,)
        return ('int',)

    def unlong(self, v, k):
        """A side of a comparison or assignment of pointers the shard writes as longs."""
        if v.long: return R(v.t, v.prec, v.ot, v.nt, v.p if not v.new else None, new=True)
        if v.src and v.src[0] == 'ptr': s = v.src[1]; return R(s.t, s.prec, s.ot, s.nt, new=True)
        if const(self.src(k)) == 0: return R('0', 15, ('int',), new=True)
        raise Bad('a pointer and a number: ' + self.src(k))

    def r_assign(self, n):
        a = self.render(n.kids[0]); b = self.render(n.kids[1]); va = self.value(a); vb = self.value(b)
        self.assigned(n.kids[0], va, b, n.kids[1])
        if va.long:
            if n.v != '=': raise Bad('arithmetic on a pointer: ' + self.src(n))
            try: vb = self.unlong(vb, n.kids[1])
            except Bad:         # a number kept where the pointer goes
                vb = R(f'(struct {va.nt[1][1]} far *)' + (vb.t if vb.prec >= 14 else f'({vb.t})'), 14, va.ot, va.nt, new=True)
            return self.splice(n, [self.unlong(va, n.kids[0]), vb], va.ot)
        if n.v != '=' and va.p is not None: raise Bad('step of a record pointer: ' + self.src(n))
        r = self.splice(n, [va, vb], va.ot, va.nt)
        if va.p is not None: r.p = P(f'({r.t})', va.p.tag); r.new = False
        return r

    def assigned(self, node, va, b, bn):
        if node.k == 'id' and node.v in self.loc:
            got = self.pointer(b)
            self.seen[node.v].append(got[0].tag if got and got[0].plain() or got and not got[0].off % self.new.size(('struct', got[0].tag)) else
                                     'null' if const(self.src(bn)) == 0 else None)

    def r_cond(self, n):
        ks = [self.render(k) for k in n.kids]; v = self.value(ks[1]); r = self.splice(n, ks, v.ot, v.nt)
        if v.p is not None: r.p = P(f'({r.t})', v.p.tag); r.new = False
        return r

    def r_comma(self, n):
        ks = [self.render(k) for k in n.kids]; v = self.value(ks[1]); r = self.splice(n, ks, v.ot, v.nt)
        if v.p is not None: r.p = P(f'({r.t})', v.p.tag); r.new = False
        return r

    # ---- functions
    def loctag(self, name):
        ty = self.loc[name]
        if ty[0] != 'ptr': return None
        return self.tagof(ty[1]) if self.tagof(ty[1]) else self.locals.get((self.fn, name))

    def declared(self, d, storage=''):
        """One local or parameter declarator with its record type."""
        name, tag = d
        return f'struct {tag} far *{name}'

    def function(self, it):
        text, name, head = it[1], it[2], it[3]
        self.fn = name; addr = self.symbols.get(name); addr = (addr[1], addr[2]) if addr else None
        self.addr = addr; self.ptags = {}
        ps = params(self.env, nocomment_keep(head)); self.loc = {n: t for n, t, _, _ in ps if n}
        self.seen = collections.defaultdict(list)
        for i, (n, t, a, b) in enumerate(ps):
            tag = names.PARAMS.get(addr, {}).get(i) or self.recs.param.get((addr, i))
            if n and t[0] == 'ptr' and tag and tag != 'char' and not self.tagof(t[1]): self.locals[(name, n)] = tag
        hp = head; edits = []
        for i, (n, t, a, b) in enumerate(ps):
            if n and names.PARAMS.get(addr, {}).get(i) == 'char': edits.append((a, b, f'char far *{n}'))
            elif n and self.loctag(n): edits.append((a, b, self.declared((n, self.loctag(n)))))
        for a, b, t in reversed(edits): hp = hp[:a] + t + hp[b:]
        hp = self.head_return(hp, name, addr)
        self.text = body = text[len(head):]; parts = body_parts(self.env, body); edits = []
        for part in parts:
            if part[0] == 'decl':
                for d in part[3]: self.loc[d[0]] = d[1]
        for part in parts:
            try:
                if part[0] in ('expr', 'ret'):
                    r = self.value(self.render(part[1])); t = self.outer(r)
                    if part[0] == 'ret': self.recs.returned(addr, r, self)
                    if t != self.src(part[1]): edits.append((part[1].a, part[1].b, t))
                else: edits += self.localdecl(part)
            except Bad as e:
                n = part[1] if part[0] != 'decl' else None
                self.recs.errors.append(f'{self.id} {name}: {e}   in   {(self.src(n) if n else body[part[1]:part[2]])[:160]}')
        for a, b, t in sorted(edits, reverse=True): body = body[:a] + t + body[b:]
        ren = names.LOCAL_NAMES.get(name)
        if ren: body = re.sub(r'\b(' + '|'.join(ren) + r')\b', lambda m: ren[m.group(1)], body)
        return hp + body

    def outer(self, r):
        return r.t

    def localdecl(self, part):
        _, a, b, ds, storage = part; out = []; changed = False; edits = []
        for name, ty, init, da, db in ds:
            tag = self.loctag(name) if ty[0] == 'ptr' else None
            if init is not None:
                r = self.render(init); v = self.value(r); self.assigned(N('id', 0, 0, v=name), None, r, init)
                if v.t != self.src(init): edits.append((init.a, init.b, v.t))
            if tag: changed = True
        for name, *_ in ds:
            if (self.fn, name) in names.LOCALS:
                assert len(ds) == 1
                init = next((e[2] for e in edits), self.src(ds[0][2]) if ds[0][2] is not None else None)
                return [(a, b, names.LOCALS[(self.fn, name)] + (' = ' + init if init is not None else '') + ';')]
        if not changed:
            st = self.text[a:ds[0][3]]; t = self.retype(st)
            return edits + ([(a, ds[0][3], t)] if t != st else [])
        d = Decl(self.text[a:b]); keep = []; spec = self.retype(d.spec)
        for (name, ty, init, da, db), dd in zip(ds, d.decls):
            tag = self.loctag(name) if ty[0] == 'ptr' else None
            it = next((e[2] for e in edits if init is not None and e[0] == init.a), self.src(init) if init is not None else None)
            one = f'struct {tag} far *{name}' if tag else spec + ' ' + self.text[da:db].split('=')[0].rstrip()
            if tag and 'static' in storage: one = 'static ' + one
            if it is not None: one += ' = ' + it
            # neighbours of the same type stay in one declaration
            if tag and keep and keep[-1][0] == tag: keep[-1][1] += ', far *' + one.split('far *', 1)[1]; continue
            if not tag and keep and keep[-1][0] == '': keep[-1][1] += ', ' + one[len(spec) + 1:]; continue
            keep.append([tag or '', one])
        return [(a, b, '; '.join(k[1] for k in keep) + ';')]

    def head_return(self, head, name, addr):
        tag = names.RETURNS.get(addr)
        if not tag: return self.retype(head)
        m = re.search(r'\b%s\s*\(' % name, head); before = head[:m.start()]
        lead = re.match(r'(?:\s|/\*.*?\*/)*', before, flags=re.S).group(0)
        loadds = '_loadds ' if re.search(r'\b_loadds\b', before) else ''
        return lead + f'struct {tag} far * far {loadds}' + self.retype(head[m.start():])

    # ---- the whole shard
    def run(self, final):
        self.log = []; out = []
        for it in self.items:
            if it[0] == 'func':
                a = self.symbols.get(it[2]); a = (a[1], a[2]) if a else None
                if final and self.recs.owner(a) != self.id and a in self.recs.heads:
                    # another shard's function, repeated here for its context: its type is all that is used
                    out.append(self.recs.heads[a](it[2]) + '\n'); continue
                out.append(self.function(it))
            elif it[0] == 'decl': out.append(self.decl(it[1]))
            else: out.append(it[1])
        text = ''.join(out)
        if final and self.added:
            text = '\n'.join(self.newdecl(n, a) for n, a in sorted(self.added.items(), key=lambda x: x[1])) + '\n' + text
        return text

    def newdecl(self, name, a):
        key = (a[1], a[2]); far = 'far ' if key in names.FAR else ''
        if key in names.DATA: return 'extern ' + names.DATA[key][1].replace('@', far + name) + ';'
        return f'extern char {name}[];'

    def decl(self, text):
        clean = nocomment(text); d = Decl(clean)
        words = set(re.findall(r'\w+', clean))
        if 'typedef' in d.storage:
            if any(dd['name'] in self.gone for dd in d.decls): return ''
            if words & set(self.gone): return ''            # an offset check of a dropped view
            return text
        out = []; changed = False
        for dd in d.decls:
            a = self.symbols.get(dd['name']); key = (a[1], a[2]) if a and a[0] == 'int' else self.data(dd['name'])
            if dd['isfunc'] and a and a[0] == 'int':
                t = self.proto(d.single(dd), dd['name'], key); changed = changed or t != d.single(dd); out.append(t); continue
            if key in names.DATA and not dd['isfunc'] and not (key in names.POOLS and self.env.vars[dd['name']] == ('array', None, ('char',))):
                far = far_object(clean, dd)
                out.append('extern ' + names.DATA[key][1].replace('@', ('far ' if far else '') + dd['name']) + ';'); changed = True; continue
            one = d.single(dd); t = re.sub(r'\bnear\s+(?=\w+\s*[\[;])', '', one)     # the object's own segment: near anyway
            changed = changed or t != one; out.append(t)
        if changed: return '\n'.join(out)
        return self.retype(text)

    def proto(self, text, name, addr):
        """A prototype with the record types the function's own definition has."""
        if addr in self.recs.heads: return self.recs.heads[addr](name)
        head = text.rstrip().rstrip(';'); ps = params(self.env, head)
        for i, (n, t, a, b) in reversed(list(enumerate(ps))):
            tag = (self.tagof(t[1]) or names.PARAMS.get(addr, {}).get(i) or self.recs.param.get((addr, i))) if t[0] == 'ptr' else None
            if tag: head = head[:a] + ('' if tag == 'char' else 'struct ') + f'{tag} far *{n or ""}' + head[b:]
        ex = 'extern ' if re.match(r'\s*extern\b', head) else ''
        tag = names.RETURNS.get(addr)
        if tag:
            m = re.search(r'\b%s\s*\(' % name, head); head = f'{ex}struct {tag} far * far ' + head[m.start():]
        return self.retype(head) + ';'


def nocomment_keep(s):
    return re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), s, flags=re.S)


def ctype_deref(ty):
    if not ty: return None
    return ty[1] if ty[0] == 'ptr' else ty[2] if ty[0] == 'array' else None


def far_object(text, d):
    for t in reversed(sig(text[d['a']:d['na']])):
        if t[3] == 'far': return True
        if t[3] == 'near': return False
        if t[3] not in cdecl.QUALS: return False
    return False


class Records:
    def __init__(self, header, import_name=None, owner=lambda a: None):
        self.heads = {}; self.owner = owner
        self.new = Env(); self.kernel = collections.defaultdict(lambda: None)
        if import_name:
            for mod, no in names.KERNEL: self.kernel[(mod, no)] = import_name(mod, no)
        for m in re.finditer(r'^struct (\w+) \{.*?^\};', nocomment(header), flags=re.S | re.M): declare(self.new, m.group(0))
        for tag, size in names.RECORDS.items():
            assert self.new.size(('struct', tag)) == size, (tag, self.new.size(('struct', tag)))
        self.new.tags.update(names.SDK_VIEWS)
        self.param = {}; self.args = collections.defaultdict(collections.Counter); self.errors = []; self.rets = collections.defaultdict(collections.Counter)

    def passed(self, addr, i, tag, unit, node):
        if const(unit.src(node)) == 0: return
        self.args[(addr, i)][tag] += 1

    def returned(self, addr, r, unit):
        got = unit.pointer(r); self.rets[addr][got[0].tag if got else None] += 1

    def prototype(self, name, text):
        """name -> the declaration other shards make of a function, from its definition."""
        head = nocomment(split(text + '\n')[0][3] if split(text + '\n')[0][0] == 'func' else next(x[3] for x in split(text + '\n') if x[0] == 'func'))
        head = re.sub(r'\s+', ' ', re.sub(r'\b(_loadds|register)\b', ' ', head)).strip()
        head = re.sub(r'\(\s+', '(', head); m = re.search(r'\b%s\s*\(' % name, head)
        return lambda as_: f'extern {head[:m.start()]}{as_}{head[m.start() + len(name):]};'

    def rewrite(self, shards, symbols):
        """{shard id: (text, added symbols)}: types of untyped locals and parameters are found first,
        by what is assigned to them and passed for them everywhere."""
        units = [Unit(self, sid, raw, symbols[sid]) for sid, raw in shards.items()]
        for turn in range(12):
            self.args.clear(); self.errors = []; self.rets.clear(); grew = False
            for u in units:
                for it in u.items:
                    if it[0] != 'func': continue
                    u.function(it)
                    for n, tags in u.seen.items():
                        real = {t for t in tags if t != 'null'}
                        if len(real) == 1 and None not in real and not u.loctag(n) and u.loc[n][0] == 'ptr' and (u.id, it[2], n) not in names.NOT_RECORDS:
                            u.locals[(it[2], n)] = real.pop(); grew = True
            for (addr, i), c in self.args.items():
                if len(c) == 1 and None not in c and (addr, i) not in self.param and i not in names.PARAMS.get(addr, {}):
                    self.param[(addr, i)] = next(iter(c)); grew = True
            if not grew: break
        for u in units:
            for it in u.items:
                a = u.symbols.get(it[2]) if it[0] == 'func' else None
                if a and self.owner((a[1], a[2])) == u.id:
                    text = u.function(it); self.heads[(a[1], a[2])] = self.prototype(it[2], text)
        self.errors = []
        res = {u.id: (u.run(True), dict(u.added)) for u in units}
        self.units = units
        return res
