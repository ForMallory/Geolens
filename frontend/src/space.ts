import { reactive } from 'vue'
import type {Position,Score} from './types'
export const space=reactive({ready:false,center:null as Position|null,score:null as Score|null})
