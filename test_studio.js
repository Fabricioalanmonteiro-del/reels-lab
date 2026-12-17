const {test}=require('node:test');
const assert=require('node:assert/strict');
const {presets, contrast, pose, mergeHooks}=require('./studio.js');
test('each preset defines an independent exportable style',()=>{
  const list=Object.values(presets);
  assert.ok(list.length>=4);
  assert.equal(new Set(list.map(p=>p.layout)).size,4);
  for(const p of list){
    for (const col of [p.color,p.background,p.accent]) assert.match(col,/^#[A-F0-9]{6}$/i);
    assert.ok(contrast(p.color,p.background)>=4.5);
    for(const key of ['font','position','size','animation']) assert.ok(p[key]);
  }
});
test('motion is time based, clipped to 3s and safe for scrubbing',()=>{
  assert.equal(pose('none',0).opacity,1);
  assert.equal(pose('fade',0).opacity,0);
  assert.equal(pose('rise',0).y,4);
  assert.ok(pose('rise',.1).y>0 && pose('rise',.1).y<4);
  assert.equal(pose('rise',.35).y,0);
  assert.equal(pose('pop',.2).scale,1.06);
  assert.equal(pose('pop',.35).scale,1);
  for(const motion of ['none','rise','fade','pop']){
    assert.equal(pose(motion,3).opacity,0);
    assert.equal(pose(motion,1.5).opacity,1);
  }
  assert.ok(Math.abs(pose('fade',2.9).opacity-.5)<.001);
});
test('accepting a single hook preserves the other two, including edits',()=>{
  const old=['A','B','C'], suggested=['a','b','c'];
  assert.deepEqual(mergeHooks(old,suggested,1),['A','b','C']);
  assert.deepEqual(mergeHooks(old,suggested,'all'),suggested);
  assert.deepEqual(old,['A','B','C']);
});
test('contrast handles light and dark palettes',()=>{
  assert.equal(contrast('#FFFFFF','#000000'),21);
  assert.equal(contrast('#aabbcc','#aabbcc'),1);
});
test('invalid files do not name a test, replacing a file preserves custom names',()=>{
  const {fileDraft}=require('./studio.js');
  assert.equal(fileDraft({name:'vazio.mp4',size:0},'').valid,false);
  assert.equal(fileDraft({name:'longo.mp4',size:301*1024**2},'').name,'');
  const clip={name:'novo.teste.mov',size:1100};
  assert.equal(fileDraft(clip,'anterior','anterior').name,'novo.teste');
  assert.equal(fileDraft(clip,'Minha edição','anterior').name,'Minha edição');
  assert.equal(fileDraft(null,'anterior','anterior').name,'');
});
test('in-flight analysis keeps the source, context and export locked, leaving hooks editable',()=>{
  const {lockAnalysis}=require('./studio.js');
  const source={},context={},generate={},hook={disabled:false};
  for(const locked of [true,false]){
    lockAnalysis({source,context,generate,hook},locked);
    for(const field of [source,context,generate])assert.equal(field.disabled,locked);
    assert.equal(hook.disabled,false);
  }
});
