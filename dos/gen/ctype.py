"""C types and expressions, enough to know which record an expression of the shards reads.

`Env` holds one set of declarations (typedefs, structure tags, objects); `declare` reads a
declaration into it; `parse` turns one expression into a tree of `N`.  Types are tuples:
('int',) ('uint',) ('char',) ... ('ptr', T) ('array', n, T) ('struct', tag) ('func', T).
"""
import re
import cdecl
from cdecl import sig, split_spec, split_top

SKIP = cdecl.MODS | cdecl.QUALS | cdecl.STORAGE
SIZES = {'char': 1, 'uchar': 1, 'int': 2, 'uint': 2, 'long': 4, 'ulong': 4, 'float': 4, 'double': 8,
         'ptr': 4, 'void': 1, 'func': 1}
NUMBERS = {'char', 'uchar', 'int', 'uint', 'long', 'ulong'}
OPS = sorted(['->', '++', '--', '<<=', '>>=', '<<', '>>', '<=', '>=', '==', '!=', '&&', '||',
              '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^='], key=len, reverse=True)


class Env:
    def __init__(self): self.typedefs = {'FILE': ('struct', 'FILE'), 'size_t': ('uint',)}; self.tags = {}; self.vars = {}; self.anon = 0

    def size(self, t):
        if t[0] == 'array': return (t[1] or 0) * self.size(t[2])
        if t[0] == 'struct': return self.tags[t[1]]['size'] if t[1] in self.tags else 0
        return SIZES[t[0]]

    def is_type(self, w): return w in self.typedefs or w in cdecl.TYPEKW or w in cdecl.TAGKW


def const(text):
    """The value of a constant integer expression, or None."""
    text = text.strip()
    if not re.fullmatch(r"[0-9a-fA-FxXuUlL+\-*/()\s<>&|]+", text): return None
    text = re.sub(r'\b(0[xX][0-9a-fA-F]+|\d+)[uUlL]+\b', r'\1', text)
    try: return int(eval(text.replace('/', '//'), {'__builtins__': {}}))
    except Exception: return None


def close(T, i):
    """Index of the bracket that closes T[i]."""
    op = T[i][3]; cl = {'(': ')', '[': ']', '{': '}'}[op]; d = 0
    for j in range(i, len(T)):
        if T[j][3] == op: d += 1
        elif T[j][3] == cl:
            d -= 1
            if d == 0: return j
    raise ValueError('unbalanced ' + op)


def base_type(env, toks, text):
    words = [t[3] for t in toks if t[3] not in SKIP]
    for i, w in enumerate(words):
        if w in cdecl.TAGKW:
            if w == 'enum': return ('int',)
            tag = words[i + 1] if i + 1 < len(words) and words[i + 1] != '{' else None
            if tag is None: env.anon += 1; tag = f'@{env.anon}'
            br = next((j for j, t in enumerate(toks) if t[3] == '{'), None)
            if br is not None:
                body = text[toks[br][2]:toks[close(toks, br)][1]]
                mem = {}; off = 0; order = []
                for part in body.split(';'):
                    if not part.strip(): continue
                    for n, ty in declare(env, part + ';'):
                        if re.search(r'\bnear\s*\*', part): ty = ('int',)         # a near pointer is a word
                        mem[n] = (off, ty); order.append(n); off += env.size(ty)
                env.tags[tag] = dict(size=off, mem=mem, order=order)
            return ('struct', tag)
        if w in env.typedefs: return env.typedefs[w]
    un = 'unsigned' in words
    for w in ('char', 'long'):
        if w in words: return (('u' if un else '') + w,)
    for w in ('float', 'double', 'void'):
        if w in words: return (w,)
    return ('uint',) if un else ('int',)


def declarator(env, toks, text, ty):
    """(name, type) of one declarator (name may be None)."""
    toks = [t for t in toks if t[3] not in cdecl.MODS and t[3] not in cdecl.QUALS]
    d = 0
    for i, t in enumerate(toks):
        d += t[3] in '([{'; d -= t[3] in ')]}'
        if t[3] == '=' and d == 0: toks = toks[:i]; break
    i = 0
    while i < len(toks) and toks[i][3] == '*': ty = ('ptr', ty); i += 1
    name = None; inner = None
    if i < len(toks) and toks[i][0] == 'word' and not toks[i][3][0].isdigit(): name = toks[i][3]; i += 1
    elif i < len(toks) and toks[i][3] == '(' and i + 1 < len(toks) and toks[i + 1][3] in ('*', '('):
        j = close(toks, i); inner = toks[i + 1:j]; i = j + 1
    suf = []
    while i < len(toks) and toks[i][3] in '[(':
        j = close(toks, i); suf.append((toks[i][3], text[toks[i][2]:toks[j][1]])); i = j + 1
    for op, body in reversed(suf):
        ty = ('array', const(body), ty) if op == '[' else ('func', ty)
    if inner is not None: return declarator(env, inner, text, ty)
    return name, ty


