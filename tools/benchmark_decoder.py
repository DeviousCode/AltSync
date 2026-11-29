"""Synthetic optical decoding CPU benchmark; no screen capture or game access."""
import json
import statistics
import sys
import time
import argparse
import types
import zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mss.screenshot import ScreenShot
from bridge import colors
from session_bridge import encode,scan_frame


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    decoders={'optimized':lambda image:scan_frame(image)}
    if args.baseline:
        module=types.ModuleType('altsync_decoder_baseline');sys.modules[module.__name__]=module
        with zipfile.ZipFile(args.baseline) as archive:
            exec(compile(archive.read('session_bridge.py'),'baseline/session_bridge.py','exec'),module.__dict__)
        decoders['baseline']=lambda image:module.scan(image.pixel,image.width,image.height)
    width,height=512,128
    blank=bytearray(bytes((23,19,13,255))*(width*height))
    valid=bytearray(blank)
    for i,(r,g,b) in enumerate(colors(encode('Synthetic','Character','',7))):
        at=((2*width)+i+2)*4
        valid[at:at+4]=bytes((b,g,r,255))
    output={}
    for version,decode in decoders.items():
        output[version]={}
        for label,pixels in [('no_marker',blank),('valid_marker',valid)]:
            image=ScreenShot(pixels,{'left':0,'top':0,'width':width,'height':height})
            decode(image)  # isolate steady decoding from one-time imports
            elapsed=[];cpu=time.process_time()
            for _ in range(100):
                start=time.perf_counter();found,_=decode(image)
                elapsed.append((time.perf_counter()-start)*1000)
                assert bool(found)==(label=='valid_marker')
            output[version][label]={'iterations':100,'mean_ms':statistics.mean(elapsed),
                'max_ms':max(elapsed),'cpu_ms_per_scan':(time.process_time()-cpu)*1000/100}
    output['scope']='Synthetic MSS buffers only; excludes capture, ownership checks and network.'
    path=args.output or Path(__file__).resolve().parents[1]/'reports/performance/decoder-optimized.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(output,indent=2),encoding='utf-8')
    print(json.dumps(output,indent=2))


if __name__=='__main__':main()
