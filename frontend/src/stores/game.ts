import { reactive } from 'vue'
import {request,freshId,ApiError} from '../api/client'
import type {Session,Question,Clue,Match,Terrain,Position,Score,Unlocked,Review,Summary} from '../types'
const SESSION_KEY='geolens-session-v1'
const saved=()=>{try{return JSON.parse(localStorage.getItem(SESSION_KEY)||'null') as {id:string;token:string}|null}catch{return null}}
// The lobby may read progress, but must never start or reset a session.
export async function savedProgress(signal: AbortSignal) {
 const current = saved()
 if (!current?.id || !current.token) return null
 return request<Session>('/sessions/'+encodeURIComponent(current.id), {token:current.token, signal})
}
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
async function restore(s:Session){
 state(s);if(s.status==='finished'){game.summary=await request<Summary>(url('/summary'),opts());return}
 game.question=await request<Question>(url('/question'),opts())
 const unlocked=await request<Unlocked>(url('/unlocked'),opts())
 game.inspections=unlocked.inspections??[];game.matches=Array.isArray(unlocked.matches)?unlocked.matches:Object.values(unlocked.matches??{});game.terrain=unlocked.terrain??null;game.toolUsage=unlocked.tool_usage??[];game.question.remaining_ep=unlocked.remaining_ep??s.remaining_ep
 if(s.status==='review'){ game.review=await request<Review>(url('/review'),opts());game.score=game.review.score??null }
}
export async function openGame(force=false){
 game.loading=true;game.error='';resetQuestion();game.summary=null
 try {
 const old=!force?saved():null
 if(old){
 try{
 game.token=old.token
 const s=await request<Session>('/sessions/'+encodeURIComponent(old.id),opts());await restore(s);return
 }catch(e){if(!(e instanceof ApiError)||![401,403,404,410].includes(e.status))throw e;localStorage.removeItem(SESSION_KEY)}
 }
 const s=await request<Session>('/sessions',{method:'POST',body:{}})
 if(!s.token)throw Error('没有获得会话凭证')
 game.token=s.token
 localStorage.setItem(SESSION_KEY,JSON.stringify({id:s.session_id,token:s.token}))
 await restore(s)
 }catch(e){game.error=errText(e)}finally{game.loading=false}
}
export function errText(e:unknown){return e instanceof Error ? e.message:'操作未完成，请重试。'}
export async function unlock(tool:'inspect'|'match'|'terrain',targetId?:string){
 if(!game.question||!game.session)throw Error('没有当前题目')
 game.pending=true;game.error='';const k=key(tool,targetId)
 try {
 const res=await request<{charged_ep:number;remaining_ep:number;unlocked:Clue|Match|Terrain}>(url('/'+tool),{...opts(),method:'POST',body:{question_id:game.question.question_id,request_id:idFor(k),...(targetId?{target_id:targetId}:{})}})
 game.question.remaining_ep=res.remaining_ep;game.session.remaining_ep=res.remaining_ep
 if(tool==='inspect'){const clue=res.unlocked as Clue;if(!game.inspections.some(c=>c.knowledge_id===clue.knowledge_id))game.inspections.push(clue)}
 if(tool==='match'){const m=res.unlocked as Match;if(!game.matches.some(c=>c.match_id===m.match_id))game.matches.push(m)}
 if(tool==='terrain')game.terrain=res.unlocked as Terrain
 pendingIds.delete(k);return res.unlocked
 }catch(e){game.error=errText(e);throw e}finally{game.pending=false}
}
export async function submitGuess(position:Position){
 if(!game.question||!game.session)return
 game.pending=true;game.error='';const k=key('submit') // Reuse ID on network error, same data from map until confirmed.
 try {
 game.score=await request<Score>(url('/submit'),{...opts(),method:'POST',body:{question_id:game.question.question_id,request_id:idFor(k),...position}})
 game.session.status='review';game.session.total_score=game.score.cumulative_score??game.session.total_score+game.score.total_score
 pendingIds.delete(k)
 game.review=await request<Review>(url('/review'),opts())
 }catch(e){game.error=errText(e);throw e}finally{game.pending=false}
}
export async function refreshReview(){if(game.session?.status==='review')try{game.review=await request<Review>(url('/review'),opts());game.score=game.review.score??game.score}catch(e){game.error=errText(e)}}
export async function nextQuestion(){
 if(!game.session)return
 game.pending=true;game.error='';const k=key('next')
 try{
 const s=await request<Session>(url('/next'),{...opts(),method:'POST',body:{question_id:game.question?.question_id,request_id:idFor(k)}})
 resetQuestion();await restore(s)
 }catch(e){game.error=errText(e);throw e}finally{game.pending=false}
}
