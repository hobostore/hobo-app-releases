#!/usr/bin/env python3
"""Verify an existing signed first-party APK, then stage files without publishing."""
import argparse, hashlib, json, pathlib, re, shutil, struct, subprocess, zipfile

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--apk', required=True,type=pathlib.Path)
p.add_argument('--icon', required=True,type=pathlib.Path,help='Verified 192x192 PNG, rendered from this APK')
p.add_argument('--listing', required=True,type=pathlib.Path,help='Listing JSON with optional relative names for images/screens')
p.add_argument('--tag', required=True)
p.add_argument('--out',required=True,type=pathlib.Path)
p.add_argument('--aapt2',required=True)
p.add_argument('--apksigner-jar',required=True)
g=p.add_mutually_exclusive_group(required=True)
g.add_argument('--previous',type=pathlib.Path,help='Current live studio-apps.json')
g.add_argument('--first',action='store_true',help='Only when the production feed does not yet exist')
a=p.parse_args()
def require(b,msg):
 if not b: raise SystemExit(msg)
def digest(f):
 with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def parse_json(path): return json.loads(path.read_text(),object_pairs_hook=unique_object)
def unique_object(pairs):
 out={}
 for k,v in pairs:
  require(k not in out,'Duplicate JSON key: '+k)
  out[k]=v
 return out
listing=parse_json(a.listing)
keys=('id','name','short','kind','category','tagline','description','notes','artwork','initials','color','gallery')
require(set(listing)<=set(keys)|{'images','screens'} and all(isinstance(listing.get(k),str) and listing[k].strip() for k in keys),'Missing or unknown listing fields')
for k in keys:
 max_size={'id':32,'description':900,'notes':400,'initials':4}.get(k,100)
 require(len(listing[k])<=max_size and all(ord(c)>=32 and not 127<=ord(c)<=159 for c in listing[k]),'Invalid text field: '+k)
require(re.fullmatch(r'#[0-9A-Fa-f]{6}',listing['color']), 'Invalid listing colour')
id=listing['id']
require(re.fullmatch(r'[a-z][a-z0-9-]{1,31}',id) and id not in {'hobo-store','yak','blackbox','guitune','sudonym','ring-the-bell','the-belt'},'Reserved or invalid app ID')
require(re.fullmatch(r'android-r[1-9][0-9]{0,8}',a.tag),'Invalid release tag')
badging=subprocess.check_output([a.aapt2,'dump','badging',str(a.apk)],text=True)
pkg,code,version=re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'",badging,re.M).groups()
require(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*){1,12}',pkg) and len(pkg)<=180 and not (pkg=='social.hobo.store' or pkg.startswith('social.hobo.store.')),'Protected or invalid Android package')
require(0<int(code)<=2100000000 and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+ -]{0,29}',version),'Invalid version')
require('application-debuggable' not in badging and 'launchable-activity:' in badging,'A non-debuggable installable app with a launcher is required')
sdk=int(re.search(r"^(?:sdkVersion|minSdkVersion):'(\d+)'",badging,re.M)[1])
require(1<=sdk<=100 and 0<a.apk.stat().st_size<=2147483647,'Invalid Android minimum or APK size')
certs=subprocess.check_output(['java','-jar',a.apksigner_jar,'verify','--verbose','--print-certs',str(a.apk)],text=True)
signers=re.findall(r'Signer #\d+ certificate SHA-256 digest: ([a-f0-9]{64})',certs)
require(len(signers)==1 and 'APK Signature Scheme v2): true' in certs,'APK needs one verified v2 signing certificate')
with zipfile.ZipFile(a.apk) as z:
 abis=sorted({x.split('/')[1] for x in z.namelist() if re.fullmatch(r'lib/[^/]+/[^/]+\.so',x)})
