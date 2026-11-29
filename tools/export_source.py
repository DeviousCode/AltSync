"""Export audited tracked source, with no Git history, credentials or build outputs."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile
from audit_release import ROOT,audit_source


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();paths=audit_source()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    manifest={}
    with zipfile.ZipFile(args.output,'w',zipfile.ZIP_DEFLATED) as archive:
        for relative in paths:
            data=(ROOT/relative).read_bytes();name=relative.as_posix()
            manifest[name]=hashlib.sha256(data).hexdigest()
            archive.writestr('AltSync-source/'+name,data)
        archive.writestr('AltSync-source/SOURCE_MANIFEST.json',json.dumps(manifest,indent=2))
    print('Exported',len(manifest),'source files to',args.output)


if __name__=='__main__':main()
