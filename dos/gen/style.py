"""Presentation pass. Control-flow changes must pass the whole-DLL comparison."""
import re


def finish(text):
    def bank(m):
        body = m[0]
        # These two direct returns keep BC's shared epilogue byte for byte.
        sites = list(re.finditer(r'goto (zero|unknown|printed);', body))
        for index in (3, 1):
            site = sites[index]
            replacement = {'zero': 'return 0;', 'printed': 'outprf(usrnum); return 0;'}[site[1]]
            body = body[:site.start()] + replacement + body[site.end():]
        body = body.replace('printed:\n', '')
        # Keep the original block order while expressing forward branches as scopes.
        body = re.sub(r'if \(!sameas\(([^\n]+)\)\)\n        goto withdrawal;', r'if (sameas(\1)) {', body)
        body = body.replace('withdrawal:\n', '    }\n')
        body = re.sub(r'if \(!sameas\(([^\n]+)\)\)\n        goto balance;', r'if (sameas(\1)) {', body)
        body = body.replace('balance:\n', '    }\n')
        body = body.replace('if (game_registered)\n        goto withdraw_enabled;', 'if (!game_registered) {')
        body = body.replace('withdraw_enabled:\n', '    }\n')
        body = re.sub(r'if \(!sameas\(([^\n]+)\)\)\n        goto unknown;', r'if (sameas(\1)) {', body)
        body = body.replace('unknown:\n', '    }\n')
        body = body.replace('        goto zero;\n    }', '    } else {', 1)
        body = body.replace('zero:\n', '    }\nzero:\n')
        body = body.replace('goto zero;', 'goto handled; /* (sic) BC shares the earlier return. */')
        body = body.replace('zero:\n', 'handled:\n')
        body = body.replace('goto disabled;', 'goto registration_disabled; /* (sic) Keep BC shared rejection block. */')
        body = body.replace('disabled:\n', 'registration_disabled:\n')
        body = body.replace('outprf(usrnum); return 0;', 'outprf(usrnum);\nreturn 0;')
        # Indent the resulting scopes without changing any tokens.
        lines = []; depth = 0; unbraced = False
        for line in body.splitlines():
            line = line.strip()
            closing = line.startswith('}')
            if closing: depth -= 1
            is_label = line.endswith(':')
            lines.append(('' if is_label else '    ' * (depth + int(unbraced))) + line)
            clean = re.sub(r'/\*.*?\*/', '', line)
            depth += clean.count('{') - clean.count('}') + int(closing)
            unbraced = line.startswith('if (') and line.endswith(')')
        assert depth == 0
        return '\n'.join(lines)
    text = text.replace('int barrier=0;', 'int barrier=0; /* (sic) Preserve BC scheduling barrier. */')
    return re.sub(r'int far _loadds bank_room_\d+\(void\)\n\{.*?\n\}', bank, text, flags=re.S)
