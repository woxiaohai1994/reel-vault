import { UI, CSS, SAMPLES } from "./bundle.js";

const MAX = 20*1024*1024;
const rights = ["unknown","internal","export"];
const types = ["角色","场景","产品","道具","动作","其他"];
const mime = {png:"image/png", jpg:"image/jpeg", jpeg:"image/jpeg",webp:"image/webp",gif:"image/gif",bmp:"image/bmp",tif:"image/tiff",tiff:"image/tiff",psd:"application/octet-stream",psb:"application/octet-stream",pdf:"application/pdf",txt:"text/plain",mp4:"video/mp4",webm:"video/webm",mov:"video/quicktime",wav:"audio/wav",mp3:"audio/mpeg",m4a:"audio/mp4"};
const security = {"cache-control":"private, no-store","x-content-type-options":"nosniff","referrer-policy":"same-origin","content-security-policy":"default-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self' https://chatgpt.com; form-action 'self'"};
const row = () => ({projects:[],files:[],cards:[],versions:[],shots:[],uses:[],events:[]});
const enc = new TextEncoder();
const newId = () => crypto.randomUUID();
const now = () => new Date().toISOString();
class Fault extends Error{constructor(code,msg){super(msg);this.code=code;}}
const no = (code,msg)=>{throw new Fault(code,msg);};
const field=(v,n=250,opt=false)=>{
  if(typeof v!=="string") {if(opt)return "";no(400,"请填写必填项。");}
  v=v.trim();if(v.length>n||(!opt&&!v))no(400,"输入为空或超过限制。");return v;
};
const match=(arr,id)=>arr.find(x=>x.id===id)||no(404,"找不到这个条目。");
const within=(arr,id,p)=>{const a=match(arr,id); if(a.project!==p)no(404,"找不到这个项目条目。"); return a;};
const json=(b,status=200)=>new Response(JSON.stringify(b),{status,headers:{...security,"content-type":"application/json; charset=utf-8"}});
const evt=(s,p,kind,detail)=>{s.events.push({project:p,kind,detail,time:now()});};
const isRevoked=(s,file)=>s.versions.some(v=>v.project===file.project&&v.status==="revoked"&&v.parts.some(p=>s.files.find(f=>f.id===p.file)?.hash===file.hash));
async function database(env){
 if(!env.DB||!env.MEDIA)no(503,"存储还在配置，请稍后再试。");
 await env.DB.prepare("INSERT OR IGNORE INTO reel_workspace(id,revision,payload) VALUES(1,0,?)").bind(JSON.stringify(row())).run();
 const record=await env.DB.prepare("SELECT revision,payload FROM reel_workspace WHERE id=1").first();
 return {revision:record.revision,s:JSON.parse(record.payload)};
}
async function save(env,rev,s){
 const payload=JSON.stringify(s);
 if(enc.encode(payload).length>750000)no(507,"已达到试用环境的记录容量。");
 const a=await env.DB.prepare("UPDATE reel_workspace SET revision=revision+1,payload=? WHERE id=1 AND revision=?").bind(payload,rev).run();
 if(a.meta.changes!==1)no(409,"另一个页面已改变资料，请刷新后重试。");
}
const appHtml=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>片库 · Reel Vault</title><link rel="stylesheet" href="/style.css"><script defer src="/ui.js"></script></head><body><header class="shell"><a class="brand" href="/"><span class="logo">▧</span><span>片库<small> REEL VAULT</small></span></a><span class="badge green">私有云试用</span></header><main class="content" id="app"><section class="intro"><h1>片组的正式参考库</h1><p>正在连接私有资料库…</p></section></main></body></html>`;
const texts={"/":appHtml,"/style.css":CSS,"/ui.js":UI};
const formats={"/":"text/html","/style.css":"text/css","/ui.js":"application/javascript"};
const list=(s,p)=>({projects:s.projects,...Object.fromEntries(["cards","files","versions","shots","uses","events"].map(k=>[k,s[k].filter(x=>x.project===p)]))});
const hex=buf=>Array.from(new Uint8Array(buf),x=>x.toString(16).padStart(2,"0")).join("");
const getHash=async buf=>hex(await crypto.subtle.digest("SHA-256",buf));
const safeName=n=>n.replace(/[\\/\u0000-\u001f\u007f]/g,"_");
const octets=key=>Uint8Array.from(atob(key),ch=>ch.charCodeAt(0));
async function objects(env,s,p,{orig,thumbnail,name,card,source,right}){
 const hash=await getHash(orig), id=newId();
 await env.MEDIA.put("orig/"+id,orig);
 try{
   if(thumbnail)await env.MEDIA.put("thumb/"+id,thumbnail,{httpMetadata:{contentType:"image/webp"}});
 }catch(e){await env.MEDIA.delete("orig/"+id);throw e;}
 s.files.push({id,project:p,card,name,source,right,hash,bytes:orig.byteLength,thumb:!!thumbnail,created:now()});
 return id;
}
async function addDemo(env,s,keys){
 const p=newId(), c=newId(), v1=newId(),v2=newId(),sh1=newId(),sh2=newId();
 s.projects.push({id:p,name:"示例 · S14 灯串短片",description:"验证同名文件、正式版本与镜头追溯。示例图是合成素材，可用来测试导出。"});
 s.cards.push({id:c,project:p,name:"S14 暖白灯串",kind:"产品",brief:"近景借结构，夜景借暖光。"});
 const refs=[];
 for(const [i,entry] of SAMPLES.entries()){
   const a=await objects(env,s,p,{orig:octets(entry[0]),thumbnail:octets(entry[1]),name:i===2?"夜景.png":"灯座.png",card:c,source:"系统合成示例",right:"export"});
   keys.push(a);refs.push(a);
 }
 s.versions.push({id:v1,project:p,card:c,variant:"暖白",seq:1,status:"published",note:"第一版",parts:[{file:refs[0],role:"正式参考",note:"只借双凹槽结构"},{file:refs[2],role:"补充参考",note:"只借暖色氛围"}],created:now()},
 {id:v2,project:p,card:c,variant:"暖白",seq:2,status:"published",note:"新版结构不影响旧镜头",parts:[{file:refs[1],role:"正式参考",note:"新版三道凹槽"}],created:now()});
 for(const [id,code,title] of [[sh1,"07","沿用旧版"],[sh2,"08","使用新版"]])s.shots.push({id,project:p,code,title,needs:[c]});
 for(const [shot,version,file,note,index] of [[sh1,v1,refs[0],"只用灯座结构",0],[sh1,v1,refs[2],"保留暖光",1],[sh2,v2,refs[1],"使用新版",0]])
   s.uses.push({id:newId(),project:p,shot,version,file,note,index,active:true,created:now()});
 evt(s,p,"建立示例项目","合成示例，两份同名原件，分别绑定 v1 和 v2。");return p;
}
function imageMatch(b){
 const a=new Uint8Array(b);
 return a.length>=12&&a[0]===82&&a[1]===73&&a[2]===70&&a[3]===70&&a[8]===87&&a[9]===69&&a[10]===66&&a[11]===80;
}
async function upload(req,env,s,keys){
 if(Number(req.headers.get("Content-Length"))>MAX+300000)no(413,"试用版单文件最多 20 MiB。");
 const f=await req.formData(),p=match(s.projects,f.get("project")).id,card=f.get("card")||null;
 if(card)within(s.cards,card,p);
 const source=field(f.get("source"),700),right=field(f.get("right"));
 if(!rights.includes(right))no(400,"请选择用途范围。");
 const a=f.get("file");
 if(!a||typeof a.arrayBuffer!=="function"||a.size===0||a.size>MAX)no(400,"请选择有效的文件，单份最多 20 MiB。");
 if(s.files.length>=250)no(507,"最多可收录 250 个文件，请用小项目试跑。");
 const name=safeName(field(a.name,180));
 if(!mime[name.toLowerCase().split(".").at(-1)])no(400,"暂不支持这种文件类型。");
 const raw=await a.arrayBuffer(); const t=f.get("thumb"); let thumbnail=null;
 if(t&&typeof t.arrayBuffer==="function"&&t.size<=230000){const b=await t.arrayBuffer();if(imageMatch(b))thumbnail=b;}
 const file=await objects(env,s,p,{orig:raw,thumbnail,name,card,source,right}); keys.push(file);evt(s,p,"收录候选",name);return {file};
}
function change(s,a){
 if(a.action==="project"){const id=newId();s.projects.push({id,name:field(a.name,100),description:field(a.description,1500,true)});evt(s,id,"建立项目","");return {project:id};}
 const p=match(s.projects,a.project).id; const card=id=>within(s.cards,id,p), file=id=>within(s.files,id,p), version=id=>within(s.versions,id,p), shot=id=>within(s.shots,id,p);
 let result={};
 switch(a.action){
 case "card":{
  const kind=field(a.kind,20);if(!types.includes(kind))no(400,"请选择资产类型。");
  const data={name:field(a.name,120),kind,brief:field(a.brief,1600,true)};
  if(a.id){Object.assign(card(a.id),data);result={card:a.id};}
  else{const id=newId();s.cards.push({id,project:p,...data});result={card:id};}
  evt(s,p,a.id?"更新资料卡":"新建资产卡",data.name);break;}
 case "file":{
  const f=file(a.id);if(s.versions.some(v=>v.project===p&&v.parts.some(x=>x.file===f.id)))no(409,"已发布文件的归属和权限不能直接覆盖。");
  if(a.card)card(a.card);
  if(!rights.includes(a.right))no(400,"请选择用途范围。");
  Object.assign(f,{card:a.card||null,right:a.right,source:field(a.source,700)});evt(s,p,"整理候选",f.name);break;}
 case "publish":{
  const c=card(a.card),variant=field(a.variant,60);
  if(!Array.isArray(a.parts)||a.parts.length===0||a.parts.length>20||new Set(a.parts.map(x=>x.file)).size!==a.parts.length)no(400,"请勾选不同参考文件。");
  const parts=a.parts.map(x=>{
   const f=file(x.file);
   if(f.card!==c.id||f.right==="unknown"||isRevoked(s,f)||!["封面","正式参考","补充参考"].includes(x.role))no(400,"只可发布本卡下已确认用途范围、未撤权的文件。");
   return {file:f.id,note:field(x.note,450,true),role:x.role};
  });
  if(parts.every(x=>x.role==="封面"))no(400,"版本至少需要一份正式或补充参考。");
  const seq=1+Math.max(0,...s.versions.filter(v=>v.card===c.id&&v.variant===variant).map(v=>v.seq));
  const id=newId();s.versions.push({id,project:p,card:c.id,variant,seq,status:"published",note:field(a.note,1000,true),parts,created:now()});
  evt(s,p,"发布版本",c.name+" · "+variant+" v"+seq);result={version:id};break;}
 case "status":{
  const v=version(a.id);
  if(v.status==="revoked"||!["retired","revoked"].includes(a.status))no(409,"版本状态不可改。");
  const reason=field(a.reason,220,a.status!=="revoked");v.status=a.status;evt(s,p,a.status==="revoked"?"撤权":"停用",v.variant+" v"+v.seq+" "+reason);break;}
 case "shot":{
  const code=field(a.code,30);if(s.shots.some(x=>x.project===p&&x.code===code))no(409,"镜头编号已存在。");
  const id=newId();s.shots.push({id,project:p,code,title:field(a.title,120),needs:[]});result={shot:id};break;}
 case "need":{const sh=shot(a.shot),c=card(a.card);if(!sh.needs.includes(c.id))sh.needs.push(c.id);break;}
 case "use":{
  const sh=shot(a.shot),v=version(a.version),f=file(a.file);
  if(v.status!=="published"||isRevoked(s,f)||!v.parts.some(x=>x.file===f.id&&x.role!=="封面"))no(400,"所选版本或文件不可引用。");
  const siblings=s.uses.filter(x=>x.shot===sh.id);
  let index=1+Math.max(-1,...siblings.map(x=>x.index));
  if(a.previous){const prev=match(siblings,a.previous);if(!prev.active)no(409,"此引用已被替换。");prev.active=false;index=prev.index;}
  s.uses.push({id:newId(),project:p,shot:sh.id,version:v.id,file:f.id,note:field(a.note,800,true),index,active:true,created:now()});
  if(!sh.needs.includes(v.card))sh.needs.push(v.card);
  evt(s,p,"记录镜头引用",sh.code+" · "+card(v.card).name+" v"+v.seq);break;}
 default:no(404,"操作不存在。");
 }
 return result;
}
const crcTable=Uint32Array.from({length:256},(_,v)=>{for(let j=0;j<8;j++)v=(v>>>1)^((v&1)?0xedb88320:0);return v;});
const crc32=bytes=>{let c=0xffffffff;for(const b of bytes)c=crcTable[(c^b)&255]^(c>>>8);return (c^0xffffffff)>>>0;};
function zip(entries){
 const local=[], central=[];let offset=0,centralLen=0;
 for(const [name,blob] of entries){
  const n=enc.encode(name),data=new Uint8Array(blob),crc=crc32(data),l=new Uint8Array(30+n.length),c=new Uint8Array(46+n.length);
  const a=new DataView(l.buffer),b=new DataView(c.buffer);
  a.setUint32(0,0x04034b50,true);a.setUint16(4,20,true);a.setUint16(6,2048,true);a.setUint32(14,crc,true);a.setUint32(18,data.length,true);a.setUint32(22,data.length,true);a.setUint16(26,n.length,true);l.set(n,30);
  b.setUint32(0,0x02014b50,true);b.setUint16(4,20,true);b.setUint16(6,20,true);b.setUint16(8,2048,true);b.setUint32(16,crc,true);b.setUint32(20,data.length,true);b.setUint32(24,data.length,true);b.setUint16(28,n.length,true);b.setUint32(42,offset,true);c.set(n,46);
  offset+=l.length+data.length;centralLen+=c.length;local.push(l,data);central.push(c);
 }
 const end=new Uint8Array(22),v=new DataView(end.buffer);v.setUint32(0,0x06054b50,true);v.setUint16(8,entries.length,true);v.setUint16(10,entries.length,true);v.setUint32(12,centralLen,true);v.setUint32(16,offset,true);
 return new Blob([...local,...central,end],{type:"application/zip"});
}
async function exportShot(env,s,shot){
 const refs=s.uses.filter(u=>u.shot===shot.id&&u.active).sort((a,b)=>a.index-b.index);
 const rows=[],entries=[],allowed=[];
 let bytes=0;
 for(const u of refs){
  const v=match(s.versions,u.version),f=match(s.files,u.file),c=match(s.cards,v.card),part=match(v.parts.map(p=>({...p,id:p.file})),f.id);
  const revoked=v.status==="revoked"||isRevoked(s,f);
  let filename=null;
  if(!revoked&&f.right==="export"){
   bytes+=f.bytes;if(bytes>32*1024*1024)no(413,"试用版单包最多 32 MiB，请分开下载。");
   filename="media/"+(rows.length+1)+"_"+safeName(f.name);allowed.push([filename,f.id]);
  }
  rows.push({asset:c.name,variant:v.variant,version:v.seq,version_id:v.id,role:part.role,reference_note:revoked?null:part.note,shot_note:revoked?null:u.note,
    file:filename,sha256:filename?f.hash:null,status:filename?"已包含":revoked?"撤权，仅保留历史":"仅记录，未授权导出原件"});
 }
 for(const [n,id] of allowed){const obj=await env.MEDIA.get("orig/"+id);if(!obj)no(409,"一份原件不可用。");entries.push([n,await obj.arrayBuffer()]);}
 entries.unshift(["manifest.json",enc.encode(JSON.stringify({shot:shot.code,description:shot.title,references:rows},null,2))]);
 return zip(entries);
}
async function serve(req,env){
 const path=new URL(req.url).pathname;
 if(req.method==="GET"&&Object.hasOwn(texts,path))return new Response(texts[path],{headers:{...security,"content-type":formats[path]+"; charset=utf-8"}});
 if(path==="/healthz")return json({status:"ready",database:!!env.DB,media:!!env.MEDIA});
 if(!path.startsWith("/api/"))return json({error:"页面不存在。"},404);
 if(req.method==="POST"&&(req.headers.get("X-Reel-Request")!=="1"||req.headers.get("Sec-Fetch-Site")==="cross-site"))no(403,"请从片库页面操作。");
 const {s,revision}=await database(env);
 if(req.method==="GET"&&path==="/api/state")return json({...list(s,new URL(req.url).searchParams.get("project")),revision});
 const media=path.match(/^\/api\/file\/([a-f0-9-]+)\/(preview|download)$/);
 if(req.method==="GET"&&media){
  const f=match(s.files,media[1]);if(isRevoked(s,f))no(403,"该素材已撤权。");
  const preview=media[2]==="preview";
  if(!preview&&f.right!=="export")no(403,"未授权导出原件。");
  const object=await env.MEDIA.get((preview?"thumb/":"orig/")+f.id);if(!object)no(404,"未生成缩略图。");
  const h={...security,"content-type":preview?"image/webp":"application/octet-stream"};
  if(!preview)h["content-disposition"]="attachment; filename*=UTF-8''"+encodeURIComponent(f.name).replace(/['()*]/g,c=>"%"+c.charCodeAt(0).toString(16));
  return new Response(object.body,{headers:h});
 }
 if(req.method!=="POST"||!["/api/change","/api/upload","/api/export"].includes(path))no(404,"找不到这个入口。");
 const keys=[];
 try{
  if(path==="/api/export"){
   const a=await req.json(),shot=within(s.shots,a.shot,match(s.projects,a.project).id);
   const out=await exportShot(env,s,shot);
   evt(s,shot.project,"导出镜头引用包",shot.code);await save(env,revision,s);
   return new Response(out,{headers:{...security,"content-type":"application/zip","content-disposition":"attachment; filename=reel-shot.zip"}});
  }
  let result;
  if(path==="/api/upload")result=await upload(req,env,s,keys);
  else{
   const a=await req.json();
   if(a.revision!==revision)no(409,"页面不是最新状态，请刷新后重试。");
   if(a.action==="demo"){
    if(s.projects.some(x=>x.name==="示例 · S14 灯串短片"))no(409,"示例项目已存在。");
    result={project:await addDemo(env,s,keys)};
   }else result=change(s,a);
  }
  await save(env,revision,s);return json(result);
 }catch(e){
  for(const id of keys){try{await env.MEDIA.delete(["orig/"+id,"thumb/"+id]);}catch{}}
  throw e;
 }
}
export default {async fetch(req,env){
 try{return await serve(req,env);}
 catch(e){if(e instanceof Fault)return json({error:e.message},e.code);console.error(e);return json({error:"操作未完成，请稍后重试。"},500);}
}};
