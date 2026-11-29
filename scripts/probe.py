import urllib.request as u, re, os, glob
H = {'User-Agent': 'RVCE-Campus-KB-Bot/0.1'}
os.makedirs('scripts/_probe', exist_ok=True)
def g(x):
    return u.urlopen(u.Request(x, headers=H), timeout=60).read().decode('utf8', 'replace')
for base, paths in [('https://rvce-placements-2027.pages.dev', ['/offers', '/assets/main-C9dPAgTs.js', '/assets/supabase-DoqxQwcL.js', '/sitemap.xml']),
                    ('https://www.lastminuteplacementprep.in', ['/assets/index-CXMUzei7.js'])]:
    for p in paths:
        try:
            t = g(base + p)
            f = 'scripts/_probe/' + base.split('//')[1][:8] + p.replace('/', '_')
            open(f, 'w', encoding='utf8').write(t); print(p, len(t))
        except Exception as e:
            print(p, 'ERR', e)
for f in glob.glob('scripts/_probe/*'):
    t = open(f, encoding='utf8').read()
    print('==', f)
    for m in sorted(set(re.findall(r'https?://[A-Za-z0-9._/\-]+', t))):
        if not any(k in m for k in ['w3.org', 'fonts.g', 'react', 'schema.org', 'github', 'mozilla', 'reactjs']): print(m)
    for m in re.findall(r'eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}', t)[:2]: print('JWT', m[:40], '...')
    for m in sorted(set(re.findall(r'\.from\(["\']([A-Za-z_]+)["\']\)', t))): print('table', m)
    for m in sorted(set(re.findall(r'\.rpc\(["\']([A-Za-z_]+)["\']', t))): print('rpc', m)
