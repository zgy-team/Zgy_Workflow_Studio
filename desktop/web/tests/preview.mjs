import {spawn} from 'node:child_process'
import assert from 'node:assert/strict'
import {chromium} from '@playwright/test'
import {fileURLToPath} from 'node:url'
import {readFileSync} from 'node:fs'
const kit=JSON.parse(readFileSync(new URL('../kit-lock.json',import.meta.url),'utf8'))
const studio=JSON.parse(readFileSync(new URL('../src/snapshot.json',import.meta.url),'utf8')).productVersion
const currentTag='v'+kit.version
const [major,minor,patch]=kit.version.split('.').map(Number)
const nextTag='v'+[major,minor,patch+1].join('.')
const root=fileURLToPath(new URL('../../../',import.meta.url))
const server=spawn(process.env.STUDIO_PYTHON||'python',['-B','launch_web_studio.py','--no-browser'],{cwd:root,stdio:['ignore','pipe','pipe']})
let browser
try {
 const url=await new Promise((res,rej)=>{
   const timer=setTimeout(()=>rej(new Error('Local preview server timeout')),15000)
   server.stdout.on('data',c=>{const m=String(c).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);res(m[0])}})
   server.on('exit',c=>{clearTimeout(timer);rej(new Error('Local preview server exit '+c))})
 })
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const page=await browser.newPage({viewport:{width:1440,height:900}})
 const errors=[];page.on('pageerror',e=>errors.push(String(e)))
 await page.goto(url)
 await page.waitForSelector('.zgy-gnode')
 await page.waitForFunction(()=>document.querySelectorAll('.zgy-gedge').length===5)
 assert.equal(await page.locator('.zgy-gnode').count(),4)
 const header=page.locator('.zgy-gnode__header').first()
 const before=await header.boundingBox()
 await page.mouse.move(before.x+70,before.y+15);await page.mouse.down();await page.mouse.move(before.x+130,before.y+45,{steps:12});await page.mouse.up()
 await page.waitForTimeout(120)
 const after=await header.boundingBox();assert.ok(after.x>before.x+20,'node must drag')
 await page.getByText('镜头拍屏',{exact:true}).first().click()
 await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length>=3)
 await page.getByRole('button',{name:'适应画布',exact:true}).click()
 await page.getByPlaceholder('搜索节点').fill('FBX')
 assert.ok(await page.locator('.module-row').count()>0)
 assert.ok(await page.locator('.module-row').count()<30)
 await page.getByPlaceholder('搜索节点').fill('')
 const theme=page.locator('.topbar').getByRole('combobox').nth(1)
 const themes=[['液态玻璃','liquid-dark'],['黛青 · 扁平','daiqing-dark'],['国风 · 扁平','heritage']]
 for(const [label,value] of [...themes.slice(1),themes[0]]){
   await theme.click()
   const choices=page.getByRole('listbox').getByRole('option')
   assert.deepEqual((await choices.allTextContents()).map(x=>x.trim()),themes.map(x=>x[0]))
   await page.getByRole('option',{name:label,exact:true}).click()
   await page.waitForFunction(v=>document.querySelector('.zgy-root')?.getAttribute('data-zgy-theme')===v,value)
   assert.equal(await page.locator('.zgy-root--ambient').count(),0)
   assert.ok(await page.locator('.zgy-gnode').first().isVisible())
   const layer=await page.locator('.zgy-gnode').first().evaluate(el=>({
     transform:el.style.transform,willChange:getComputedStyle(el).willChange
   }))
   assert.match(layer.transform,/^translate3d\(/,'preserve Studio compositor-backed node coordinates')
   assert.equal(layer.willChange,'transform')
   if(value==='liquid-dark'){
     const optics=await page.locator('.zgy-gnode').first().evaluate(el=>{
       const style=getComputedStyle(el)
       return {blur:style.backdropFilter,background:style.backgroundImage}
     })
     assert.equal(optics.blur,'none','graph nodes must not sample a live blurred backdrop')
     assert.match(optics.background,/linear-gradient/,'static glass tint must remain')
   }
   if(process.env.STUDIO_THEME_SCREENSHOT_PREFIX)await page.screenshot({path:process.env.STUDIO_THEME_SCREENSHOT_PREFIX+'-'+value+'.png'})
   const bar=await page.locator('.topbar').boundingBox(),brand=await page.locator('.brand').boundingBox()
   assert.ok(brand.y>=bar.y-1 && brand.y+brand.height<=bar.y+bar.height+1,'topbar must contain brand/version')
 }
 if(process.env.STUDIO_WEB_SCREENSHOT)await page.screenshot({path:process.env.STUDIO_WEB_SCREENSHOT})
 await page.getByRole('button',{name:'更新管理',exact:true}).click()
 const panel=page.getByRole('region',{name:'更新管理'})
 const installed=panel.getByTestId('kit-version'),updateStatus=panel.getByTestId('studio-update-status')
 assert.equal(await installed.innerText(),kit.version)
 assert.equal(await panel.getByTestId('studio-web-version').innerText(),studio)
 assert.match(await updateStatus.innerText(),/暂无可安装的工作台更新包/)
 const releaseSummary=panel.getByTestId('kit-release-summary')
 assert.match(await releaseSummary.innerText(),/尚未检查/)
 let checks=0
 await page.route('https://api.github.com/repos/zgy-team/Zgy_UI_Kit/releases?per_page=30',route=>{
   const step=++checks
   if(step===1||step===3)return route.fulfill({status:503,body:'unavailable'})
   if(step===2)return route.fulfill({json:[
     {tag_name:currentTag,name:'Current release',assets:[]},
     {tag_name:nextTag,name:'Test next release',assets:[{name:'studio-web.zip'}],body:'Release notes'},
     {tag_name:'v1.99.0',name:'Prerelease',prerelease:true,assets:[]}
   ]})
   if(step===4)return route.fulfill({json:[{tag_name:currentTag,name:'Current release',assets:[]}]})
   return route.fulfill({json:[{tag_name:'v1.99.0',name:'Prerelease',prerelease:true,assets:[]}]})
 })
 await page.getByRole('button',{name:'检查在线版本',exact:true}).click()
 await panel.getByRole('alert').waitFor()
 assert.match(await releaseSummary.innerText(),/尚无成功读取/)
 await page.getByRole('button',{name:'检查在线版本',exact:true}).click()
 await page.getByText('Test next release',{exact:true}).waitFor()
 assert.ok((await releaseSummary.innerText()).includes('较新组件库 '+nextTag))
 assert.ok((await releaseSummary.innerText()).includes('当前仍为 '+currentTag))
 await page.getByRole('combobox',{name:'选择发布版本'}).click()
 assert.equal(await page.getByRole('option').count(),2)
 await page.getByRole('option',{name:currentTag+' · 本页使用',exact:true}).click()
 await page.getByText('Current release',{exact:true}).waitFor()
 assert.equal(await installed.innerText(),kit.version)
 assert.equal(await panel.getByRole('button',{name:/下载|安装|切换/}).count(),0)
 if(process.env.STUDIO_WEB_UPDATE_SCREENSHOT)await page.screenshot({path:process.env.STUDIO_WEB_UPDATE_SCREENSHOT})
 await page.getByRole('button',{name:'检查在线版本',exact:true}).click()
 await panel.getByRole('alert').waitFor()
 assert.match(await panel.getByRole('alert').innerText(),/503/)
 assert.match(await releaseSummary.innerText(),/保留上次读取的结果/)
 await panel.getByText('Current release',{exact:true}).waitFor()
 assert.equal(await installed.innerText(),kit.version)
 assert.match(await updateStatus.innerText(),/暂无可安装的工作台更新包/)
 await page.getByRole('button',{name:'检查在线版本',exact:true}).click()
 await page.getByText(/本次未找到高于/).waitFor()
 assert.equal(await panel.getByRole('alert').count(),0)
 await page.getByRole('button',{name:'检查在线版本',exact:true}).click()
 await page.getByText(/本次未找到同一主版本/).waitFor()
 assert.equal(await panel.getByRole('combobox',{name:'选择发布版本'}).count(),0)
 assert.equal(await panel.getByRole('button',{name:/下载|安装|切换/}).count(),0)
 assert.equal(await installed.innerText(),kit.version)
 assert.equal(checks,5)
 await page.waitForTimeout(300)
 await page.getByRole('button',{name:'关闭',exact:true}).click()
 await page.getByText('镜头拍屏',{exact:true}).first().waitFor()
 await page.setViewportSize({width:700,height:800})
 await page.getByRole('button',{name:'适应画布',exact:true}).click()
 assert.equal(await page.locator('.inspector').isVisible(),false)
 assert.deepEqual(errors,[])
 console.log('Web preview: actual graph/edges/drag/search/template/resize/release selector passed')
}finally{if(browser)await browser.close();server.kill()}
