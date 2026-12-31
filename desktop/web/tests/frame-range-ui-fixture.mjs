// Real native typed frame input replacing legacy JSON-invalid fixture.
export async function invalidFrames(page){
 const box=page.getByTestId('frame-range-editor'),select=box.getByLabel('时间范围来源')
 await select.focus();if(await select.inputValue()!=='custom')await select.press('End')
 if(await select.inputValue()!=='custom')throw Error('native frame mode did not become custom')
 const start=box.getByLabel('起始帧'),end=box.getByLabel('结束帧')
 await start.fill('2');await end.fill('1')
 return start
}
export async function clearInvalidFrames(field){await field.focus();await field.press('Escape')}
