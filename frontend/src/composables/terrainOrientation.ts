// North is -Z on the terrain: raster row zero lies at the negative-Z edge.
// The orbit position relative to its target determines the horizontal camera
// heading. North rotates clockwise on screen when the camera turns west.
export function terrainNorthAngle(cameraOffsetX:number,cameraOffsetZ:number):number {
  return Math.atan2(cameraOffsetX,cameraOffsetZ)*180/Math.PI
}
