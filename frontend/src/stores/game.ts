import { reactive } from 'vue'
import {request,freshId} from '../api/client'
import type {Session,Question,Clue,Match,Terrain,Position,Score,Unlocked,Review,Summary} from '../types'
const SESSION_KEY='geolens-session-v1'
export const game=reactive({
 session:null as Session|null, token:'', question:null as Question|null, inspections:[] as Clue[], matches:[] as Match[], terrain:null as Terrain|null, toolUsage:[] as unknown[],
 review:null as Review|null, score:null as Score|null, summary:null as Summary|null, loading:false,error:'',pending:false
})
let pendingIds=new Map<string,string>()
function key(action:string,target?:string){return [game.question?.question_id,action,target].join(':')}
function idFor(k:string){if(!pendingIds.has(k))pendingIds.set(k,freshId());return pendingIds.get(k)!}
function url(path=''){return '/sessions/'+encodeURIComponent(game.session!.session_id)+path}
const opts=()=>({token:game.token})
function state(s:Session){game.session=s;if(game.question)game.question.remaining_ep=s.remaining_ep}
function resetQuestion(){game.question=null;game.inspections=[];game.matches=[];game.terrain=null;game.review=null;game.score=null;game.toolUsage=[];pendingIds.clear()}
async function restore(s:Session,current=generation){
 if(current!==generation)return
 state(s);if(s.status==='finished'){const data=await request<Summary>(url('/summary'),opts());if(current===generation)game.summary=data;return}
 const q=await request<Question>(url('/question'),opts());if(current!==generation)return;game.question=q
 const unlocked=await request<Unlocked>(url('/unlocked'),opts())
 if(current!==generation)return;game.inspections=unlocked.inspections??[];game.matches=Array.isArray(unlocked.matches)?unlocked.matches:Object.values(unlocked.matches??{});game.terrain=unlocked.terrain??null;game.toolUsage=unlocked.tool_usage??[];game.question.remaining_ep=unlocked.remaining_ep??s.remaining_ep
 if(s.status==='review'){ const r=await request<Review>(url('/review'),opts());if(current===generation){game.review=r;game.score=r.score??null} }
}
let generation=0
export function clearGame(){
 generation++
 try{localStorage.removeItem(SESSION_KEY)}catch{}
 resetQuestion();game.session=null;game.token='';game.summary=null;game.error='';game.loading=false;game.pending=false
}
export async function openGame(_force=true){
 clearGame()
 const current=generation
 game.loading=true
 try {
 const s=await request<Session>('/sessions',{method:'POST',body:{}})
 if(current!==generation)return
 if(!s.token)throw Error('没有获得会话凭证')
 game.token=s.token
 await restore(s,current)
 }catch(e){if(current===generation)game.error=errText(e)}finally{if(current===generation)game.loading=false}
}
export function errText(e:unknown){return e instanceof Error ? e.message:'操作未完成，请重试。'}
export async function unlock(tool:'inspect'|'match'|'terrain',targetId?:string){
 if(!game.question||!game.session)throw Error('没有当前题目')
 const current=generation;game.pending=true;game.error='';const k=key(tool,targetId)
 try {
 const res=await request<{charged_ep:number;remaining_ep:number;unlocked:Clue|Match|Terrain}>(url('/'+tool),{...opts(),method:'POST',body:{question_id:game.question.question_id,request_id:idFor(k),...(targetId?{target_id:targetId}:{})}})
 if(current!==generation)throw Error('会话已结束');game.question.remaining_ep=res.remaining_ep;game.session.remaining_ep=res.remaining_ep
 if(tool==='inspect'){const clue=res.unlocked as Clue;if(!game.inspections.some(c=>c.knowledge_id===clue.knowledge_id))game.inspections.push(clue)}
 if(tool==='match'){const m=res.unlocked as Match;if(!game.matches.some(c=>c.match_id===m.match_id))game.matches.push(m)}
 if(tool==='terrain')game.terrain=res.unlocked as Terrain
 pendingIds.delete(k);return res.unlocked
 }catch(e){if(current===generation)game.error=errText(e);throw e}finally{if(current===generation)game.pending=false}
}
export async function submitGuess(position:Position){
 if(!game.question||!game.session)return
 const current=generation;game.pending=true;game.error='';const k=key('submit') // Reuse ID on network error, same data from map until confirmed.
 try {
 const result=await request<Score>(url('/submit'),{...opts(),method:'POST',body:{question_id:game.question.question_id,request_id:idFor(k),...position}})
 if(current!==generation)return;game.score=result
 game.session.status='review';game.session.total_score=game.score.cumulative_score??game.session.total_score+game.score.total_score
 pendingIds.delete(k)
 const review=await request<Review>(url('/review'),opts());if(current===generation)game.review=review
 }catch(e){if(current===generation)game.error=errText(e);throw e}finally{if(current===generation)game.pending=false}
}
export async function refreshReview(){const current=generation;if(game.session?.status==='review')try{const r=await request<Review>(url('/review'),opts());if(current===generation){game.review=r;if(!game.score)game.score=r.score??null}}catch(e){if(current===generation)game.error=errText(e)}}
export async function nextQuestion(){
 if(!game.session)return
 const current=generation;game.pending=true;game.error='';const k=key('next')
 try{
 const s=await request<Session>(url('/next'),{...opts(),method:'POST',body:{question_id:game.question?.question_id,request_id:idFor(k)}})
 if(current!==generation)return;resetQuestion();await restore(s,current)
 }catch(e){if(current===generation)game.error=errText(e);throw e}finally{if(current===generation)game.pending=false}
}