require(set(abis)<={'arm64-v8a','armeabi-v7a','x86','x86_64','riscv64'},'Unknown native CPU type')
b=a.icon.read_bytes()
require(24<=len(b)<=262144 and b[:8]==b'\x89PNG\r\n\x1a\n' and b[12:16]==b'IHDR' and struct.unpack('>II',b[16:24])==(192,192),'Icon must be a 192x192 PNG')
old=parse_json(a.previous) if a.previous else dict(schema=1,revision=0,apps=[])
require(old.get('schema')==1 and isinstance(old.get('revision'),int) and old['revision']>=0 and isinstance(old.get('apps'),list),'Invalid previous catalogue')
before=next((x for x in old['apps'] if x['id']==id),None)
require(len({x['id'] for x in old['apps']})==len(old['apps']) and len({x['package'] for x in old['apps']})==len(old['apps']),'Previous catalogue has duplicates')
require(all(x['id']==id or x['package']!=pkg for x in old['apps']),'Package is already assigned to another listing')
if before:
 # One exact owner-approved Hobo Cut reinstall, not a general signer override.
 same_signer=(before['package'],before['signer'])==(pkg,signers[0])
 approved_reinstall=(
  id=='hobo-cut' and before['package']==pkg=='social.hobo.cut'
  and before['tag']=='android-r9' and before['code']==16777742
  and before['signer']=='12ed0a3a7806e988d9ce7e6a1c940d4a62ba2790ae833eb1a62471499fd5c39c'
  and before['sha256']=='5253711ccb1f35c847d30c08d80e3f4e4d10b5f523f46fb9bf9cb487bd52a5e2'
  and a.tag=='android-r11' and int(code)==16777748 and version=='0.2.14-hobo.7'
  and signers[0]=='446a21e4cad2f83bb4c5e8d1dd25df31c0f331495e4a452145f3c5c7297aa0f0'
  and digest(a.apk)=='51e4991649627205572862efca40d1bd03671bf139407a0de86e9f49d42d6e30'
  and listing['notes'].startswith('Reinstall required'))
 require(same_signer or approved_reinstall,'Package or signing certificate changed')
 require(int(code)>before['code'] and a.tag!=before['tag'],'Updates must have a higher version code and a new release tag')
floor=before['floor'] if before else int(code)
live=a.out/'live'; release=a.out/'releases'/a.tag
live.mkdir(parents=True,exist_ok=True);release.mkdir(parents=True,exist_ok=True)
for key in ('images','screens'):
 items=listing.get(key,[]);require(isinstance(items,list) and len(items)<=4,'Too many screenshots')
 used=set()
 for image in items:
  n=image['file'];label=image['label']
  require(re.fullmatch(r'[a-z0-9-]{1,36}\.(png|webp)',n) and n not in used and isinstance(label,str) and 1<=len(label.strip())<=120,'Invalid screenshot filename/label')
  used.add(n); src=a.listing.parent/n
  require(src.is_file() and 1<=src.stat().st_size<=1572864,'Screenshot missing or too large')
  dst=f'{id}-{src.stem}-{digest(src)}{src.suffix}'
  shutil.copyfile(src,live/dst);image['file']=dst
sha=digest(a.icon)
row=dict(listing, tag=a.tag,version=version,code=int(code),bytes=a.apk.stat().st_size,sha256=digest(a.apk),minSdk=sdk,
         abis=abis,iconSha256=sha,available=True,note=listing['notes'][:180],package=pkg,signer=signers[0],floor=floor)
rows=[row if x['id']==id else x for x in old['apps']]
if before is None: rows.append(row)
text=json.dumps(dict(schema=1,revision=old['revision']+1,apps=rows),ensure_ascii=False,indent=2)+'\n'
require(len(rows)<=64 and len(text.encode())<=98304,'Studio catalogue limit exceeded')
shutil.copyfile(a.icon,live/f'{id}-{code}-{sha[:16]}.png')
shutil.copyfile(a.apk,release/f'{id}-{code}.apk')
(live/'studio-apps.json').write_text(text)
print(f'Staged {id} {version}, verified signer/package, feed revision {old["revision"]+1}. Nothing published.')
