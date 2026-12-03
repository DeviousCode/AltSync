"""Execute the real addon under Lua 5.1 with simulated loading events."""
import unittest
from pathlib import Path
from session_bridge import read_cells
try:
    from lupa.lua51 import LuaRuntime
except ImportError:
    LuaRuntime = None


@unittest.skipIf(LuaRuntime is None, 'Optional Lua test runtime unavailable')
class AddonHandshakeTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute('''
            frames={}; textures={}; timers={}; SlashCmdList={}
            UIParent={GetEffectiveScale=function() return 1 end}
            UNKNOWNOBJECT="Unknown"
            function GetTime() return 0 end
            function UnitName() return "Sushi", "Banks" end
            function GetRealmName() return "Realm" end
            C_Timer={}
            function C_Timer.NewTimer(delay,fn)
                local t={delay=delay,fn=fn,Cancel=function(self)self.cancelled=true end}
                timers[#timers+1]=t;return t
            end
            C_Timer.NewTicker=C_Timer.NewTimer
            function CreateFrame()
                local f={shown=true};frames[#frames+1]=f
                for _,k in ipairs({"SetFrameStrata","SetFrameLevel","SetAlpha","SetToplevel","Raise","EnableMouse","SetSize","ClearAllPoints","SetPoint","RegisterEvent"}) do f[k]=function()end end
                function f:SetSize(w,h)self.width=w;self.height=h end
                function f:CreateTexture()
                    local t={SetSize=function()end,ClearAllPoints=function()end,SetPoint=function()end}
                    function t:SetSize(w,h)self.width=w;self.height=h end
                    function t:SetColorTexture(r,g,b) self.rgb={r,g,b} end
                    textures[#textures+1]=t;return t
                end
                function f:Show()self.shown=true end
                function f:Hide()self.shown=false end
                function f:IsShown()return self.shown end
                function f:SetScript(k,v)self[k]=v end
                return f
            end
        ''')
        self.lua.execute(Path('addon/AltSync/AltSync.lua').read_text())

    def test_sizes_at_different_ui_scales_keep_the_same_packet(self):
        source=Path('addon/AltSync/AltSync.lua').read_text()
        for size in (1,2,3):
            for scale in (.64,1,1.5):
                with self.subTest(size=size,scale=scale):
                    self.setUp()
                    self.lua.execute('UIParent.GetEffectiveScale=function() return '+str(scale)+' end')
                    self.lua.execute(source.replace('local cellPixels=1','local cellPixels='+str(size)))
                    self.lua.execute('''
                        frames[4]:OnEvent("LOADING_SCREEN_DISABLED")
                        frames[4]:OnEvent("PLAYER_ENTERING_WORLD",true,false)
                        assert(frames[3]:IsShown())
                    ''')
                    frame=self.lua.globals().frames[3]
                    self.assertAlmostEqual(frame.width*scale,120*size)
                    self.assertAlmostEqual(frame.height*scale,size)
                    textures=self.lua.globals().textures
                    self.assertAlmostEqual(textures[121].width*scale,size)
                    pixels=[tuple(round(textures[i].rgb[j]*255) for j in (1,2,3)) for i in range(121,241)]
                    self.assertEqual(read_cells(pixels)['first'],'Sushi')

    def test_wait_for_loading_then_show_once_and_decode(self):
        self.lua.execute('''
            frames[2]:OnEvent("PLAYER_LOGIN")
            frames[2]:OnEvent("PLAYER_ENTERING_WORLD",true,false)
            assert(not frames[1]:IsShown())
            frames[2]:OnEvent("LOADING_SCREEN_DISABLED")
            assert(frames[1]:IsShown())
            assert(#timers==1 and timers[1].delay==15)
        ''')
        textures = self.lua.globals().textures
        pixels = [tuple(round(textures[i].rgb[j]*255) for j in (1,2,3)) for i in range(1,121)]
        self.assertEqual(read_cells(pixels)['first'], 'Sushi')
        self.assertEqual(read_cells(pixels)['last'], 'Banks')
        self.lua.execute('''
            timers[1].fn(); assert(not frames[1]:IsShown())
            frames[2]:OnEvent("LOADING_SCREEN_ENABLED")
            frames[2]:OnEvent("PLAYER_LEAVING_WORLD")
            frames[2]:OnEvent("PLAYER_ENTERING_WORLD",false,false)
            frames[2]:OnEvent("LOADING_SCREEN_DISABLED")
            assert(not frames[1]:IsShown() and #timers==1)
        ''')

    def test_loading_disabled_before_world_event(self):
        self.lua.execute('''
            frames[2]:OnEvent("LOADING_SCREEN_DISABLED")
            frames[2]:OnEvent("PLAYER_ENTERING_WORLD",false,true)
            assert(frames[1]:IsShown() and #timers==1)
        ''')

    def test_unavailable_realm_does_not_block_character_handshake(self):
        self.lua.execute('''
            function GetRealmName()return nil end
            frames[2]:OnEvent("PLAYER_LOGIN")
            frames[2]:OnEvent("PLAYER_ENTERING_WORLD",true,false)
            frames[2]:OnEvent("LOADING_SCREEN_DISABLED")
            assert(frames[1]:IsShown() and #timers==1)
        ''')
        textures = self.lua.globals().textures
        pixels = [tuple(round(textures[i].rgb[j]*255) for j in (1,2,3)) for i in range(1,121)]
        self.assertEqual(read_cells(pixels), dict(first='Sushi', last='Banks', realm='', seq=1))
