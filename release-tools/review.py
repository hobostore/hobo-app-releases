#!/usr/bin/env python3
"""Only permit one explicitly approved APK and its exact listing/media assets."""
import argparse, hashlib, json, pathlib, re, sys
def require(v,m):
 if not v: raise SystemExit(m)
def read(p):return json.loads(p.read_text())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def review(release,tag,apk,digest,files=None):
 require(re.fullmatch(r'android-r[1-9][0-9]{0,8}',tag) and release['tagName']==tag,'Wrong release tag')
 require(not release['isPrerelease'],'Only stable releases can be listed')
 require(re.fullmatch(r'[a-z][a-z0-9-]{1,31}-[1-9][0-9]{0,9}\.apk',apk),'Bad APK name')
 require(re.fullmatch(r'[0-9a-f]{64}',digest),'Enter the reviewed APK SHA-256')
 byname={a['name']:a for a in release['assets']}
 require(len(byname)==len(release['assets']) and 3<=len(byname)<=11,'Unexpected draft asset count')
 require(set([apk,'listing.json','icon.png'])<=byname.keys(),'APK, listing.json and icon.png are required')
 require({n for n in byname if n.endswith('.apk')}=={apk},'Exactly one APK is allowed')
 for name,rec in byname.items():
  require(name==apk or re.fullmatch(r'(?:listing\.json|[a-z0-9-]{1,36}\.(?:png|webp))',name),'Unapproved asset name')
  maximum=2147483647 if name==apk else 262144 if name=='icon.png' else 32768 if name=='listing.json' else 1572864
  require(0<rec['size']<=maximum,'Bad asset size')
 if files is None:return
 require({p.name for p in files.iterdir()}==byname.keys(),'Draft contents changed during download')
 require(all((files/n).is_file() and (files/n).stat().st_size==a['size'] for n,a in byname.items()),'Asset byte count mismatch')
 require(sha(files/apk)==digest,'APK does not match the approved SHA-256')
 listing=read(files/'listing.json')
 require(re.fullmatch(r'[a-z][a-z0-9-]{1,31}',listing['id']) and apk.rsplit('-',1)[0]==listing['id'],'Listing ID does not match the APK name')
 art={x['file'] for key in ('images','screens') for x in listing.get(key,[])}
 require(not art & {apk,'icon.png','listing.json'} and art|{apk,'icon.png','listing.json'}==byname.keys(),'Draft contains unlisted media or lacks a referenced image')
 return listing
def main():
 p=argparse.ArgumentParser();p.add_argument('release',type=pathlib.Path);p.add_argument('tag');p.add_argument('apk');p.add_argument('sha');p.add_argument('--files',type=pathlib.Path);a=p.parse_args()
 review(read(a.release),a.tag,a.apk,a.sha,a.files)
if __name__=='__main__': main()
