import test from 'node:test'
import assert from 'node:assert/strict'
import {MAP_MODES,mapVisibility,gameMapRoute} from '../src/composables/mapModes.ts'
test('three exclusive game map modes and visibility-only fallback',()=>{
 assert.deepEqual(MAP_MODES.map(x=>x.id),['satellite','administrative','climate'])
 assert.deepEqual(mapVisibility('satellite',true,true,false),{fallback:true,satellite:true,admin:false,climate:false})
 assert.deepEqual(mapVisibility('administrative',false,true,false),{fallback:true,satellite:false,admin:true,climate:false})
 assert.deepEqual(mapVisibility('climate',true,false,false),{fallback:true,satellite:true,admin:false,climate:false})
 assert.deepEqual(mapVisibility('climate',true,true,false),{fallback:false,satellite:false,admin:false,climate:true})
 assert.equal(gameMapRoute('/'),false);assert.equal(gameMapRoute('/summary'),false);assert.equal(gameMapRoute('/play'),true);assert.equal(gameMapRoute('/tutorial'),true)
})
