const {chromium}=require('@playwright/test');
const assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch();
 try {
 const base=process.argv[2];
 await Promise.all([[1440,900],[768,1024],[390,844]].map(async ([width,height])=>{
 const p=await b.newPage({viewport:{width,height}});
 if(process.env.PREVIEW_KEY && base.endsWith('-darkhans-projects-15938c41.vercel.app')){
   await p.route(base+'/**',route=>route.continue({headers:{...route.request().headers(),'x-vercel-protection-bypass':process.env.PREVIEW_KEY}}));
 }
 const errors=[];
 p.on('pageerror',e=>errors.push(e.message));
 p.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,120))});
 p.on('response',r=>{if(r.status()>=400)errors.push(r.status()+r.url())});
 p.on('request',r=>{if(/\/api\/|localhost|127\.0\.0\.1/.test(r.url().replace(base,''))) errors.push(r.url())});
 p.on('requestfailed',r=>{if(!r.failure().errorText.includes('ABORTED')) errors.push(r.url())});
 for(const path of ['/','/methodology','/contact','/privacy','/demo']){
 assert.equal((await p.goto(base+path)).status(),200);
 await p.evaluate(()=>{for(const i of document.images)i.loading='eager'});
 await p.waitForLoadState('networkidle');
 if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth||Array.from(document.images).some(i=>!i.naturalWidth))) errors.push('layout/image '+path);
 if(path==='/'){
   for(const id of ['example','how-it-works','indicators'])assert.equal(await p.locator('#'+id).count(),1);
   if(width===390)await p.getByLabel('Open menu').click();
   await p.getByRole('link',{name:'Explore Demo'}).first().click();
   await p.waitForURL('**/demo');
 }
 }
 await p.reload();
 await p.locator('.recharts-surface').first().waitFor({timeout:8000});
 await p.selectOption('select','1');
 await p.getByRole('button',{name:/Jun 1 /}).click();
 await p.getByText('78 / 100',{exact:true}).waitFor({timeout:5000});
 await p.goto(base+'/app/sites/test');
 assert.equal(new URL(p.url()).pathname,'/demo');
 console.log(width,errors);
 assert.equal(errors.length,0);
 }));
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
