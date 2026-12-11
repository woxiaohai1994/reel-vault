"use strict";
const host=document.querySelector("#app");
const params=new URLSearchParams(location.search);
let project=params.get("p"),tab=params.get("tab")||"library",card=params.get("card")||"";
let state={projects:[],cards:[],files:[],versions:[],shots:[],uses:[],events:[],revision:0},notice="",error="",busy=false;
const typeNames=["角色","场景","产品","道具","动作","其他"];
const rights={unknown:"待确认",internal:"仅项目内参考",export:"可用于项目及导出"};
const statusNames={published:"可用",retired:"已停用",revoked:"已撤权"};
const tabs={library:"正式资产库",inbox:"素材收件箱",needs:"缺项与发布",uses:"镜头引用",team:"操作记录"};
const e=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const find=(k,id)=>state[k].find(x=>x.id===id);
const idLink=(t,c="")=>"?"+new URLSearchParams({p:project,tab:t,...(c&&{card:c})});
const link=(t,c,label)=>`<a class="button" href="${e(idLink(t,c))}">${e(label)}</a>`;
const hidden=(k,v)=>`<input type="hidden" name="${e(k)}" value="${e(v)}">`;
const options=(vals,v)=>vals.map(x=>`<option value="${e(x[0])}" ${x[0]===v?"selected":""}>${e(x[1])}</option>`).join("");
const types=v=>options(typeNames.map(x=>[x,x]),v);
const rightsOpt=v=>options(Object.entries(rights),v);
const cardOptions=v=>options([["","未分类"],...state.cards.map(x=>[x.id,x.name])],v);
const versions=c=>state.versions.filter(v=>v.card===c.id).slice().reverse();
const paletteCard=c=>{const v=versions(c).find(x=>x.status==="published");return v?find("files",(v.parts.find(p=>p.role==="封面")||v.parts[0])?.file):null;};
const locked=f=>f&&state.versions.some(v=>v.status==="revoked"&&v.parts.some(p=>find("files",p.file)?.hash===f.hash));
const pic=(f,alt)=>`<div class="art">${f?.thumb&&!locked(f)?`<img loading="lazy" src="/api/file/${e(f.id)}/preview" alt="${e(alt||f.name)}">`:""}<span aria-hidden="true">▧</span></div>`;
const badge=(s,green=false)=>`<span class="badge ${green?"green":""}">${e(s)}</span>`;
const taken=f=>f.right==="export"&&!locked(f)?`<a href="/api/file/${e(f.id)}/download">下载原件</a>`:"";
const errBox=()=>`${notice?`<div class="toast" role="status">${e(notice)}</div>`:""}${error?`<div class="toast error" role="alert">${e(error)}</div>`:""}`;
const input=(name,value="",extra="")=>`<input name="${name}" value="${e(value)}" ${extra}>`;
async function request(path,body){
 const post=body!==undefined, multipart=body instanceof FormData;
 const res=await fetch(path,post?{method:"POST",headers:{"X-Reel-Request":"1",...(multipart?{}:{"Content-Type":"application/json"})},body:multipart?body:JSON.stringify(body)}:{});
 if(!res.ok){let detail="请求未完成。请刷新后重试。";try{detail=(await res.json()).error||detail;}catch{}throw new Error(detail);}
 return res;
}
async function load(){state=await (await request("/api/state"+(project?"?"+new URLSearchParams({project}):""))).json();}
function home(){return `<section class="intro"><small class="eyebrow">PRODUCTION ASSET LIBRARY</small><h1>我的项目</h1><p>从候选素材，到每个镜头都能找回的可信版本。数据保存在私有线上空间。</p></section>
<div class="grid">${state.projects.map(p=>`<a class="tile project-tile" href="?${e(new URLSearchParams({p:p.id}))}"><small class="eyebrow">项目</small><h2>${e(p.name)}</h2><p>${e(p.description||"打开正式资产库")}</p><span>进入项目 →</span></a>`).join("")||`<div class="empty">还没有项目。可以先创建示例，练习版本锁定和导出。</div>`}</div>
<div class="two"><section class="panel"><h2>新建项目</h2><form data-do="project" class="stack"><label>项目名<input name="name" required maxlength="100" placeholder="例如：S14 安装短片"></label><label>目标<textarea name="description" maxlength="1500"></textarea></label><button class="primary">创建项目</button></form></section>
<section class="panel"><h2>先看一个能跑的示例</h2><p class="muted">两份同名灯座图与两个镜头。发布新版后，旧镜头仍可导出旧版。</p><form data-do="demo" class="stack"><button class="primary">创建合成示例</button></form></section></div>`;}
function fileItem(f,c,i){
 return `<div class="candidate"><div class="candidate-head">${pic(f)}<div><strong>${e(f.name)}</strong><p>${e(f.source)} · ${e(rights[f.right])} · ${(f.bytes/1048576).toFixed(2)} MiB</p>${taken(f)}</div></div>
 ${c?`<div class="pick"><label class="check"><input type="checkbox" form="publication" name="selected" value="${e(f.id)}" ${f.right==="unknown"||locked(f)?"disabled":""}>选入本版</label>
 <label>顺序<input type="number" name="n_${e(f.id)}" value="${i+1}" form="publication"></label>
 <label>用途<select form="publication" name="r_${e(f.id)}"><option>正式参考</option><option>补充参考</option><option>封面</option></select></label>
 <label>参考说明<input form="publication" name="t_${e(f.id)}" placeholder="只借什么" maxlength="450"></label></div>`:""}
 <details><summary>归类与权限</summary><form data-do="file" class="stack">${hidden("id",f.id)}<label>归属资产<select name="card">${cardOptions(f.card||"")}</select></label><label>来源${input("source",f.source,"required maxlength=700")}</label><label>使用权限<select name="right">${rightsOpt(f.right)}</select></label><button>保存归类</button></form></details></div>`;
}
function inbox(c){
 const files=state.files.filter(x=>x.card===(c?.id||null)).slice().reverse();
 return `<section class="heading"><div><h2>素材收件箱</h2><p>候选不自动变成正式资产。先确认来源与用途，再选入具体版本。</p></div></section>
 <form data-nav="inbox" class="row"><select name="card" aria-label="候选归属">${cardOptions(c?.id||"")}</select><button>查看这个位置</button></form>
 <section class="panel"><h3>收录到：${e(c?.name||"未分类")}</h3><form data-do="upload" class="stack">${hidden("card",c?.id||"")}
 <label>选择文件<input type="file" name="files" multiple required></label><div class="two"><label>素材来源<input name="source" placeholder="团队自制、授权出处或来源链接" required maxlength="700"></label><label>用途范围<select name="right">${rightsOpt("unknown")}</select></label></div>
 <small class="muted">试用版每次可选最多 10 份，单份不超过 20 MiB。预览不会替代原件。</small><button class="primary">收录为候选</button></form></section>
 ${files.length?`<section class="panel"><h3>${c?"候选与发布选材":"待归类候选"}</h3>
 ${c?`<form id="publication" data-do="publish" class="stack">${hidden("card",c.id)}<div class="two"><label>变体名称<input name="variant" maxlength="60" value="标准版" required></label><label>本版变更<input name="note" placeholder="例如：补齐侧视图" maxlength="1000"></label></div></form>`:""}
 ${files.map((f,i)=>fileItem(f,c,i)).join("")}${c?`<button class="primary" form="publication">发布选中的一组</button>`:""}</section>`:`<div class="empty">还没有候选。</div>`}`;
}
function detail(c){
 return `<section class="panel selected"><div class="heading"><div>${badge(c.kind)}<h2>${e(c.name)}</h2><p>${e(c.brief||"暂无说明")}</p></div>${link("inbox",c.id,"候选与补件 →")}</div>
 <details><summary>编辑资料卡</summary><form data-do="card" class="stack">${hidden("id",c.id)}<label>名称${input("name",c.name,"required maxlength=120")}</label><label>类型<select name="kind">${types(c.kind)}</select></label><label>用途和验收点<textarea name="brief" maxlength="1600">${e(c.brief)}</textarea></label><button>保存资料</button></form></details>
 <h3>版本记录</h3>${versions(c).map(v=>`<article class="version"><div class="row"><strong>${e(v.variant)} · v${v.seq}</strong>${badge(statusNames[v.status],v.status==="published")}<span class="muted">${e(v.created.slice(0,10))}</span></div>
 <p>${e(v.note)}</p><div class="media-grid">${v.parts.map(i=>{const f=find("files",i.file);if(!f)return "";return `<div class="media-item">${pic(v.status==="revoked"?null:f)}${badge(i.role)}<strong>${e(f.name)}</strong><p>${e(i.note)}</p>${taken(f)}</div>`;}).join("")}</div>
 ${v.status!=="revoked"?`<details><summary>停用或撤权</summary><form data-do="status" class="row">${hidden("id",v.id)}<input name="reason" placeholder="撤权必须说明原因" maxlength="220">${v.status==="published"?`<button name="status" value="retired">停用</button>`:""}<button class="danger" name="status" value="revoked">撤权</button></form><p class="muted">停用不改历史。撤权后不再提供原件，已经下载的副本无法召回。</p></details>`:""}</article>`).join("")||"<p>先到收件箱上交和整理候选。</p>"}</section>`;
}
function cardsView(c,lib){
 const cards=state.cards.filter(x=>!lib||versions(x).some(v=>v.status==="published"));
 return `<section class="heading"><div><h2>${lib?"正式资产库":"资产缺项与发布"}</h2><p>${lib?"从这里选择可用于制作的版本。":"先列需求，再收候选与确认参考。"} </p></div>${lib?link("needs","","＋ 新建资产卡"):""}</section>
 <div class="row filter"><input data-search type="search" placeholder="搜索名称或制作要求" aria-label="搜索资产"><select data-kind aria-label="类型">${options([["","所有类型"],...typeNames.map(k=>[k,k])],"")}</select></div>
 ${c?detail(c):""}
 <div class="grid" data-cards>${cards.map(x=>{const known=versions(x).some(v=>v.status==="published");const pending=state.files.some(f=>f.card===x.id);return `<a class="tile" href="${e(idLink(tab,x.id))}" data-text="${e(x.name+" "+x.brief)}" data-type="${e(x.kind)}">${pic(paletteCard(x),x.name)}<div class="tile-body">${badge(x.kind)} ${badge(known?"可用":pending?"有候选":"缺素材",known)}<h3>${e(x.name)}</h3><p>${state.uses.filter(u=>u.active&&find("versions",u.version)?.card===x.id).length} 条当前引用</p></div></a>`;}).join("")||'<div class="empty">这里还没有资产。</div>'}</div>
 ${lib?"":`<section class="panel"><h2>新建资产卡</h2><form data-do="card" class="stack"><label>名称<input name="name" required maxlength="120" placeholder="例如：S14 暖白灯串"></label><label>类型<select name="kind">${types("产品")}</select></label><label>用途和验收点<textarea name="brief" maxlength="1600"></textarea></label><button class="primary">建立空卡</button></form></section>`}`;
}
function usesView(){
 const opts=state.versions.filter(v=>v.status==="published").flatMap(v=>v.parts.filter(p=>p.role!=="封面"&&!locked(find("files",p.file))).map(p=>[v.id+":"+p.file,(find("cards",v.card)?.name||"")+" · "+v.variant+" v"+v.seq+" · "+(find("files",p.file)?.name||"")]));
 return `<section class="heading"><div><h2>镜头引用</h2><p>按镜头锁定版本和实际交付的文件。发布新版不会自动替换旧引用。</p></div></section>
 <details class="panel" ${!state.shots.length?"open":""}><summary>＋ 添加场次或镜头</summary><form data-do="shot" class="row"><input name="code" placeholder="镜头编号，例如 07" required maxlength="30"><input name="title" placeholder="镜头说明" required maxlength="120"><button class="primary">建立</button></form></details>
 ${state.shots.map(sh=>{const uses=state.uses.filter(u=>u.shot===sh.id).sort((a,b)=>b.active-a.active||a.index-b.index);return `<section class="panel"><div class="heading"><div>${badge(sh.code)}<h3>${e(sh.title)}</h3></div><form data-do="export">${hidden("shot",sh.id)}<button>导出引用包</button></form></div>
 <div class="row"><strong>需要：</strong>${sh.needs.map(id=>{const c=find("cards",id);return c?`<a href="${e(idLink("needs",id))}">${badge(c.name+(versions(c).some(v=>v.status==="published")?"":"（缺）"))}</a>`:"";}).join("")||'<span class="muted">还没有标记缺项</span>'}</div>
 <form data-do="need" class="row">${hidden("shot",sh.id)}<select name="card" aria-label="镜头所需资产" required>${options([["","选择需要的资产"],...state.cards.map(x=>[x.id,x.name])],"")}</select><button>标记需要</button></form>
 ${opts.length?`<form data-do="use" class="stack">${hidden("shot",sh.id)}<div class="two"><label>引用具体文件<select name="selection" required>${options([["","请选择版本和文件"],...opts],"")}</select></label><label>用途关系<select name="previous">${options([["","新增一条引用"],...uses.filter(u=>u.active).map(u=>[u.id,"替换 "+(find("files",u.file)?.name||"")])],"")}</select></label></div><label>本次只借什么<input name="note" maxlength="800" placeholder="例如：只借灯座凹槽，不借颜色"></label><button class="primary">保存引用</button></form>`:""}
 <div class="references">${uses.map(u=>{const v=find("versions",u.version),f=find("files",u.file),c=v&&find("cards",v.card);return `<div class="reference"><strong>${e(c?.name)} · ${e(v?.variant)} v${v?.seq||""}</strong> ${badge(u.active?"当前":"历史",u.active)} ${v?.status!=="published"?badge(statusNames[v?.status]):""}<p>${e(f?.name)}${u.note?"："+e(u.note):""}</p></div>`;}).join("")||'<p class="muted">还没有引用。</p>'}</div></section>`;}).join("")}`;
}
function render(){
 const p=find("projects",project);
 if(!p){host.innerHTML=errBox()+home();return;}
 const c=find("cards",card),count=state.cards.filter(c=>versions(c).some(v=>v.status==="published")).length;
 const header=`<a class="back" href="/">← 我的项目</a><section class="hero"><div><small class="eyebrow">PRODUCTION WORKSPACE</small><h1>${e(p.name)}</h1><p>${e(p.description)}</p></div><div class="metrics"><div><strong>${count}</strong><small>已发布卡</small></div><div><strong>${state.files.filter(f=>!f.card).length}</strong><small>未分类</small></div><div><strong>${state.shots.length}</strong><small>场次／镜头</small></div></div></section>
 <nav class="tabs" aria-label="项目栏目">${Object.entries(tabs).map(([k,v])=>`<a class="${tab===k?"active":""}" href="${e(idLink(k))}">${v}</a>`).join("")}</nav>`;
 let area;
 if(tab==="inbox")area=inbox(c);
 else if(tab==="uses")area=usesView();
 else if(tab==="team")area=`<section class="panel"><h2>操作记录</h2><p>这个在线试用只对站点所有者开放。成员账号与多人协作请在自托管版验收，线上暂不邀请成员。</p>${state.events.slice(-60).reverse().map(a=>`<div class="audit"><strong>${e(a.kind)}</strong><span>${e(a.detail)}</span><time>${e(a.time.slice(0,16).replace("T"," "))} UTC</time></div>`).join("")}</section>`;
 else area=cardsView(c,tab!=="needs");
 host.innerHTML=errBox()+header+area;
}
function messages(msg,fail=false){
 const n=host.querySelector("[role=status],[role=alert]");if(n)n.remove();
 const box=document.createElement("div");box.className="toast"+(fail?" error":"");box.setAttribute("role",fail?"alert":"status");box.textContent=msg;host.prepend(box);if(fail)box.scrollIntoView({block:"nearest"});
}
async function thumb(file){
 if(!/^image\/(png|jpeg|webp|gif|bmp)$/.test(file.type)||file.size>8*1024*1024)return null;
 try{
   const h=new DataView(await file.slice(0,32).arrayBuffer());
   if (file.type==="image/png" && h.byteLength>=24 && h.getUint32(16)*h.getUint32(20)>24000000)return null;
   const bitmap=await createImageBitmap(file);
   try{
    if(bitmap.width*bitmap.height>24000000)return null;
    const k=Math.min(1,512/Math.max(bitmap.width,bitmap.height)), canvas=document.createElement("canvas");
    canvas.width=Math.max(1,Math.round(bitmap.width*k));canvas.height=Math.max(1,Math.round(bitmap.height*k));
    canvas.getContext("2d").drawImage(bitmap,0,0,canvas.width,canvas.height);
    return await new Promise(r=>canvas.toBlob(r,"image/webp",.75));
   }finally{bitmap.close();}
 }catch{return null;}
}
function data(f,button){const d=new FormData(f);if(button?.name)d.append(button.name,button.value);return d;}
host.addEventListener("submit",async event=>{
 const f=event.target;if(!(f instanceof HTMLFormElement))return;
 const action=f.dataset.do,navigation=f.dataset.nav;if(!action&&!navigation)return;
 event.preventDefault();
 if(navigation){location.href=idLink(navigation,new FormData(f).get("card"));return;}
 if(busy)return;
 const d=data(f,event.submitter);busy=true; if(event.submitter)event.submitter.disabled=true;
 try{
  if(action==="status"&&d.get("status")==="revoked"&&!confirm("确认撤权？已下载的副本不能召回。"))return;
  if(action==="upload"){
    const selected=Array.from(f.elements.files.files);
    if(selected.length<1||selected.length>10)throw new Error("一次请选择 1–10 份文件。");
    if(selected.some(x=>x.size>20*1024*1024||x.size===0))throw new Error("单份文件最大 20 MiB，且不能为空。");
    let completed=0;
    for(const file of selected){
      messages(`正在收录 ${completed+1}/${selected.length} …`);
      const payload=new FormData();["card","source","right"].forEach(k=>payload.set(k,d.get(k)));payload.set("project",project);payload.set("file",file,file.name);
      const preview=await thumb(file);if(preview)payload.set("thumb",preview,"thumb.webp");
      try{await request("/api/upload",payload);completed++;}
      catch(x){throw new Error(`已收录 ${completed} 份；此后暂停。${x.message}`);}
    }
    notice="已收录 "+completed+" 份候选，尚未发布。";
  }else if(action==="export"){
    const r=await request("/api/export",{project,shot:d.get("shot")}),url=URL.createObjectURL(await r.blob()),a=document.createElement("a");
    a.href=url;a.download="片库-镜头引用包.zip";a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);notice="已准备镜头引用包。未授权的文件只保留清单。";
  }else{
   const payload={...Object.fromEntries(d),action,project,revision:state.revision};
   if(action==="publish"){
     payload.parts=d.getAll("selected").sort((a,b)=>Number(d.get("n_"+a))-Number(d.get("n_"+b)))
       .map(file=>({file,role:d.get("r_"+file),note:d.get("t_"+file)}));
   }
   if(action==="use")[payload.version,payload.file]=String(payload.selection).split(":");
   const response=await (await request("/api/change",payload)).json();
   if(response.project){location.href="?"+new URLSearchParams({p:response.project,tab:action==="demo"?"uses":"needs"});return;}
   if(response.card){location.href=idLink("needs",response.card);return;}
   if(action==="publish"){location.href=idLink("library",card);return;}
   notice="已保存。";
  }
  error="";await load();render();window.scrollTo(0,0);
 }catch(ex){messages(ex.message,true);}
 finally{busy=false;if(event.submitter)event.submitter.disabled=false;}
});
const filter=()=>{
 const q=(host.querySelector("[data-search]")?.value||"").toLowerCase(), t=host.querySelector("[data-kind]")?.value||"";
 host.querySelectorAll("[data-text]").forEach(x=>x.hidden=!(x.dataset.text.toLowerCase().includes(q)&&(!t||x.dataset.type===t)));
};
host.addEventListener("input",x=>{if(x.target.matches("[data-search]"))filter();});
host.addEventListener("change",x=>{if(x.target.matches("[data-kind]"))filter();});
host.addEventListener("error",x=>{if(x.target instanceof HTMLImageElement)x.target.hidden=true;},true);
load().then(render).catch(x=>{error=x.message;render();});
