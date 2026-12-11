import assert from "node:assert/strict";
import fs from "node:fs";
const mod="data:text/javascript;base64,"+fs.readFileSync("dist/server/index.js").toString("base64");
const {default:worker}=await import(mod);
let db=null;
const D1={prepare(sql){let args;return {bind(...a){args=a;return this},async first(){return db},async run(){
 if(sql.startsWith("INSERT")){db??={revision:0,payload:args[0]};return {meta:{changes:1}};}
 if(db.revision!==args[1])return {meta:{changes:0}};
 db={revision:db.revision+1,payload:args[0]};return {meta:{changes:1}};
}}}};
const objects=new Map();
const env={DB:D1,MEDIA:{async put(k,v){objects.set(k,new Blob([v]));},async delete(ks){for(const k of [].concat(ks))objects.delete(k);},
 async get(k){const blob=objects.get(k);return blob&&{body:blob.stream(),arrayBuffer:()=>blob.arrayBuffer()};}}};
const api=async (p,d,want=200)=>{
 const multipart=d instanceof FormData;
 const res=await worker.fetch(new Request("https://private.example"+p,{method:d?"POST":"GET",...(d&&{headers:{"X-Reel-Request":"1",...(multipart?{}:{"Content-Type":"application/json"})},body:multipart?d:JSON.stringify(d)})}),env);
 if(res.status!==want)assert.fail(p+" received "+res.status+" "+await res.text());return res;
};
const get=async p=>(await api("/api/state"+(p?"?project="+p:""))).json();
const send=async (a,v=200)=>await (await api("/api/change",{revision:(await get()).revision,...a},v)).json();
assert.match(await (await api("/")).text(),/片库/);
assert.match(await (await api("/ui.js")).text(),/创建合成示例/);
const {project}=await send({action:"demo"});
let s=await get(project);
assert.equal(s.versions.length,2);assert.equal(s.uses.length,3);assert.equal(s.files[0].name,s.files[1].name);assert.notEqual(s.files[0].hash,s.files[1].hash);
const old=s.shots.find(x=>x.code==="07");
const pack=async shot=>Buffer.from(await (await api("/api/export",{project,shot})).arrayBuffer());
const archive=await pack(old.id);
fs.writeFileSync("/tmp/reel-web-smoke.zip",archive);
assert.match(archive.toString("utf8"),/"version": 1/);
assert.doesNotMatch(archive.toString("utf8"),/"version": 2/);
await send({action:"status",project,id:s.versions[0].id,status:"revoked",reason:"测试撤权"});
await api("/api/file/"+s.files[0].id+"/download",null,403);
const revoked=await pack(old.id);
assert.match(revoked.toString("utf8"),/撤权，仅保留历史/);
assert.doesNotMatch(revoked.toString("utf8"),/media\//);
const {project:p2}=await send({action:"project",name:"第二个项目"});
const {card}=await send({action:"card",project:p2,name:"自制资产",kind:"产品"});
const f=new FormData();f.set("project",p2);f.set("card",card);f.set("source","自制");f.set("right","unknown");
f.set("file",new Blob([Uint8Array.of(1,2)],{type:"image/png"}),"test.png");
const {file}=await (await api("/api/upload",f)).json();
await send({action:"publish",project:p2,card,variant:"标准",parts:[{file,role:"正式参考"}]},400);
await send({action:"file",project:p2,id:file,card,source:"自制",right:"export"});
await send({action:"publish",project:p2,card,variant:"标准",parts:[{file,role:"正式参考"}]});
await send({action:"use",project:p2,shot:old.id,version:s.versions[1].id,file:s.files[1].id},404);
const rejected=await worker.fetch(new Request("https://private.example/api/change",{method:"POST",body:"{}"}),env);
assert.equal(rejected.status,403);
console.log("Private-site core checks passed: upload, rights, publish, cross-project lookup, old ZIP, revocation.");
