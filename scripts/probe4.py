import urllib.request as u, urllib.error
H = {'User-Agent': 'RVCE-Campus-KB-Bot/0.1', 'Accept': 'application/json'}
B = 'https://www.lastminuteplacementprep.in'
for p in ['/api/companies/names', '/api/companies', '/api/companies/home-stats', '/api/experiences', '/api/companies/placement-hub-settings', '/api/events', '/api/leaderboard']:
    try:
        r = u.urlopen(u.Request(B + p, headers=H), timeout=60); b = r.read()
        print('==', p, r.status, r.headers.get('content-type'), len(b)); print(b[:400].decode('utf8', 'replace'))
    except urllib.error.HTTPError as e:
        print('==', p, 'HTTP', e.code, e.read()[:200])
    except Exception as e:
        print('==', p, 'ERR', repr(e))
