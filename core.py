"""Pure nickname/state policy. No Discord dependency."""
LIMIT = 32

def shorten(s, n):
    if len(s) <= n: return s
    if n <= 1: return s[:max(n,0)]
    cut = s[:n-1].rstrip()
    boundary = cut.rfind(' ')
    if boundary >= max(2, n//2): cut = cut[:boundary]
    return cut.rstrip() + '…'

def nickname(alias, character, mode='full', enabled=True, in_voice=True):
    alias = alias or 'Player'
    character = ' '.join(character.split())
    if not enabled or not in_voice or not character: return alias
    first = character.split()[0]
    last = character.partition(' ')[2] or first
    fallback = last if mode == 'last' else first
    preferred = character if mode in ('full','adaptive') else fallback
    for name in (preferred, fallback):
        if len(alias)+len(name)+3 <= LIMIT: return f'{alias} ({name})'
    # Preserve some of both names even for exceptionally long character names.
    name = shorten(fallback, LIMIT-3-min(len(alias), 8))
    base = shorten(alias, LIMIT-3-len(name))
    return f'{base} ({name})'

def new_profile(raw):
    return dict(baseline=raw, override=None, character='', mode='full', enabled=True,
                scope='voice', generated=None, owns_nick=False, suppressed=False, source='manual')

def migrate(p, raw):
    if 'baseline' in p: return p
    old = p.copy(); p.clear(); p.update(new_profile(old.get('original_nick',raw)))
    p.update(override=old.get('alias'), character=old.get('character',''), mode=old.get('mode','first'), enabled=old.get('enabled',True))
    # Old builds did not record their own writes. Only claim an exact legacy output.
    alias=p['override'] or ''; char=p['character']; avail=32-len(alias)-3
    name=char.split()[0] if char and p['mode']=='first' else char
    if len(name)>avail and avail>0: name=name[:avail-1]+'…' if avail>1 else name[:1]
    legacy=f'{alias} ({name})' if char and avail>0 else alias
    if raw == legacy and raw != p['baseline']:
        p.update(generated=raw, owns_nick=True)
    elif raw == alias and raw != p['baseline']:
        p.update(generated=raw, owns_nick=True)
    else: p['baseline']=raw
    return p

def observe(p, raw, in_voice):
    """An externally chosen name wins. Never strip arbitrary parentheses."""
    if p['owns_nick'] and raw == p['generated']: return False
    if raw != p['baseline'] or p['owns_nick']:
        was_ours=p['owns_nick']
        p.update(baseline=raw, generated=None, owns_nick=False)
        if in_voice and was_ours: p['suppressed']=True
        return True
    return False

def desired(p, raw, display, in_voice):
    active=p['enabled'] and p['character'] and (p['scope']=='always' or in_voice) and not p['suppressed']
    if active:
        return nickname(p['override'] or p['baseline'] or display, p['character'], p['mode'])
    return p['baseline'] if p['owns_nick'] else raw
