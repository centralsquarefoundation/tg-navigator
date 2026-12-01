"""Colours as data: resolve a state's brand and each guide family's printed colours into app tokens.

No colour values live here. They come from:
  states/<state>/state.json      "brand": {"colors": {...}}        app header, buttons, links, logos
  guides/*.profile.json          "print_colors": {...}             colours printed on the guide pages
  (a guide in state.json may carry its own "print_colors" to override its profile's, key by key)

This module only derives what the data leaves out (pale tints, readable text on a coloured band)
and checks contrast. A colour given in the data that makes text unreadable is an error and
blocks publishing; it is never silently replaced.

print_colors (all optional; anything missing falls back to the app's neutral look):
  "lesson_band": "#f07e29"              the band at the top of a lesson page in print (chapter/week band)
  "sections": [{"heading": "पठन", "color": "#8ea2cd", "tint": "#d9dbea"}, ...]
        a lesson section whose printed heading starts with "heading" gets that band colour;
        "tint" is the pale colour printed behind its sub-steps (derived if left out)
  "default_section": {"color": ..., "tint": ...}   for sections that match no heading
  "source": "where the colours were sampled"        for people; not used by the app
"""
import re

WHITE, INK = '#ffffff', '#0f1f33'
NORMAL_TEXT = 4.5   # WCAG AA for body-size text
LARGE_UI = 3.0      # WCAG AA for large/bold text and UI marks


def _rgb(h):
    h = h.strip().lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    if not re.fullmatch(r'[0-9a-fA-F]{6}', h):
        raise ValueError(f'not a #rrggbb colour: {h!r}')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return '#' + ''.join(f'{max(0, min(255, round(c))):02x}' for c in rgb)


def mix(a, b, t):
    """t of colour a over (1 - t) of colour b."""
    ra, rb = _rgb(a), _rgb(b)
    return _hex(tuple(x * t + y * (1 - t) for x, y in zip(ra, rb)))


def luminance(h):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in _rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def on(bg):
    """The more readable of white and ink on bg."""
    return WHITE if contrast(WHITE, bg) >= contrast(INK, bg) else INK


def readable_ink(c, *bgs):
    """c darkened just enough to be body text on every bg (for links/labels in the brand colour)."""
    bgs = bgs or (WHITE,)
    t = 1.0
    out = c
    while min(contrast(out, bg) for bg in bgs) < NORMAL_TEXT and t > 0:
        t -= 0.05
        out = mix(c, '#000000', t)
    return out


def _need(errors, where, fg, bg, minimum):
    r = contrast(fg, bg)
    if r < minimum:
        errors.append(f'{where}: text {fg} on {bg} has contrast {r:.2f}, needs {minimum}')


def resolve_brand(brand, errors):
    """state.json brand.colors -> the full set of CSS tokens the app uses."""
    given = {k: v for k, v in (brand or {}).get('colors', {}).items()}
    for k in ('brand', 'accent'):
        if k not in given:
            errors.append(f'state.json brand.colors.{k} is missing (the app has no built-in brand colour)')
    if errors:
        return {}
    try:
        for v in given.values():
            _rgb(v)
    except ValueError as e:
        errors.append(f'state.json brand.colors: {e}')
        return {}
    t = dict(given)
    t.setdefault('brand-dark', mix(t['brand'], '#000000', 0.7))
    t.setdefault('brand-tint', mix(t['brand'], WHITE, 0.1))
    t.setdefault('accent-tint', mix(t['accent'], WHITE, 0.2))
    t.setdefault('on-brand', on(t['brand']))
    t.setdefault('on-accent', on(t['accent']))
    t.setdefault('brand-ink', readable_ink(t['brand'], WHITE, t['brand-tint']))
    # header, hero and lesson banner print white-or-ink text on the brand colour
    _need(errors, 'brand.colors on-brand over brand', t['on-brand'], t['brand'], NORMAL_TEXT)
    _need(errors, 'brand.colors on-accent over accent', t['on-accent'], t['accent'], NORMAL_TEXT)
    _need(errors, 'brand.colors brand-ink (links) over white', t['brand-ink'], WHITE, NORMAL_TEXT)
    _need(errors, 'brand.colors brand-ink over brand-tint', t['brand-ink'], t['brand-tint'], NORMAL_TEXT)
    # the accent marks the current tab and the Today kicker on the brand colour
    _need(errors, 'brand.colors accent over brand (tab mark, kicker)', t['accent'], t['brand'], LARGE_UI)
    # fallback section colours (used only where a guide prints no colour for a section): the
    # state's own brand and accent at different strengths, so no palette is built into the app
    fallback = [t['accent'], mix(t['brand'], WHITE, 0.45), mix(t['accent'], WHITE, 0.55),
                mix(t['brand'], WHITE, 0.7), t['brand']]
    for n in range(1, 6):
        t.setdefault(f'band-{n}', fallback[n - 1])
        if f'band-{n}' in t:
            t.setdefault(f'band-{n}-tint', mix(t[f'band-{n}'], WHITE, 0.12))
            t.setdefault(f'on-band-{n}', on(t[f'band-{n}']))
            _need(errors, f'brand.colors on-band-{n}', t[f'on-band-{n}'], t[f'band-{n}'], NORMAL_TEXT)
    return t


def _band(spec, where, errors):
    try:
        color = _hex(_rgb(spec['color']))
        tint = _hex(_rgb(spec['tint'])) if spec.get('tint') else mix(color, WHITE, 0.15)
    except (KeyError, ValueError) as e:
        errors.append(f'{where}: {e}')
        return None
    b = {'color': color, 'tint': tint, 'on': spec.get('on') or on(color)}
    _need(errors, f'{where} heading text', b['on'], color, NORMAL_TEXT)
    _need(errors, f'{where} body text on tint', INK, tint, NORMAL_TEXT)
    return b


def _norm(s):
    return re.sub(r'\s+', ' ', (s or '').strip())


def resolve_print(profile_colors, override, where, errors):
    """-> {'lessonBand': {...}|None, 'bands': [...], 'match': [(heading, idx)], 'default': idx|None}"""
    pc = dict(profile_colors or {}) | dict(override or {})
    out = {'lessonBand': None, 'bands': [], 'match': [], 'default': None}
    if pc.get('lesson_band'):
        b = _band({'color': pc['lesson_band']}, f'{where} print_colors.lesson_band', errors)
        if b:
            out['lessonBand'] = {'color': b['color'], 'on': b['on']}
    for i, s in enumerate(pc.get('sections', [])):
        b = _band(s, f'{where} print_colors.sections[{i}] «{s.get("heading")}»', errors)
        if b and s.get('heading'):
            out['match'].append((_norm(s['heading']), len(out['bands'])))
            out['bands'].append(b)
    if pc.get('default_section'):
        b = _band(pc['default_section'], f'{where} print_colors.default_section', errors)
        if b:
            out['default'] = len(out['bands'])
            out['bands'].append(b)
    # longest printed heading first, so "डिकोडिंग एवं पठन-लेखन" can differ from "डिकोडिंग"
    out['match'].sort(key=lambda m: -len(m[0]))
    return out


def band_for(heading, pr):
    h = _norm(heading)
    for prefix, idx in pr['match']:
        if h == prefix or h.startswith(prefix):
            return idx
    return pr['default']


def css_root(tokens):
    return ':root{' + ''.join(f'--{k}:{v};' for k, v in tokens.items()) + '}'
