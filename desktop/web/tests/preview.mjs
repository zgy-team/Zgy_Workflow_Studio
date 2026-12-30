import {spawn} from 'node:child_process'
import assert from 'node:assert/strict'
import {chromium} from '@playwright/test'
import {fileURLToPath} from 'node:url'
import {resolve} from 'node:path'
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
 if(process.env.STUDIO_WEB_SCREENSHOT)await page.screenshot({path:process.env.STUDIO_WEB_SCREENSHOT})
 await page.getByRole('button',{name:'更新管理',exact:true}).click()
 await page.route('https://api.github.com/repos/zgy-team/Zgy_UI_Kit/releases?per_page=30',route=>route.fulfill({json:[
   {tag_name:'v1.13.6',name:'Test next release',assets:[{name:'zgy_ui-1.13.5.zip'}],body:'Release notes'},
   {tag_name:'v1.13.5',name:'Current release',assets:[]},
   {tag_name:'v1.99.0',name:'Prerelease',prerelease:true,assets:[]}
 ]}))
 await page.getByRole('button',{name:'检查在线版本',exact:true}).click()
 await page.getByText('Test next release',{exact:true}).waitFor()
 await page.getByRole('combobox',{name:'选择发布版本'}).click()
 assert.equal(await page.getByRole('option').count(),2)
 await page.getByRole('option',{name:/v1\.13\.5/}).click()
 await page.getByText('Current release',{exact:true}).waitFor()
 assert.equal(await page.getByRole('button',{name:'下载并切换（待 Web 发布包）'}).isDisabled(),true)
 await page.waitForTimeout(300)
 if(process.env.STUDIO_WEB_UPDATE_SCREENSHOT)await page.screenshot({path:process.env.STUDIO_WEB_UPDATE_SCREENSHOT})
 await page.getByRole('button',{name:'关闭',exact:true}).click()
 await page.getByText('镜头拍屏',{exact:true}).first().waitFor()
 await page.setViewportSize({width:700,height:800})
 await page.getByRole('button',{name:'适应画布',exact:true}).click()
 assert.equal(await page.locator('.inspector').isVisible(),false)
 assert.deepEqual(errors,[])
 console.log('Web preview: actual graph/edges/drag/search/template/resize/release selector passed')
}finally{if(browser)await browser.close();server.kill()}
