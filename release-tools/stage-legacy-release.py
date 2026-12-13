#!/usr/bin/env python3
"""One known legacy app update, preserving the other five entries exactly."""
import argparse, hashlib, json, pathlib, re, shutil, struct, subprocess, zipfile
def require(v,message):
 if not v:raise SystemExit(message)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
p=argparse.ArgumentParser(description=__doc__)
for name in ("apk","listing","icon","previous","out"):p.add_argument('--'+name,required=True,type=pathlib.Path)
for name in ("tag","aapt2","apksigner-jar"):p.add_argument('--'+name,required=True)
a=p.parse_args()
pins=json.loads(pathlib.Path(__file__).with_name('legacy-pins.json').read_text())
legacy=json.loads(a.previous.read_text()); listing=json.loads(a.listing.read_text());id=listing['id']
require(id in pins and legacy.get('schema')==1 and len(legacy['apps'])==len(pins) and {x['id'] for x in legacy['apps']}==set(pins),'Unexpected legacy catalogue')
require(not listing.get('images') and not listing.get('screens'),'Existing six apps use their bundled screenshots')
note=listing.get('notes','').strip()
require(0<len(note)<=180,'Provide a release note of up to 180 characters')
pin=pins[id];before=next(x for x in legacy['apps'] if x['id']==id)
require(re.fullmatch(r'android-r[1-9][0-9]{0,8}',a.tag) and a.tag!=before['tag'],'A new tag is required')
info=subprocess.check_output([a.aapt2,'dump','badging',str(a.apk)],text=True)
pkg,code,version=re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'",info,re.M).groups()
require(pkg==pin['package'] and max(pin['floor'],before['code']+1)<=int(code)<=2100000000,'Expected the original package and a higher Android version code')
require('application-debuggable' not in info and 'launchable-activity:' in info,'Require a release APK with a launcher')
require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+ -]{0,29}',version),'Invalid version name')
sdk=int(re.search(r"^(?:sdkVersion|minSdkVersion):'(\d+)'",info,re.M)[1]);require(1<=sdk<=100,'Invalid Android SDK')
verify=['java','-jar',a.apksigner_jar,'verify','--verbose','--print-certs']
cert=subprocess.check_output([*verify,str(a.apk)],text=True)
v2=subprocess.check_output([*verify,'--min-sdk-version','27','--max-sdk-version','27',str(a.apk)],text=True)
# Android 28+ may select v3 and leave v2 unreported. Verify each path against the same pin.
for result in (cert,v2):
 require(re.findall(r'Signer #\d+ certificate SHA-256 digest: ([a-f0-9]{64})',result)==[pin['signer']],'The APK does not match the original signer')
require('APK Signature Scheme v2): true' in v2,'The APK must verify with APK Signature Scheme v2')
with zipfile.ZipFile(a.apk) as z:abis=sorted({x.split('/')[1] for x in z.namelist() if re.fullmatch(r'lib/[^/]+/[^/]+\.so',x)})
require(set(abis)<={'arm64-v8a','armeabi-v7a','x86','x86_64','riscv64'},'Unexpected ABI')
data=a.icon.read_bytes()
require(24<=len(data)<=262144 and data[:8]==b'\x89PNG\r\n\x1a\n' and data[12:16]==b'IHDR' and struct.unpack('>II',data[16:24])==(192,192),'Invalid launcher icon')
row=dict(id=id,tag=a.tag,version=version,code=int(code),bytes=a.apk.stat().st_size,sha256=sha(a.apk),minSdk=sdk,abis=abis,iconSha256=sha(a.icon),available=True,note=note)
live=a.out/'live'; assets=a.out/'releases'/a.tag;live.mkdir(parents=True);assets.mkdir(parents=True)
shutil.copyfile(a.apk,assets/f'{id}-{code}.apk');shutil.copyfile(a.icon,live/f'{id}-{code}-{row["iconSha256"][:16]}.png')
legacy['apps']=[row if x['id']==id else x for x in legacy['apps']];legacy['revision']+=1
(live/'catalog.json').write_text(json.dumps(legacy,indent=2)+'\n')
print(f'Staged verified update of {id} to {version}. No release made.')
