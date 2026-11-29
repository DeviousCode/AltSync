"""Shared companion position choices and bounded client capture geometry."""
POSITIONS = {
    'Top left': 'TOPLEFT', 'Top middle': 'TOP', 'Top right': 'TOPRIGHT',
    'Middle left': 'LEFT', 'Center': 'CENTER', 'Middle right': 'RIGHT',
    'Bottom left': 'BOTTOMLEFT', 'Bottom middle': 'BOTTOM', 'Bottom right': 'BOTTOMRIGHT',
}

def capture_offset(width, height, position):
    w,h=min(512,width),min(128,height)
    x=0 if 'LEFT' in position else width-w if 'RIGHT' in position else (width-w)//2
    y=0 if 'TOP' in position else height-h if 'BOTTOM' in position else (height-h)//2
    return x,y,w,h


def discover(win, hwnd, grab, preferred='TOPLEFT'):
    """Check bounded regions; stop at the first valid packet owned by WoW."""
    from session_bridge import scan_frame
    checked=set();count=0;available=False;rejected=False
    order=[preferred]+[p for p in POSITIONS.values() if p!=preferred]
    for position in order:
        region=win.region(hwnd,position)
        if not region:continue
        available=True
        key=tuple(region[k] for k in ('left','top','width','height'))
        if key in checked:continue
        checked.add(key)
        pic=grab(region);count+=1
        frame,anchor=scan_frame(pic)
        if frame:
            if win.owns_bridge(hwnd,region,anchor):
                return frame,anchor,position,count,available,rejected
            rejected=True
    return None,None,None,count,available,rejected
