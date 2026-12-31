import {createApp} from 'vue'
import {createRouter,createWebHashHistory} from 'vue-router'
import App from './App.vue'
import Workspace from './views/Workspace.vue'
import Summary from './views/Summary.vue'
import './style.css'
const router=createRouter({history:createWebHashHistory(),routes:[{path:'/',redirect:()=>localStorage.getItem('geolens-tutorial-seen')?'/play':'/tutorial'},{path:'/tutorial',component:Workspace,meta:{tutorial:true}},{path:'/play',component:Workspace},{path:'/summary',component:Summary}]})
createApp(App).use(router).mount('#app')
