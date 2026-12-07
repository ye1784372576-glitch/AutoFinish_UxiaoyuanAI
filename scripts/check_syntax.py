import pathlib, sys

bad = []
for p in sorted(pathlib.Path('.').rglob('*.py')):
    if '.venv' in p.parts or '__pycache__' in p.parts:
        continue
    try:
        compile(p.read_text(encoding='utf-8'), str(p), 'exec')
    except SyntaxError as e:
        bad.append('%s:%s %s' % (p, e.lineno, e.msg))

print('BAD: ' + '; '.join(bad) if bad else 'OK')
sys.exit(1 if bad else 0)