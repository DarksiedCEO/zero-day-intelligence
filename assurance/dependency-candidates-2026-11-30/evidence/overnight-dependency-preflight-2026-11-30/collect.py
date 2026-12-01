"""Read-only official public metadata/pages. No package download, installation or code execution."""
from pathlib import Path
import datetime,hashlib,json,urllib.request,urllib.error
O=Path(__file__).resolve().parent;raw=O/'raw';raw.mkdir(exist_ok=True)
URLS={
'psycopg-index':'https://pypi.org/pypi/psycopg/json',
'psycopg-binary-index':'https://pypi.org/pypi/psycopg-binary/json',
'psycopg-c-index':'https://pypi.org/pypi/psycopg-c/json',
'psycopg-3310':'https://pypi.org/pypi/psycopg/3.3.10/json',
'psycopg-binary-3310':'https://pypi.org/pypi/psycopg-binary/3.3.10/json',
'psycopg-c-339':'https://pypi.org/pypi/psycopg-c/3.3.9/json',
'psycopg-install':'https://www.psycopg.org/psycopg3/docs/basic/install.html',
'psycopg-news':'https://www.psycopg.org/psycopg3/docs/news.html',
'openssl-downloads':'https://openssl-library.org/source/',
'openssl-vulnerabilities-35':'https://openssl-library.org/news/vulnerabilities-3.5/',
'openssl-vulnerabilities-36':'https://openssl-library.org/news/vulnerabilities-3.6/',
'postgres-build':'https://www.postgresql.org/docs/18/install-make.html',
'postgres-libpq-connect':'https://www.postgresql.org/docs/18/libpq-connect.html',
'postgres-187-checksum':'https://ftp.postgresql.org/pub/source/v18.7/postgresql-18.7.tar.bz2.sha256',
'postgres-license':'https://www.postgresql.org/about/licence/',
'psycopg-c-build':'https://raw.githubusercontent.com/psycopg/psycopg/3.3.9/psycopg_c/pyproject.toml',
'psycopg-c-setup':'https://raw.githubusercontent.com/psycopg/psycopg/3.3.9/psycopg_c/setup.py',
'psycopg-license':'https://raw.githubusercontent.com/psycopg/psycopg/3.3.9/COPYING',
}
results=[]
for name,url in URLS.items():
 start=datetime.datetime.now(datetime.UTC).isoformat();record={'name':name,'url':url,'queried_at':start}
 try:
  try:response=urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Genesis-readonly-dependency-preflight/1'}),timeout=20)
  except urllib.error.HTTPError as error:response=error
  with response:
   body=response.read(16*1024*1024+1)
   assert len(body)<=16*1024*1024
   record.update(status=response.status,effective_url=response.geturl(),headers=dict(response.headers),bytes=len(body),sha256=hashlib.sha256(body).hexdigest())
   (raw/(name+'.body')).write_bytes(body)
 except Exception as exc:record['error']={'type':type(exc).__name__,'message':str(exc)}
 results.append(record)
 (O/'queries.json').write_text(json.dumps({'purpose':__doc__,'results':results},indent=2)+'\n')
print(json.dumps([(r['name'],r.get('status',r.get('error'))) for r in results]))
