import {spawn} from 'node:child_process'
import assert from 'node:assert/strict'
import {chromium} from '@playwright/test'
import {mkdtemp, mkdir, readFile, writeFile, rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const temp=await mkdtemp(join(tmpdir(),'studio-authoring-web-'))
const drafts=join(temp,'drafts'), scene=join(temp,'fixture.ma'), output=join(temp,'output')
await writeFile(scene,'//Maya ASCII fixture\n');await mkdir(output)
const server=spawn(process.env.STUDIO_PYTHON||'python',['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',drafts],{cwd:root,stdio:['ignore','pipe','pipe']})
let browser
try{
 const url=await new Promise((res,rej)=>{
  const timer=setTimeout(()=>rej(new Error('authoring server timeout')),15000)
  server.stdout.on('data',c=>{const hit=String(c).match(/http:\/\/127\.0\.0\.1:\d+\//);if(hit){clearTimeout(timer);res(hit[0])}})
  server.on('exit',code=>{clearTimeout(timer);rej(new Error('Server exited '+code))})
 })
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const page=await browser.newPage({viewport:{width:1440,height:900}})
 const errors=[];page.on('pageerror',e=>{errors.push(e.message);console.log('PAGE ERROR',e.message)}); page.setDefaultTimeout(12000)
 await page.goto(url)
 await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接'))
 await page.getByLabel('源场景',{exact:true}).fill(scene)
 await page.getByLabel('源场景',{exact:true}).press('Tab')
 await page.getByText('草稿已保存',{exact:true}).waitFor()
 await page.locator('.zgy-gnode').filter({hasText:'输出位置'}).locator('.zgy-gnode__header').click()
 await page.getByLabel('输出目录',{exact:true}).fill(output)
 await page.getByLabel('输出目录',{exact:true}).press('Tab')
 await page.getByText('草稿已保存',{exact:true}).waitFor()
 await page.getByRole('button',{name:'执行预检',exact:true}).click()
 await page.getByText('预检通过',{exact:true}).first().waitFor()
 const graph=JSON.parse(await readFile(join(drafts,'maya-fbx','workspace.json'),'utf8')).graph
 assert.equal(graph.nodes.find(n=>n.id==='source').params.source,scene)
 assert.equal(graph.nodes.find(n=>n.id==='output').params.directory,output)
 await page.reload()
 await page.getByLabel('源场景',{exact:true}).waitFor()
 assert.equal(await page.getByLabel('源场景',{exact:true}).inputValue(),scene)
 await page.getByRole('button',{name:'撤销',exact:true}).click()
 await page.getByText('已撤销',{exact:true}).waitFor()
 let historyGraph=JSON.parse(await readFile(join(drafts,'maya-fbx','workspace.json'),'utf8')).graph
 assert.notEqual(historyGraph.nodes.find(n=>n.id==='output').params.directory,output)
 await page.reload()
 await page.getByRole('button',{name:'重做',exact:true}).click()
 await page.getByText('已重做',{exact:true}).waitFor()
 historyGraph=JSON.parse(await readFile(join(drafts,'maya-fbx','workspace.json'),'utf8')).graph
 assert.equal(historyGraph.nodes.find(n=>n.id==='output').params.directory,output)
 await page.getByRole('button',{name:/空白工作流/}).click()
 await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===0)
 await page.getByRole('button',{name:'添加 打开源场景',exact:true}).click()
 await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===1)
 await page.getByText('草稿已保存',{exact:true}).waitFor()
 await page.getByRole('button',{name:'添加 输出位置',exact:true}).click()
 await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===2)
 await page.getByText('草稿已保存',{exact:true}).waitFor()
 const sourceNode=page.locator('.zgy-gnode').filter({hasText:'打开源场景'})
 const targetNode=page.locator('.zgy-gnode').filter({hasText:'输出位置'})
 await sourceNode.locator('[data-port-direction="output"] button').click()
 await targetNode.locator('[data-port-direction="input"] button').click()
 await page.waitForFunction(()=>document.querySelectorAll('.zgy-gedge').length===1)
 await page.getByText('草稿已保存',{exact:true}).waitFor()
 const blank=JSON.parse(await readFile(join(drafts,'maya-blank','workspace.json'),'utf8')).graph
 assert.equal(blank.edges.length,1)
 assert.equal(blank.nodes.length,2)
 await page.getByRole('button',{name:'撤销',exact:true}).click()
 await page.getByText('已撤销',{exact:true}).waitFor()
 await page.waitForFunction(()=>document.querySelectorAll('.zgy-gedge').length===0)
 await page.keyboard.press('Control+Shift+z')
 await page.getByText('已重做',{exact:true}).waitFor()
 await page.waitForFunction(()=>document.querySelectorAll('.zgy-gedge').length===1)
 await page.getByRole('button',{name:/场景导出 FBX/}).click()
 await page.getByLabel('源场景',{exact:true}).waitFor()
 assert.equal(await page.getByLabel('源场景',{exact:true}).inputValue(),scene)
 assert.deepEqual(errors,[])
 console.log('Web authoring: actual Python draft read/write, parameter changes, preflight, restart, blank graph, add/connect, undo/redo across reload and isolated drafts passed')
}finally{
 if(browser)await browser.close()
 server.kill()
 await new Promise(resolve=>setTimeout(resolve,400))
 await rm(temp,{recursive:true,force:true})
}
