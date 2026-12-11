document.querySelectorAll(".art img").forEach((img)=>{
  const bad=()=>{img.hidden=true;};
  img.addEventListener("error",bad,{once:true});
  if(img.complete&&!img.naturalWidth) bad();
});
document.querySelectorAll("button[name=state][value=revoked]").forEach(button=>{
  button.addEventListener("click",event=>{
    if(!window.confirm("撤权后这批文件不可再使用或下载。确定继续？")) event.preventDefault();
  });
});
