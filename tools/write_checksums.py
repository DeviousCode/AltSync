"""Write SHA-256 checksums without depending on a particular PowerShell version."""
import argparse
import hashlib
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('files',type=Path,nargs='+')
    args=p.parse_args()
    lines=[]
    for path in args.files:
        digest=hashlib.file_digest(path.open('rb'),'sha256').hexdigest()
        lines.append(digest+'  '+path.name)
    args.output.write_text('\n'.join(lines)+'\n',encoding='ascii')
    print('Wrote',len(lines),'SHA-256 checksums.')


if __name__=='__main__':main()
