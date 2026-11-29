import re
p = 'All mail Including Spam and Trash-002.mbox'
with open(p, 'rb') as f:
    head = f.read(200000)
lines = head.split(b'\n')
print(lines[0][:120])
hn = []
for l in lines[1:80]:
    if l.strip() == b'': break
    m = re.match(rb'^([A-Za-z\-]+):', l)
    if m: hn.append(m.group(1).decode())
print(hn)
print('From-lines in first 200KB:', len(re.findall(rb'(?m)^From \S+ +\w{3} +\w{3} +\d+ ', head)))
