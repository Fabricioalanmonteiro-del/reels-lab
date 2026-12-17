const {test} = require('node:test');
const assert = require('node:assert/strict');
const {compare, toCSV, dueAt, demoBatch} = require('./dashboard.js');
const fixture = () => ({name:'Teste; "Café"', variants: [0,1,2].map((i) => ({
    hook: ['=2+3','café','teste'][i], publishedAt: '', link: '',
    metrics: {'24':{views: [100,200,300][i], retention:[60,null,0][i]},'48':{views:[50,50,25][i]},'72':{}}
}))});
test('no leader with missing results, preserves real zeroes', () => {
    assert.deepEqual(compare(fixture(),24,'retention'),{values:[60,null,0],leaders:[],count:2});
    assert.equal(compare(fixture(),72,'views').count,0);
});
test('selects the best within the same metric and interval only', () => {
    assert.deepEqual(compare(fixture(),24,'views').leaders,[2]);
    assert.deepEqual(compare(fixture(),48,'views').leaders,[0,1]);
    const b=fixture();
    b.variants.forEach(v=>v.metrics['24'].views=0);
    assert.deepEqual(compare(b,24,'views').leaders,[0,1,2]);
});
test('export contains nine rows, UTF-8 BOM, escaped cells and no spreadsheet commands', () => {
    const csv=toCSV(fixture());
    assert.equal(csv.charCodeAt(0),0xFEFF);
    assert.equal(csv.trim().split(/\r?\n/).length,10);
    assert.match(csv,/"Teste; ""Café"""/);
    assert.ok(csv.includes("'=2+3"));
    assert.ok(!csv.includes('null') && !csv.includes('undefined'));
});
test('due times are relative to the individual publication', () => {
    assert.equal(dueAt('',24),null);
    assert.equal(dueAt('2026-12-16T22:20',48).getTime(),new Date('2026-12-18T22:20').getTime());
});
test('demo is isolated and the selected interval changes the results', () => {
    const b=demoBatch();
    assert.equal(b.id,'demo');
    assert.notDeepEqual(compare(b,24,'views').values,compare(b,72,'views').values);
    assert.equal(compare(b,48,'retention').count,3);
});
test('a temporary failure only retries the existing job, never a new upload',async()=>{
    const {readProgress}=require('./dashboard.js');
    const urls=[];
    const job=await readProgress('abc',async url=>{
        urls.push(url);
        if(urls.length===1) throw Error('rede');
        return {status:'ready'};
    },async()=>{});
    assert.equal(job.status,'ready');
    assert.deepEqual(urls,['/api/jobs/abc','/api/jobs/abc']);
    let calls=0;
    await assert.rejects(readProgress('abc',async()=>{
        calls++;throw Object.assign(Error('ausente'),{status:404});
    },async()=>{}),{status:404});
    assert.equal(calls,1);
});
