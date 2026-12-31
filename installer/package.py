"""Package only explicit inputs. Cached vendor files are restricted to local builds."""
import argparse, hashlib, json, shutil, tempfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
META = json.loads((ROOT / 'installer/manifest.json').read_text())
OUT = ROOT / 'dist' / 'public'
NAME = META['name'] + '-' + META['version']
APK = META['apk']


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def archive(folder, target):
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
        for item in sorted(folder.rglob('*')):
            if item.is_symlink():
                raise ValueError(item)
            if item.is_file() and item.name != '.DS_Store':
                z.write(item, item.relative_to(folder.parent))


def checksums(folder):
    files = sorted(p for p in folder.rglob('*') if p.is_file() and p.name not in ('SHA256SUMS','.DS_Store'))
    (folder/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.relative_to(folder)}\n' for p in files))


def build(apk, cache):
    if digest(apk) != META['apk_sha256']:
        raise ValueError('APK differs from tested snapshot. Verify signer and update manifest for new builds.')
    OUT.mkdir(exist_ok=True, parents=True)
    if any(OUT.iterdir()):
        raise ValueError('Move previous dist/public contents before packaging.')
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)/NAME
        root.mkdir()
        for name in ['common.sh','Install.command','dependencies.lock','manifest.json']:
            shutil.copy2(ROOT/'installer'/name, root)
        shutil.copy2(ROOT/'INSTALL.md',root)
        shutil.copy2(apk,root/APK)
        shutil.copy2(apk,OUT/APK)
        if META['name']=='Venue-Reader':
            shutil.copy2(ROOT/'installer/Library.command',root)
            plugin = root/'venuecomics.koplugin'
            shutil.copytree(ROOT/'reader-plugins'/plugin.name,plugin)
            archive(plugin,OUT/'venuecomics-0.2.0.zip')
        else:
            mac = ROOT/'dist/mac'
            for name in ['Venue Link.app','Venue Touch.app','arrange','cursor.jar','relay.py','controller.py','guard.sh','cursor.py','pacing.py','standby.py']:
                src = mac/name
                dest = root/'mac'/name
                dest.parent.mkdir(exist_ok=True)
                if src.is_dir():
                    shutil.copytree(src,dest)
                else:
                    shutil.copy2(src,dest)
        checksums(root)
        archive(root, OUT/(NAME+'.zip'))
        if META['name']=='Venue-Link':
            for part,mode in [('macOS','3'),('Android','2')]:
                folder=Path(temp)/(NAME+'-'+part)
                shutil.copytree(root,folder)
                if mode=='2':
                    shutil.rmtree(folder/'mac')
                else:
                    (folder/APK).unlink()
                (folder/'edition').write_text(mode+'\n')
                checksums(folder)
                archive(folder,OUT/(folder.name+'.zip'))
        checksums(OUT)
        if cache:
            (root/'cache').mkdir()
            for line in (root/'dependencies.lock').read_text().splitlines():
                _,name,sha,_=line.split()
                if digest(cache/name)!=sha:
                    raise ValueError(name)
                shutil.copy2(cache/name,root/'cache'/name)
            private = ROOT/'dist/private'
            private.mkdir(mode=0o700,exist_ok=True)
            archive(root, private/(NAME+'-offline.zip'))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('apk',type=Path)
    parser.add_argument('--offline-cache',type=Path)
    args=parser.parse_args()
    build(args.apk,args.offline_cache)
