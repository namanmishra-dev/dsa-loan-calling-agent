import time
import httpx

base = 'http://127.0.0.1:8000'
# Wait for health
for _ in range(20):
    try:
        r = httpx.get(f'{base}/health', timeout=1.0)
        if r.status_code == 200:
            break
    except Exception:
        pass
    time.sleep(0.5)

print('Server ready, testing confirm-number...')
# No digits (use_called=1)
r = httpx.post(f'{base}/voice/confirm-number?name=Naman+Mishra&phone=%2B916386989874&use_called=1', data={'CallSid':'TESTSID'}, timeout=10.0)
print('NO DIGITS STATUS', r.status_code)
print(r.text[:2000])

# With digits
r2 = httpx.post(f'{base}/voice/confirm-number?name=Naman+Mishra&phone=%2B916386989874', data={'CallSid':'TESTSID','Digits':'9876543210'}, timeout=10.0)
print('\nWITH DIGITS STATUS', r2.status_code)
print(r2.text[:2000])