def declare(env, text):
    toks = sig(text)[:-1]
    if not toks: return []
    i, storage, _ = split_spec(toks)
    b = base_type(env, toks[:i], text)
    out = [declarator(env, part, text, b) for part in split_top(toks[i:]) if part]
    if 'typedef' in storage:
        for n, ty in out: env.typedefs[n] = ty
    return out


def params(env, head):
    """[(name, type, start, end)] of a function head's parameters."""
    T = sig(head); i = len(T) - 1; d = 0
    while True:
        d += T[i][3] == ')'; d -= T[i][3] == '('
        if d == 0: break
        i -= 1
    out = []
    for part in split_top(T[i + 1:-1]):
        if not part or (len(part) == 1 and part[0][3] == 'void'): continue
        k, _, _ = split_spec(part)
        n, ty = declarator(env, part[k:], head, base_type(env, part[:k], head))
        out.append((n, ('ptr', ty[2]) if ty[0] == 'array' else ty, part[0][1], part[-1][2]))
    return out


def merged(text):
    """Significant tokens with the operators of several characters put together."""
    T = sig(text); out = []; i = 0
    while i < len(T):
        if T[i][0] == 'punct':
            for op in OPS:
                n = len(op)
                if text.startswith(op, T[i][1]): out.append(('punct', T[i][1], T[i][1] + n, op)); i += n; break
            else: out.append(T[i]); i += 1
        elif T[i][0] == 'word' and T[i][3][0].isdigit() and i + 2 < len(T) and T[i + 1][3] == '.' and T[i + 1][1] == T[i][2]:
            j = i + 2 if T[i + 2][1] == T[i + 1][2] and T[i + 2][0] == 'word' else i + 1
            out.append(('word', T[i][1], T[j][2], text[T[i][1]:T[j][2]])); i = j + 1
        else: out.append(T[i]); i += 1
    return out


class N:
    """One node: kind, character span, children, and a value (operator, name or type)."""
    __slots__ = ('k', 'a', 'b', 'kids', 'v', 'prec', 'ta')

    def __init__(self, k, a, b, kids=(), v=None, prec=15, ta=None):
        self.k = k; self.a = a; self.b = b; self.kids = list(kids); self.v = v; self.prec = prec; self.ta = ta


