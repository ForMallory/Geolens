const pathBase = (() => {
 const pathname = location.pathname
 // Vite dev and single root deployments have no prefix; directory paths are deployment bases.
 if (pathname.endsWith('/')) return pathname
 return pathname.slice(0, pathname.lastIndexOf('/')+1)
})()
export function assetUrl(path: string):string {
 if (!path) return ''
 if (path.startsWith('http:') || path.startsWith('https:') || path.startsWith('blob:') || path.startsWith('data:')) return path
 if(path.startsWith(pathBase)) return path
 return path.startsWith('/') ? pathBase + path.slice(1) : pathBase + path
}
export class ApiError extends Error { status:number;code?:string;constructor(message:string,status:number,code?:string){super(message);this.status=status;this.code=code} }
export async function request<T>(path:string,options:{method?:string;body?:unknown;token?:string;signal?:AbortSignal}={}):Promise<T>{
 const response = await fetch(assetUrl('/api/v1'+path),{ method:options.method??'GET', credentials:'same-origin',headers:{'Accept':'application/json',...(options.body!==undefined?{'Content-Type':'application/json'}:{}),...(options.token?{'Authorization':'Bearer '+options.token}:{})},body:options.body===undefined?undefined:JSON.stringify(options.body),signal:options.signal })
 let data:any
 try { data=await response.json() } catch { throw new ApiError('服务暂不可用，请稍后重试。',response.status) }
 if(!response.ok){ const d=data?.detail??data?.error??data; const msg=typeof d==='string'?d:typeof d?.message==='string'?d.message:Array.isArray(d)?'请求参数有误。':'操作未完成。'; throw new ApiError(msg,response.status,d?.code) }
 return data as T
}
export async function fetchAsset(path:string,token?:string,signal?:AbortSignal):Promise<Blob>{
 let res=await fetch(assetUrl(path),{headers:token?{Authorization:'Bearer '+token}:{},credentials:'same-origin',signal})
 if(!res.ok) throw new ApiError('资源加载失败，请重试。',res.status)
 return res.blob()
}
export function freshId(){return globalThis.crypto?.randomUUID?.()??Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('')}
