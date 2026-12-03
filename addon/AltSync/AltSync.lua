-- SushiCode AltSync. Original read-only visual protocol AS4.
local f = CreateFrame("Frame", "AltSyncBridge", UIParent)
f:SetFrameStrata("TOOLTIP")
f:SetFrameLevel(10000)
f:SetAlpha(1)
f:SetToplevel(true)
f:EnableMouse(false)
local cells = {}
local painted = {}
-- Minimum baseline: 120 cells in a single nominal one-pixel row.
local cellPixels=1
local columns=120
local markerPosition="TOPLEFT"
for i=1,120 do cells[i] = f:CreateTexture(nil, "OVERLAY") end
local function layout()
    local scale = UIParent:GetEffectiveScale()
    local s = cellPixels / scale
    f:SetSize(columns*s,s)
    f:ClearAllPoints()
    local x=markerPosition:find("LEFT") and 2 or markerPosition:find("RIGHT") and -2 or 0
    local y=markerPosition:find("TOP") and -2 or markerPosition:find("BOTTOM") and 2 or 0
    f:SetPoint(markerPosition,UIParent,markerPosition,x/scale,y/scale)
    for i=1,120 do
        local t=cells[i]; t:ClearAllPoints(); t:SetSize(s,s)
        t:SetPoint("TOPLEFT",f,"TOPLEFT",(i-1)*s,0)
    end
end
local function safe(s,limit)
    if type(s)~="string" or (issecretvalue and issecretvalue(s)) then return "" end
    if #s<=limit then return s end
    local n=limit
    while n>0 and s:byte(n+1) and s:byte(n+1)>=128 and s:byte(n+1)<192 do n=n-1 end
    return s:sub(1,n)
end
local seq=0
local pulseTime=15
local function draw()
    local first,last=UnitName("player")
    first=safe(first,24); last=safe(last,24)
    local realm=safe(GetRealmName(),32)
    if first=="" or first==UNKNOWNOBJECT then f:Hide(); return false end
    seq=(seq+1)%256
    local p="AS4!"..string.char(seq,#first,#last,#realm)..first..last..realm
    p=p..string.rep("\0",88-#p)
    local sum=0
    for i=1,88 do sum=(sum+i*p:byte(i))%65521 end
    p=p..string.char(math.floor(sum/256),sum%256)
    local index=1
    local function paint(v)
        local r=math.floor(v/16)%4; local g=math.floor(v/4)%4; local b=v%4
        if painted[index] ~= v then
            cells[index]:SetColorTexture(r/3,g/3,b/3,1); painted[index]=v
        end
        index=index+1
    end
    for i=1,90,3 do
        local a,b,c=p:byte(i,i+2)
        paint(math.floor(a/4)); paint((a%4)*16+math.floor(b/16))
        paint((b%16)*4+math.floor(c/64)); paint(c%64)
    end
    f:Show()
    f:Raise()
    return true
end
local events=CreateFrame("Frame")
local active=false
local ticker=nil
local hideTimer=nil
local readyDeadline=0
local firstWorld=true
local loading=true
local pending=false
f:Hide()
local function cancelTimers()
    if ticker then ticker:Cancel(); ticker=nil end
    if hideTimer then hideTimer:Cancel(); hideTimer=nil end
end
local function pulse()
    if not active then return end
    if not draw() then return false end
    if hideTimer then hideTimer:Cancel() end
    hideTimer=C_Timer.NewTimer(pulseTime,function() f:Hide(); hideTimer=nil end)
    return true
end
local function start()
    active=true; cancelTimers(); layout()
    readyDeadline=GetTime()+15
    if pulse() then return end
    ticker=C_Timer.NewTicker(.25,function()
        if pulse() or GetTime()>=readyDeadline then
            ticker:Cancel(); ticker=nil
        end
    end)
end
local function safeStart()
    local ok,err=pcall(start)
    if not ok then
        cancelTimers(); f:Hide()
        print("AltSync 0.6.1 handshake error: "..tostring(err))
    end
end
for _,e in ipairs({"PLAYER_LOGIN","PLAYER_ENTERING_WORLD","PLAYER_LEAVING_WORLD","PLAYER_LOGOUT","UI_SCALE_CHANGED","LOADING_SCREEN_ENABLED","LOADING_SCREEN_DISABLED"}) do events:RegisterEvent(e) end
events:SetScript("OnEvent",function(_,event,initialLogin,reloadingUI)
    if event=="LOADING_SCREEN_ENABLED" then loading=true; return end
    if event=="LOADING_SCREEN_DISABLED" then
        loading=false
        if pending then pending=false; safeStart() end
        return
    end
    if event=="PLAYER_LOGIN" then pending=true; return end
    if event=="PLAYER_LEAVING_WORLD" or event=="PLAYER_LOGOUT" then
        active=false; cancelTimers(); f:Hide(); return
    end
    if event=="UI_SCALE_CHANGED" then layout(); return end
    if event=="PLAYER_ENTERING_WORLD" then
        if firstWorld or initialLogin or reloadingUI then pending=true end
        firstWorld=false
        if pending and not loading then pending=false; safeStart() end
    end
end)
SLASH_ALTSYNC1="/altsync"
SlashCmdList.ALTSYNC=function(msg)
    local a,b=UnitName("player")
    safeStart()
    print("AltSync 0.6.1: "..safe(a,24).." "..safe(b,24).." | "..safe(GetRealmName(),32).." | "..markerPosition.." "..(120*cellPixels).."x"..cellPixels.." bar "..(f:IsShown() and "shown for 15 seconds" or "not shown; identity unavailable or an error occurred"))
end
