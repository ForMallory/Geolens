import test from 'node:test'
import assert from 'node:assert/strict'
import {terrainNorthAngle} from '../src/composables/terrainOrientation.ts'

test('north indicator follows horizontal terrain camera orbit',()=>{
  assert.equal(terrainNorthAngle(0,1),0) // camera on south side, north ahead
  assert.equal(terrainNorthAngle(1,0),90) // camera on east side, north at right
  assert.equal(terrainNorthAngle(0,-1),180) // camera on north side, north behind
  assert.equal(terrainNorthAngle(-1,0),-90) // camera on west side, north at left
  assert.equal(terrainNorthAngle(2,2),45)
  assert.equal(terrainNorthAngle(20,20),45) // invariant to zoom
})
