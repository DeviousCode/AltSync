import unittest
from core import nickname,new_profile,observe,desired,migrate
from bridge import encode,colors,read_cells,scan
class CoreTests(unittest.TestCase):
    def test_first(self):self.assertEqual(nickname('Sushi','Valeria Shadowmoon','first'),'Sushi (Valeria)')
    def test_default_full(self):self.assertEqual(nickname('Sushi','Valeria Shadowmoon'),'Sushi (Valeria Shadowmoon)');self.assertEqual(new_profile(None)['mode'],'full')
    def test_last(self):self.assertEqual(nickname('Sushi','Valeria Shadowmoon','last'),'Sushi (Shadowmoon)');self.assertEqual(nickname('Sushi','Keeper of Sticks','last'),'Sushi (of Sticks)')
    def test_single_word_last(self):self.assertEqual(nickname('Sushi','Valeria','last'),'Sushi (Valeria)')
    def test_full(self):self.assertEqual(nickname('Sushi','Valeria Shadowmoon','full'),'Sushi (Valeria Shadowmoon)')
    def test_fallback(self):self.assertEqual(nickname('Moo Moo the Mighty','Valeria Shadowmoon','full'),'Moo Moo the Mighty (Valeria)')
    def test_limit(self):
        for a in ['A','Sushi','Moo Moo the Magnificent','x'*32,'🦊'*32]:
            for c in ['X','Valeria Shadowmoon','Y'*100]:
                for mode in ['first','last','full']:
                    result=nickname(a,c,mode);self.assertLessEqual(len(result),32);self.assertTrue(result.endswith(')'))
    def test_automatic(self):
        p=new_profile('Moo Moo');p['character']='Valeria Shadowmoon';self.assertEqual(desired(p,'Moo Moo','Global',True),'Moo Moo (Valeria Shadowmoon)')
    def test_no_nick(self):
        p=new_profile(None);p['character']='Valeria';self.assertEqual(desired(p,None,'Sushi',True),'Sushi (Valeria)');p.update(owns_nick=True,generated='Sushi (Valeria)');self.assertIsNone(desired(p,p['generated'],'Sushi',False))
    def test_manual_during_voice(self):
        p=new_profile('Sushi');p.update(character='Valeria',owns_nick=True,generated='Sushi (Valeria)');observe(p,'Moo Moo',True);self.assertTrue(p['suppressed']);self.assertEqual(desired(p,'Moo Moo','Sushi',True),'Moo Moo');p['suppressed']=False;self.assertEqual(desired(p,'Moo Moo','Sushi',True),'Moo Moo (Valeria)')
    def test_leave_preserves_edit(self):
        p=new_profile('Sushi');p.update(character='Valeria',owns_nick=True,generated='Sushi (Valeria)');observe(p,'Moo Moo',False);self.assertEqual(desired(p,'Moo Moo','Sushi',False),'Moo Moo')
    def test_no_suffix_stack(self):
        p=new_profile('Sushi (IRL)');p.update(character='Valeria',owns_nick=True,generated='Sushi (IRL) (Valeria)');observe(p,p['generated'],True);p['character']='Ironbeard';self.assertEqual(desired(p,p['generated'],'Sushi',True),'Sushi (IRL) (Ironbeard)')
    def test_override(self):
        p=new_profile('Moo Moo');p.update(override='Sushi',character='Valeria');self.assertEqual(desired(p,'Moo Moo','Sushi',True),'Sushi (Valeria)')
    def test_migration(self):
        p=dict(alias='Sushi',original_nick=None,character='Valeria',mode='first',enabled=True);migrate(p,'Sushi (Valeria)');self.assertTrue(p['owns_nick']);self.assertIsNone(desired(p,p['generated'],'Sushi',False))
    def test_pause_clear(self):
        p=new_profile('Sushi');p.update(character='Valeria',owns_nick=True,generated='Sushi (Valeria)',enabled=False);self.assertEqual(desired(p,p['generated'],'Sushi',True),'Sushi');p.update(enabled=True,character='');self.assertEqual(desired(p,p['generated'],'Sushi',True),'Sushi')
    def test_bridge(self):
        c=list(colors(encode('Valéria','Shadowmoon','Realm',17)));self.assertEqual(read_cells(c),dict(first='Valéria',last='Shadowmoon',realm='Realm',seq=17));c[30]=(255,255,255) if c[30]!=(255,255,255) else (0,0,0);self.assertIsNone(read_cells(c))
    def test_scan(self):
        c=list(colors(encode('Valeria','','Realm')));pixel=lambda x,y:c[((y-4)//6)*20+(x-4)//6] if 4<=x<124 and 4<=y<40 else (5,7,11);found,anchor=scan(pixel,210,90);self.assertEqual(found['first'],'Valeria');self.assertIsNotNone(anchor)
if __name__=='__main__':unittest.main()
