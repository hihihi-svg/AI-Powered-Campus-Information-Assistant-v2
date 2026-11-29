import re
l = open('scripts/_probe/www.last_assets_index-CXMUzei7.js', encoding='utf8').read()
i = l.find('const Hx={SUBMISSIONS')
print(l[i-1500:i+600])
print('=====')
for m in list(re.finditer(r'Hx\.(COMPANIES|EXPERIENCES)', l))[:6]:
    print('>>', l[max(0, m.start()-200): m.end()+250].replace('\n', ' '))
print('=====')
for m in list(re.finditer(r'/api/[A-Za-z_/\-:${}.]+', l)):
    pass
print(sorted(set(re.findall(r'/api/[A-Za-z_/\-]+', l)))[:80])
