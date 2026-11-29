import re, glob
def ctx(t, pat, n=1, w=250):
    out = []
    for m in list(re.finditer(pat, t))[:n]:
        out.append(t[max(0, m.start()-w): m.end()+w].replace('\n', ' '))
    return out
m = open('scripts/_probe/rvce-pla_assets_main-C9dPAgTs.js', encoding='utf8').read()
s = open('scripts/_probe/rvce-pla_assets_supabase-DoqxQwcL.js', encoding='utf8').read()
for name, t in [('main', m), ('supa', s)]:
    print('#####', name)
    for pat in [r'sb_publishable_[A-Za-z0-9_\-]+', r'supabase\.co', r'from\("placement_offers"\)', r'VITE_[A-Z_]+']:
        for c in ctx(t, pat, 2): print('--', pat, '::', c)
l = open('scripts/_probe/www.last_assets_index-CXMUzei7.js', encoding='utf8').read()
print('#####', 'lmpp')
for pat in [r'fetch\(', r'axios', r'/api/', r'firebase', r'supabase', r'appspot', r'workers\.dev', r'baseURL', r'interview experience', r'Interview Experience']:
    cs = ctx(l, pat, 2, 150)
    print('--', pat, len(re.findall(pat, l)))
    for c in cs: print('   ', c)
