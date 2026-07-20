import httpx

print('NO DIGITS (use_called=1)')
r = httpx.post('http://127.0.0.1:8000/voice/confirm-number?name=Naman+Mishra&phone=%2B916386989874&use_called=1', data={'CallSid':'TESTSID'})
print(r.status_code)
print(r.text)

print('\nWITH DIGITS')
r2 = httpx.post('http://127.0.0.1:8000/voice/confirm-number?name=Naman+Mishra&phone=%2B916386989874', data={'CallSid':'TESTSID','Digits':'9876543210'})
print(r2.status_code)
print(r2.text[:2000])