BIN = [{'||'}, {'&&'}, {'|'}, {'^'}, {'&'}, {'==', '!='}, {'<', '>', '<=', '>='}, {'<<', '>>'}, {'+', '-'}, {'*', '/', '%'}]
ASSIGN = {'=', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<=', '>>='}


class Parser:
    def __init__(self, env, text, T): self.env = env; self.text = text; self.T = T; self.i = 0

    def t(self): return self.T[self.i][3] if self.i < len(self.T) else None

    def kind(self): return self.T[self.i][0]

    def expr(self):
        a = self.assign()
        while self.t() == ',':
            self.i += 1; b = self.assign(); a = N('comma', a.a, b.b, [a, b], prec=1)
        return a

    def assign(self):
        a = self.cond()
        if self.t() in ASSIGN and self.kind() == 'punct':
            op = self.t(); self.i += 1; b = self.assign(); return N('assign', a.a, b.b, [a, b], op, 2)
        return a

    def cond(self):
        c = self.binary(0)
        if self.t() == '?':
            self.i += 1; x = self.expr(); assert self.t() == ':'; self.i += 1; y = self.cond()
            return N('cond', c.a, y.b, [c, x, y], prec=3)
        return c

    def binary(self, lv):
        if lv == len(BIN): return self.unary()
        a = self.binary(lv + 1)
        while self.t() in BIN[lv] and self.kind() == 'punct':
            op = self.t(); self.i += 1; b = self.binary(lv + 1)
            a = N('bin', a.a, b.b, [a, b], op, 4 + lv)
        return a

    def typename(self, i, j):
        part = self.T[i:j]; k, _, _ = split_spec(part)
        return declarator(self.env, part[k:], self.text, base_type(self.env, part[:k], self.text))[1]

    def unary(self):
        k, a, b, t = self.T[self.i]
        if k == 'punct' and t in ('*', '&', '+', '-', '!', '~', '++', '--'):
            self.i += 1; e = self.unary(); return N('unary', a, e.b, [e], t, 14)
        if t == 'sizeof':
            self.i += 1
            if self.t() == '(' and self.env.is_type(self.T[self.i + 1][3]):
                j = close(self.T, self.i); ty = self.typename(self.i + 1, j)
                n = N('sizeof', a, self.T[j][2], [], ty, 14, (self.T[self.i][2], self.T[j][1])); self.i = j + 1; return n
            e = self.unary(); return N('sizeof', a, e.b, [e], None, 14)
        if t == '(' and self.env.is_type(self.T[self.i + 1][3]):
            j = close(self.T, self.i); ty = self.typename(self.i + 1, j)
            ta = (self.T[self.i][2], self.T[j][1]); self.i = j + 1
            e = self.unary(); return N('cast', a, e.b, [e], ty, 14, ta)
        return self.postfix()

    def postfix(self):
        k, a, b, t = self.T[self.i]
        if t == '(':
            self.i += 1; e = self.expr(); assert self.t() == ')', self.text[a:a + 80]
            n = N('paren', a, self.T[self.i][2], [e]); self.i += 1
        elif k == 'str':
            self.i += 1
            while self.i < len(self.T) and self.kind() == 'str': b = self.T[self.i][2]; self.i += 1
            n = N('str', a, b)
        elif k == 'chr': n = N('num', a, b, v=None); self.i += 1
        elif k == 'word': n = N('num' if t[0].isdigit() else 'id', a, b, v=t); self.i += 1
        else: raise ValueError(f'expression expected at {self.text[max(0, a - 40):a + 40]!r}')
        while self.i < len(self.T):
            t = self.t()
            if self.kind() != 'punct': break
            if t == '[':
                self.i += 1; e = self.expr(); assert self.t() == ']'
                n = N('index', n.a, self.T[self.i][2], [n, e]); self.i += 1
            elif t == '(':
                self.i += 1; args = []
                while self.t() != ')':
                    args.append(self.assign())
                    if self.t() == ',': self.i += 1
                n = N('call', n.a, self.T[self.i][2], [n] + args); self.i += 1
            elif t in ('.', '->'):
                self.i += 1; n = N('member' if t == '.' else 'arrow', n.a, self.T[self.i][2], [n], self.t()); self.i += 1
            elif t in ('++', '--'):
                n = N('post', n.a, self.T[self.i][2], [n], t); self.i += 1
            else: break
        return n


def body_parts(env, text):
    """The expressions and declarations of a function body: ('expr', N) and
    ('decl', start, end, [(name, type, initialiser or None)])."""
    P = Parser(env, text, merged(text)); T = P.T; out = []

    def group():
        assert P.t() == '('; P.i += 1
        out.append(('expr', P.expr())); assert P.t() == ')'; P.i += 1
    while P.i < len(T):
        k, a, b, t = T[P.i]
        if t in ('{', '}', ';'): P.i += 1; continue
        if k == 'word':
            if t in ('if', 'while', 'switch'): P.i += 1; group(); continue
            if t == 'for':
                P.i += 2
                for stop in (';', ';', ')'):
                    if P.t() != stop: out.append(('expr', P.expr()))
                    assert P.t() == stop; P.i += 1
                continue
            if t == 'return':
                P.i += 1
                if P.t() != ';': out.append(('ret', P.expr()))
                continue
            if t == 'case':
                P.i += 1; out.append(('expr', P.cond())); assert P.t() == ':'; P.i += 1; continue
            if t in ('else', 'do'): P.i += 1; continue
            if t in ('break', 'continue'): P.i += 1; continue
            if t == 'goto': P.i += 2; continue
            if P.i + 1 < len(T) and T[P.i + 1][3] == ':': P.i += 2; continue
            if env.is_type(t) or t in cdecl.STORAGE or t in cdecl.QUALS:
                j = P.i; d = 0
                while not (T[j][3] == ';' and d == 0):
                    d += T[j][3] in '([{'; d -= T[j][3] in ')]}'; j += 1
                st = T[P.i:j]; n, storage, _ = split_spec(st); bt = base_type(env, st[:n], text); ds = []
                for part in split_top(st[n:]):
                    name, ty = declarator(env, part, text, bt); init = None
                    e = next((x for x, q in enumerate(part) if q[3] == '='), None)
                    if e is not None and part[e + 1][3] != '{':
                        q = Parser(env, text, part[e + 1:]); init = q.assign(); assert q.i == len(q.T)
                    ds.append((name, ty, init, part[0][1], part[-1][2]))
                out.append(('decl', a, T[j][2], ds, storage)); P.i = j + 1; continue
        out.append(('expr', P.expr())); assert P.t() == ';', text[a:a + 120]
    return out
