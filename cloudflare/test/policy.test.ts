import {test} from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {resolve} from 'node:path';
import {nickname,newProfile,observe,desired} from '../src/policy';

test('Python/TypeScript nickname policy parity, including Unicode and truncation',()=>{
  const cases=[];
  for(const alias of ['', 'Sushi','Alias (Manual)','A'.repeat(31),'A long name with several words','😀'.repeat(25)])
    for(const character of ['','Barely Hurt','  Sushi   Banks  ','A'.repeat(60),'Valéria Moon','😀'.repeat(40)])
      for(const mode of ['first','last','full','adaptive'])cases.push([alias,character,mode]);
  const program='import json,sys; from core import nickname; print(json.dumps([nickname(*x) for x in json.load(sys.stdin)]))';
  const py=process.env.ALTSYNC_TEST_PYTHON||resolve('../.venv-build/Scripts/python.exe');
  const expected=JSON.parse(execFileSync(py,['-X','utf8','-c',program],{cwd:resolve('..'),input:JSON.stringify(cases),encoding:'utf8'}));
  assert.deepEqual(cases.map(([a,c,m])=>nickname(a,c,m)),expected);
});
test('unset original nickname restores to null',()=>{
  const p=newProfile(null);p.character='Barely Hurt';p.owns_nick=true;p.generated='Sushi (Barely)';
  assert.equal(desired(p,p.generated,'Sushi',false),null);
});

test('new preferences default to full and last-name format preserves the surname',()=>{
  assert.equal(newProfile(null).mode,'full');
  assert.equal(nickname('Sushi','Valeria Shadowmoon'),'Sushi (Valeria Shadowmoon)');
  assert.equal(nickname('Sushi','Valeria Shadowmoon','last'),'Sushi (Shadowmoon)');
  assert.equal(nickname('Sushi','Keeper of Sticks','last'),'Sushi (of Sticks)');
  assert.equal(nickname('Sushi','Valeria','last'),'Sushi (Valeria)');
});
test('manual edit wins and suppresses until voice boundary',()=>{
  const p=newProfile('Sushi');p.character='Barely Hurt';p.owns_nick=true;p.generated='Sushi (Barely)';
  assert.equal(observe(p,'My manual nickname',true),true);
  assert.equal(p.suppressed,true);assert.equal(desired(p,'My manual nickname','Sushi',true),'My manual nickname');
});

test('Python/TypeScript ownership, suppression and desired-state parity',()=>{
  const cases=[];
  for(const baseline of [null,'Sushi','A manual (name)'])for(const owns of [false,true])for(const inVoice of [false,true])for(const raw of [null,baseline,'Generated (Character)','External edit'])for(const enabled of [false,true]){
    const p=newProfile(baseline);p.character='Character Fullname';p.owns_nick=owns;p.generated=owns?'Generated (Character)':null;p.enabled=enabled;
    cases.push({p,raw,inVoice});
  }
  const program='import json,sys; from core import observe,desired; out=[]\nfor case in json.load(sys.stdin):\n p=case["p"]; changed=observe(p,case["raw"],case["inVoice"]); out.append({"changed":changed,"p":p,"target":desired(p,case["raw"],"Display",case["inVoice"])})\nprint(json.dumps(out))';
  const expected=JSON.parse(execFileSync(process.env.ALTSYNC_TEST_PYTHON||resolve('../.venv-build/Scripts/python.exe'),['-X','utf8','-c',program],{cwd:resolve('..'),input:JSON.stringify(cases),encoding:'utf8'}));
  const actual=cases.map(c=>{const p=structuredClone(c.p);const changed=observe(p,c.raw,c.inVoice);return {changed,p,target:desired(p,c.raw,'Display',c.inVoice)};});
  assert.deepEqual(actual,expected);
});
