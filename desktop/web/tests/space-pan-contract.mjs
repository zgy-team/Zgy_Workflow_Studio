import assert from 'node:assert/strict'
import {isSpace,plainSpace,primaryLeft,createSpaceClickGuard} from '../src/spacePan.js'
const press={isTrusted:true,code:'Space',key:' '};assert(isSpace(press));assert(plainSpace(press))
for(const field of ['isComposing','ctrlKey','metaKey','altKey','shiftKey'])assert(!plainSpace({...press,[field]:true}))
assert(!plainSpace({...press,isTrusted:false}));assert(!plainSpace({...press,keyCode:229}))
const down={isTrusted:true,isPrimary:true,pointerType:'mouse',button:0,pointerId:1}
assert(primaryLeft(down));assert(!primaryLeft({...down,pointerType:'touch'}));assert(!primaryLeft({...down,button:1}));assert(!primaryLeft({...down,shiftKey:true}));assert(!primaryLeft({...down,isTrusted:false}))
const guard=createSpaceClickGuard(),click={...down,detail:1}
guard.fresh(down);guard.capture(1)
assert(!guard.click({...click,detail:0}),'native keyboard activation must remain available')
assert(guard.click(click));assert(guard.double({...click,detail:2}))
// Fresh ordinary click succeeds. A cross-gesture double-click may not enter a
// composite; after a normal single click, ordinary double-click works again.
guard.fresh(down);guard.capture(1);assert(guard.click(click));guard.fresh(down)
assert(!guard.click({...click,detail:2}));assert(guard.double({...click,detail:2}))
guard.fresh(down);assert(!guard.click(click));guard.fresh(down);assert(!guard.click({...click,detail:2}));assert(!guard.double({...click,detail:2}))
guard.fresh(down);guard.capture(1);assert(!guard.click({...click,pointerId:2}));assert(!guard.click({...click,isTrusted:false}))
console.log('trusted Space/mouse admission, IME/modifiers, click sequence and native keyboard contract pass')
