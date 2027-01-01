<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { assetUrl } from '../api/client'

const globe = ref<HTMLCanvasElement>()
const texture = new Image()
const ready = ref(false)

// Orthographic view of the existing Web Mercator relief. Render once, no WebGL context.
function draw() {
  const canvas = globe.value
  const ctx = canvas?.getContext('2d')
  if (!canvas || !ctx) return
  const size = canvas.width = canvas.height = Math.min(1280, Math.ceil(canvas.clientWidth * devicePixelRatio))
  const source = document.createElement('canvas')
  const n = source.width = source.height = texture.naturalWidth
  const buffer = source.getContext('2d')
  if (!buffer || !size) return
  buffer.drawImage(texture, 0, 0)
  const pixels = buffer.getImageData(0, 0, n, n).data
  const frame = ctx.createImageData(size, size)
  const pi = Math.PI
  const limit = Math.asinh(Math.tan(85 * pi / 180))
  const tilt = 0.56
  const sin = Math.sin(tilt), cos = Math.cos(tilt)
  for (let row=0; row<size; row++) {
    const y = 1 - 2 * (row + .5) / size
    for (let col=0; col<size; col++) {
      const x = 2 * (col + .5) / size - 1
      const depth = 1 - x*x - y*y
      if (depth <= 0) continue
      const z = Math.sqrt(depth)
      const lon = Math.atan2(x, z*cos - y*sin) + 1.32
      const lat = Math.asin(y*cos + z*sin)
      const u = Math.floor(n * ((lon/(2*pi) + 1.5) % 1))
      const v = Math.max(0, Math.min(n-1, Math.floor(n * (.5 - Math.asinh(Math.tan(lat))/(2*limit)))))
      const k = 4 * (v*n + u)
      const land = pixels[k+1] > pixels[k+2]
      const slope = (pixels[k] - pixels[Math.max(0,k-4-n*4)]) * .68
      const light = Math.max(.065, .6*z + .68*y - .49*x)
      const tone = (land ? 48 + pixels[k]*.74 + slope : pixels[k]*.85) * light
      const grid = Math.min(Math.abs(Math.sin(lon*12)), Math.abs(Math.sin(lat*12))) < .017 ? 19 : 0
      const rim = 145 * (1-z)**4 * (.38 + light)
      const i = (row*size+col)*4
      frame.data[i] = 4 + tone*.72 + rim*.58 + grid
      frame.data[i+1] = 14 + tone*1.22 + rim + grid
      frame.data[i+2] = 23 + tone*(land ? 1.12 : 1.66) + rim*1.12 + grid
      frame.data[i+3] = 255
    }
  }
  ctx.putImageData(frame,0,0)
  ready.value = true
}
onMounted(()=>{
  texture.onload = draw
  texture.src = assetUrl('/api/v1/maps/assets/terrain.png')
})
onBeforeUnmount(()=>{texture.onload = null})
</script>
<template>
  <div class="planet" aria-hidden="true">
    <canvas ref="globe" :class="{ready}"></canvas>
    <svg viewBox="0 0 600 600" fill="none">
      <circle cx="300" cy="300" r="316" stroke="currentColor" stroke-dasharray="1 7" stroke-width="5"/>
      <path d="M65 220 Q175 45 368 175 T572 326" stroke="currentColor" stroke-dasharray="5 6"/>
      <g transform="translate(368 175)" stroke="#ffc167">
        <circle r="26" opacity=".5"/><circle r="15"/><circle r="5" fill="#ffc167"/>
        <path d="M-33 0h14 M19 0h14 M0 -33v14 M0 19v14"/>
      </g>
    </svg>
  </div>
</template>
