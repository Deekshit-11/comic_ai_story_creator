import requests
from urllib.parse import urlencode
import re

params = {'q': 'doraemon cartoon', 'tbm': 'isch', 'hl': 'en', 'tbs': 'itp:photo'}
url = 'https://www.google.com/search?' + urlencode(params)

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
}

r = requests.get(url, headers=headers, timeout=10)
print('Status:', r.status_code)
print('HTML length:', len(r.text))

# Test all patterns
p1 = re.findall(r'"ou":"(https?://[^"]+)"', r.text)
p2 = re.findall(r'imgurl=(https?://[^&"]+)', r.text)
p3 = re.findall(r'"(https?://(?!encrypted-tbn)[^"]+\.(?:jpg|jpeg|png|webp))"', r.text)

print('Pattern1 (ou):', len(p1), '-', p1[0][:80] if p1 else 'NONE')
print('Pattern2 (imgurl):', len(p2), '-', p2[0][:80] if p2 else 'NONE')
print('Pattern3 (direct):', len(p3), '-', p3[0][:80] if p3 else 'NONE')

# Try downloading first found image
all_urls = p1 or p2 or p3
if all_urls:
    print('\nTrying to download:', all_urls[0][:80])
    try:
        img_r = requests.get(all_urls[0], headers=headers, timeout=10)
        print('Image status:', img_r.status_code)
        print('Image size:', len(img_r.content), 'bytes')
        print('Content-Type:', img_r.headers.get('Content-Type'))
    except Exception as e:
        print('Download error:', e)
else:
    print('\nNO URLS FOUND — Google is blocking scraping')
    # Save HTML for inspection
    with open('google_response.html', 'w', encoding='utf-8') as f:
        f.write(r.text)
    print('Saved google_response.html — open it to inspect')