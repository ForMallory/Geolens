import {createApp} from 'vue'
import {createRouter,createWebHashHistory} from 'vue-router'
import App from './App.vue'
import Workspace from './views/Workspace.vue'
import Summary from './views/Summary.vue'
import Lobby from './views/Lobby.vue'
import Locate from './views/Locate.vue'
import './style.css'
import './interface.css'
const router=createRouter({history:createWebHashHistory(),scrollBehavior:()=>({top:0}),routes:[{path:'/',component:Lobby},{path:'/locate',component:Locate},{path:'/tutorial',component:Workspace,meta:{tutorial:true}},{path:'/play',component:Workspace},{path:'/summary',component:Summary}]})
createApp(App).use(router).mount('#app')
import './space.css'
import './comic.css'
