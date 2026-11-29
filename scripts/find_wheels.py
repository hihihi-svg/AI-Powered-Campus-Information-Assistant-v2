import urllib.request
import re

url = "https://abetlen.github.io/llama-cpp-python/whl/cpu/llama-cpp-python/"
with urllib.request.urlopen(url) as r:
    content = r.read().decode("utf-8")
    matches = re.findall(r'href="([^"]+win_amd64\.whl[^"]*)"', content)
    print("Total win_amd64 wheels:", len(matches))
    for m in matches[:25]:
        filename = m.split("/")[-1].split("#")[0]
        print(filename, "-->", m.split("#")[0])
