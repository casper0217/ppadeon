"""Copy verified assets from a private Otgyeol4/app folder."""
import hashlib,json,sys,shutil
from pathlib import Path
root=Path(__file__).resolve().parent
src=Path(sys.argv[1]) if len(sys.argv)>1 else root/'app'
assets=json.loads((root/'assets.json').read_text())
for name,expected in assets.items():
    with (src/name).open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=expected:
            raise SystemExit('Version mismatch: '+name)
for name in assets:
    dest=root/'app'/name
    if (src/name).resolve()!=dest.resolve():
        shutil.copyfile(src/name,dest)
print('Verified',len(assets),'assets')
