import test from 'node:test'
import assert from 'node:assert/strict'
import {resultBounds,resultPadding} from '../src/composables/resultMap.ts'
test('result bounds use shortest antimeridian span and sorted latitudes',()=>{
 assert.deepEqual(resultBounds({longitude:179,latitude:40},{longitude:-179,latitude:20}),[[179,20],[181,40]])
 assert.deepEqual(resultBounds({longitude:-179,latitude:-10},{longitude:179,latitude:40}),[[-181,-10],[-179,40]])
 assert.deepEqual(resultBounds({longitude:50,latitude:40},{longitude:20,latitude:50}),[[20,40],[50,50]])
})
test('result camera retains visible area above review panel on mobile and desktop',()=>{
 for(const [w,h] of [[390,844],[1440,900],[800,480],[320,568]]){
  const p=resultPadding(w,h)
  assert.ok(p.left+p.right<w)
  assert.ok(p.top+p.bottom<h)
  assert.ok(p.bottom>=h*.42)
 }
})
