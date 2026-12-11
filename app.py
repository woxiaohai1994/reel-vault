"""Reel Vault: self-hosted production assets. No generation or remote integrations."""
import hashlib
import io
import json
import os
import secrets
import sqlite3
import tempfile
import threading
import warnings
import zipfile
from datetime import timedelta
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, render_template, request, send_file, session, url_for
from PIL import Image, ImageOps
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(os.environ.get("VAULT_DATA", Path(__file__).resolve().parent / "vault-data")).resolve()
BLOBS = ROOT / "files"
for directory in (ROOT, BLOBS):
    directory.mkdir(parents=True, exist_ok=True)
SECRET = ROOT / "session.key"
try:
    with SECRET.open("x") as f:
        f.write(secrets.token_hex(48))
    os.chmod(SECRET, 0o600)
except FileExistsError:
    pass
app = Flask(__name__)
app.config.update(SECRET_KEY=SECRET.read_text().strip(), MAX_CONTENT_LENGTH=256*1024**2,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.getenv("VAULT_HTTPS") == "1",
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=12))
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, pw TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS members(project INTEGER REFERENCES projects,user INTEGER REFERENCES users,role TEXT,PRIMARY KEY(project,user));
CREATE TABLE IF NOT EXISTS cards(id INTEGER PRIMARY KEY,project INTEGER REFERENCES projects,name TEXT,kind TEXT,brief TEXT,owner INTEGER REFERENCES users,revision INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY,project INTEGER REFERENCES projects,owner INTEGER REFERENCES users,card INTEGER REFERENCES cards,name TEXT,hash TEXT,bytes INTEGER,source TEXT,rights TEXT,kind TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS versions(id INTEGER PRIMARY KEY,card INTEGER REFERENCES cards,variant TEXT,seq INTEGER,note TEXT,state TEXT,publisher INTEGER REFERENCES users,created TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(card,variant,seq));
CREATE TABLE IF NOT EXISTS media(version INTEGER REFERENCES versions,file INTEGER REFERENCES files,position INTEGER,role TEXT,note TEXT,PRIMARY KEY(version,file));
CREATE TABLE IF NOT EXISTS shots(id INTEGER PRIMARY KEY,project INTEGER REFERENCES projects,code TEXT,title TEXT, UNIQUE(project,code));
CREATE TABLE IF NOT EXISTS needs(shot INTEGER REFERENCES shots,card INTEGER REFERENCES cards,PRIMARY KEY(shot,card));
CREATE TABLE IF NOT EXISTS uses(id INTEGER PRIMARY KEY,shot INTEGER REFERENCES shots,version INTEGER REFERENCES versions,file INTEGER REFERENCES files,note TEXT,position INTEGER NOT NULL,active INTEGER NOT NULL DEFAULT 1,actor INTEGER REFERENCES users,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS exports(id INTEGER PRIMARY KEY,shot INTEGER REFERENCES shots,actor INTEGER REFERENCES users,manifest TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,project INTEGER REFERENCES projects,actor INTEGER REFERENCES users,event TEXT,detail TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS cards_project ON cards(project);
CREATE INDEX IF NOT EXISTS files_project_card ON files(project,card);
CREATE INDEX IF NOT EXISTS media_file ON media(file);
CREATE INDEX IF NOT EXISTS uses_shot ON uses(shot);
"""
TYPES = ("角色", "场景", "产品", "道具", "动作", "其他")
RIGHTS = {"unknown":"待确认","internal":"仅项目内参考","export":"可用于项目及导出"}
ALLOWED = {".png",".jpg",".jpeg",".webp",".gif",".tif",".tiff",".bmp",".psd",".psb",".mp4",".mov",".webm",".mp3",".wav",".m4a",".pdf",".txt"}
RASTER = {".png",".jpg",".jpeg",".webp",".gif",".tif",".tiff",".bmp"}
Image.MAX_IMAGE_PIXELS = 24_000_000
warnings.simplefilter("error",Image.DecompressionBombWarning)
THUMB_LOCK = threading.Lock()
THUMB_LIMIT = 256 * 1024**2

def db():
    if "db" not in g:
        g.db=sqlite3.connect(ROOT/"vault.sqlite",timeout=15)
        g.db.row_factory=sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

with app.app_context():
    db().execute("PRAGMA journal_mode=WAL")
    db().executescript(SCHEMA)
    if "position" not in {r[1] for r in db().execute("PRAGMA table_info(uses)")}:
        db().execute("ALTER TABLE uses ADD COLUMN position INTEGER NOT NULL DEFAULT 0")
        db().execute("UPDATE uses SET position=id")
        db().commit()
    db().close()

@app.teardown_appcontext
def close(_fault):
    c=g.pop("db",None)
    if c is not None: c.close()

def allq(q,*v): return db().execute(q,v).fetchall()
def one(q,*v): return db().execute(q,v).fetchone()
def val(q,*v): return one(q,*v)[0]
def run(q,*v): return db().execute(q,v)
def field(key,n=200,req=True):
    v=request.form.get(key,"").strip()
    if (req and not v) or len(v)>n: abort(400,"输入为空或太长，请检查后重试。")
    return v
def num(key, optional=False):
    s=request.form.get(key,"")
    if optional and not s: return None
    try: return int(s)
    except (ValueError,TypeError): abort(400,"请选择有效条目。")
def csrf():
    return session.setdefault("csrf",secrets.token_urlsafe(32))

@app.before_request
def guard():
    g.user=one("SELECT id,name FROM users WHERE id=?",session.get("uid",0))
    if request.method=="POST" and not secrets.compare_digest(csrf(),request.form.get("csrf","") or request.headers.get("X-CSRF","")):
        abort(400,"页面已过期，请刷新后重试。")

@app.after_request
def headers(res):
    if not request.path.startswith("/static/"):
        res.headers["Cache-Control"]="private, no-store"
    res.headers["X-Content-Type-Options"]="nosniff"
    res.headers["Referrer-Policy"]="same-origin"
    res.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    return res

@app.context_processor
def globals_ui(): return dict(csrf=csrf,TYPES=TYPES,RIGHTS=RIGHTS)

def access(pid, role=None):
    if not g.user: abort(401,"请先登录。")
    p=one("SELECT p.*,m.role FROM projects p JOIN members m ON p.id=m.project WHERE p.id=? AND m.user=?",pid,g.user["id"])
    if not p: abort(404,"没有这个项目，或你没有访问权限。")
    if role=="manage" and p["role"] not in ("owner","reviewer"): abort(403)
    if role=="owner" and p["role"]!="owner": abort(403)
    return p

def card_in(pid,cid):
    return one("SELECT * FROM cards WHERE id=? AND project=?",cid,pid) or abort(404)
def shot_in(pid,sid):
    return one("SELECT * FROM shots WHERE id=? AND project=?",sid,pid) or abort(404)
def version_in(pid,vid):
    return one("SELECT v.*,c.project,c.name AS card_name FROM versions v JOIN cards c ON c.id=v.card WHERE c.project=? AND v.id=?",pid,vid) or abort(404)
def review(p): return p["role"] in ("owner","reviewer")
def note(pid,event,detail):
    run("INSERT INTO audit(project,actor,event,detail) VALUES(?,?,?,?)",pid,g.user["id"],event,detail)
def jump(pid,tab="library",cid=None):
    return redirect(url_for("workspace",pid=pid,tab=tab,card=cid))
def only_file(p,fid):
    f=one("SELECT * FROM files WHERE id=? AND project=?",fid,p["id"])
    if not f: abort(404)
    usable=one("SELECT 1 FROM media m JOIN versions v ON v.id=m.version WHERE m.file=? AND v.state IN ('published','retired')",fid)
    rights_revoked=one("SELECT 1 FROM media m JOIN versions v ON v.id=m.version JOIN files same ON same.id=m.file WHERE same.hash=? AND same.project=? AND v.state='revoked'",f["hash"],p["id"])
    if rights_revoked: abort(403,"这份文件已撤销使用权限。")
    if f["owner"]!=g.user["id"] and not review(p) and not usable: abort(404)
    return f
def shot_name(row): return f'{row["code"]} · {row["title"]}'
@app.errorhandler(400)
@app.errorhandler(401)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(409)
@app.errorhandler(413)
def error(e):
    return render_template("error.html",error=e),e.code

@app.get("/_launcher_health")
def launcher_health():
    instance = hashlib.sha256(os.fsencode(ROOT)).hexdigest()[:24]
    return f"reel-vault-v1:{instance}", 200, {"Content-Type": "text/plain; charset=utf-8"}

@app.route("/",methods=["GET","POST"])
def home():
    empty=not val("SELECT count(*) FROM users")
    if request.method=="POST":
        name=field("name",60)
        pw=field("password",200)
        if empty:
            if len(pw)<10: abort(400,"密码至少 10 个字符。")
            run("BEGIN IMMEDIATE")
            if val("SELECT count(*) FROM users"): abort(409,"系统已经初始化，请重新登录。")
            uid=run("INSERT INTO users(name,pw) VALUES(?,?)",name,generate_password_hash(pw)).lastrowid
            db().commit()
        else:
            u=one("SELECT * FROM users WHERE name=?",name)
            if not u or not check_password_hash(u["pw"],pw): abort(401,"账号或密码不正确。")
            uid=u["id"]
        session.clear()
        session["uid"]=uid
        csrf()
        session.permanent=True
        return redirect(url_for("home"))
    ps=allq("SELECT p.*,m.role FROM projects p JOIN members m ON p.id=m.project WHERE m.user=? ORDER BY p.id DESC",g.user["id"]) if g.user else []
    return render_template("home.html",empty=empty,projects=ps)

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.post("/account/password")
def password():
    if not g.user: abort(401)
    p=field("new",200)
    if len(p)<10: abort(400,"新密码至少 10 个字符。")
    if not check_password_hash(val("SELECT pw FROM users WHERE id=?",g.user["id"]),field("old",200)):
        abort(403,"旧密码不正确。")
    run("UPDATE users SET pw=? WHERE id=?",generate_password_hash(p),g.user["id"])
    db().commit(); flash("密码已更新。")
    return redirect(url_for("home"))

@app.post("/projects")
def project():
    if not g.user: abort(401)
    pid=run("INSERT INTO projects(name,description) VALUES(?,?)",field("name",100),field("description",2000,False)).lastrowid
    run("INSERT INTO members VALUES(?,?,?)",pid,g.user["id"],"owner")
    note(pid,"建立项目","独立资产库"); db().commit()
    return jump(pid,"needs")

@app.get("/p/<int:pid>")
def workspace(pid):
    p=access(pid)
    tab=request.args.get("tab","library")
    if tab not in {"library","inbox","needs","uses","team"}: abort(404)
    if tab=="team" and not review(p): abort(403)
    term=request.args.get("q","").strip()[:100]
    kind=request.args.get("kind","")
    cards=allq("""SELECT c.*,u.name AS owner_name,
      (SELECT count(*) FROM versions v WHERE v.card=c.id AND v.state='published') AS ready,
      (SELECT count(*) FROM files f WHERE f.card=c.id) AS pending_count,
      (SELECT count(*) FROM uses x JOIN versions v ON v.id=x.version WHERE v.card=c.id AND x.active=1) AS used,
      (SELECT m.file FROM versions v JOIN media m ON m.version=v.id WHERE v.card=c.id AND v.state='published'
        AND m.role IN ('封面','正式参考','补充参考') AND NOT EXISTS
        (SELECT 1 FROM media rm JOIN versions rv ON rv.id=rm.version WHERE rm.file IN (SELECT b.id FROM files a JOIN files b ON b.hash=a.hash AND b.project=a.project WHERE a.id=m.file) AND rv.state='revoked')
        ORDER BY v.id DESC,CASE WHEN m.role='封面' THEN 0 ELSE 1 END,m.position LIMIT 1) AS cover
      FROM cards c LEFT JOIN users u ON u.id=c.owner WHERE c.project=? ORDER BY c.id DESC""",pid)
    chosen=request.args.get("card",type=int)
    card=card_in(pid,chosen) if chosen else None
    available=cards
    matched=[c for c in available if (not term or term.casefold() in (c["name"]+" "+c["brief"]).casefold()) and (not kind or c["kind"]==kind)]
    if tab=="library": matched=[c for c in matched if c["ready"]]
    pool=allq("SELECT f.*,u.name as author FROM files f JOIN users u ON f.owner=u.id WHERE f.project=? AND (? OR f.owner=?) ORDER BY f.id DESC",pid,int(review(p)),g.user["id"])
    files=[f for f in pool if (f["card"]==chosen if chosen else f["card"] is None)]
    shots=allq("SELECT * FROM shots WHERE project=? ORDER BY code",pid)
    needs=allq("SELECT n.*,c.name,EXISTS(SELECT 1 FROM versions v WHERE v.card=c.id AND v.state='published') AS ready FROM needs n JOIN cards c ON c.id=n.card WHERE c.project=?",pid)
    versions=allq("SELECT v.*,u.name AS publisher_name FROM versions v JOIN users u ON u.id=v.publisher WHERE v.card=? ORDER BY v.id DESC",chosen or 0)
    vm={v["id"]:allq("""SELECT m.*,f.name,f.rights, EXISTS(SELECT 1 FROM media rm JOIN versions rv ON rv.id=rm.version
        WHERE rm.file IN (SELECT b.id FROM files b WHERE b.hash=f.hash AND b.project=f.project) AND rv.state='revoked') AS locked FROM media m JOIN files f ON f.id=m.file WHERE m.version=? ORDER BY m.position""",v["id"]) for v in versions}
    usable=allq("""SELECT v.id, v.variant, v.seq, c.name AS card_name,m.file,f.name,m.role FROM versions v
      JOIN cards c ON c.id=v.card JOIN media m ON m.version=v.id JOIN files f ON f.id=m.file
      WHERE c.project=? AND v.state='published' AND m.role!='封面' AND NOT EXISTS
      (SELECT 1 FROM media rm JOIN versions rv ON rv.id=rm.version WHERE rm.file IN (SELECT b.id FROM files a JOIN files b ON b.hash=a.hash AND b.project=a.project WHERE a.id=m.file) AND rv.state='revoked')
      ORDER BY c.name,v.id DESC,m.position""",pid)
    uses=allq("""SELECT x.*,v.seq,v.variant,v.state,c.name AS card_name,f.name AS filename,f.rights,
      (SELECT max(next.seq) FROM versions next WHERE next.card=v.card AND next.variant=v.variant AND next.state='published') AS latest_seq FROM uses x JOIN shots s ON s.id=x.shot
      JOIN versions v ON v.id=x.version JOIN cards c ON c.id=v.card JOIN files f ON f.id=x.file WHERE s.project=? ORDER BY x.active DESC,x.position,x.id DESC""",pid)
    members=allq("SELECT u.name,m.role,u.id FROM members m JOIN users u ON u.id=m.user WHERE m.project=? ORDER BY m.role,u.name",pid)
    audit=allq("SELECT a.*,u.name FROM audit a JOIN users u ON u.id=a.actor WHERE project=? ORDER BY a.id DESC LIMIT 50",pid) if tab=="team" else []
    return render_template("project.html",p=p,tab=tab,can=review(p),cards=matched,all_cards=available,card=card,files=files,
       inbox_count=sum(1 for f in pool if f["card"] is None),total_ready=sum(bool(c["ready"]) for c in cards),
       term=term,kind=kind,shots=shots,needs=needs,versions=versions,vm=vm,usable=usable,uses=uses,members=members,audit=audit)

@app.post("/p/<int:pid>/member")
def member(pid):
    access(pid,"owner"); name=field("name",60); role=field("role",20); pw=field("password",200,False)
    if role not in ("reviewer","member"): abort(400)
    u=one("SELECT * FROM users WHERE name=?",name)
    if u: uid=u["id"]
    else:
        if len(pw)<10: abort(400,"新成员需要至少 10 个字符的初始密码。")
        uid=run("INSERT INTO users(name,pw) VALUES(?,?)",name,generate_password_hash(pw)).lastrowid
    already=one("SELECT role FROM members WHERE project=? AND user=?",pid,uid)
    if already and already["role"]=="owner": abort(400,"不能变更项目负责人的角色。")
    run("INSERT INTO members VALUES(?,?,?) ON CONFLICT(project,user) DO UPDATE SET role=excluded.role",pid,uid,role)
    note(pid,"设置成员角色",name); db().commit(); flash("成员权限已保存。")
    return jump(pid,"team")

@app.post("/p/<int:pid>/member/remove")
def remove_member(pid):
    access(pid,"owner"); uid=num("user")
    if uid==g.user["id"]: abort(400,"不能移除项目负责人。")
    if run("DELETE FROM members WHERE project=? AND user=? AND role!='owner'",pid,uid).rowcount!=1: abort(404)
    note(pid,"移除项目成员",str(uid)); db().commit()
    return jump(pid,"team")

@app.post("/p/<int:pid>/card")
def add_card(pid):
    access(pid); kind=field("kind",20)
    if kind not in TYPES: abort(400)
    cid=run("INSERT INTO cards(project,name,kind,brief,owner) VALUES(?,?,?,?,?)",pid,field("name",120),kind,field("brief",2400,False),g.user["id"]).lastrowid
    note(pid,"新建资产卡",str(cid)); db().commit()
    return jump(pid,"needs",cid)

@app.post("/p/<int:pid>/card/<int:cid>/edit")
def edit_card(pid,cid):
    p=access(pid); c=card_in(pid,cid)
    if not review(p) and c["owner"]!=g.user["id"]: abort(403)
    k=field("kind",20); owner=num("owner",True)
    if k not in TYPES: abort(400)
    if owner and (not review(p) or not one("SELECT 1 FROM members WHERE project=? AND user=?",pid,owner)): abort(403)
    if run("UPDATE cards SET name=?,kind=?,brief=?,owner=?,revision=revision+1 WHERE id=? AND revision=?",
      field("name",120),k,field("brief",2400,False),owner or c["owner"],cid,num("revision")).rowcount==0:
        abort(409,"有人已更新这张卡，请刷新对照后再改。")
    note(pid,"更新资产卡",str(cid)); db().commit(); flash("资料已更新。")
    return jump(pid,"needs",cid)

@app.post("/p/<int:pid>/upload")
def upload(pid):
    p=access(pid); cid=num("card",True)
    if cid: card_in(pid,cid)
    src=field("source",700); rights=field("rights",20); uploads=request.files.getlist("files")
    if rights not in RIGHTS or not 1<=len(uploads)<=20: abort(400,"每批选 1–20 份支持的文件。")
    pending=[]
    try:
        for u in uploads:
            name=(u.filename or "").replace("\\","/").split("/")[-1][:200]
            ext=Path(name).suffix.lower()
            if not name or ext not in ALLOWED: abort(400,"不支持的文件格式："+name)
            fd,tmp=tempfile.mkstemp(dir=ROOT)
            h=hashlib.sha256(); length=0
            pending.append([tmp,name,ext,h,length])
            with os.fdopen(fd,"wb") as f:
                for data in iter(lambda:u.stream.read(256*1024),b""):
                    length+=len(data); h.update(data); f.write(data)
            if not length: abort(400,"不能入库空文件。")
            pending[-1][-1]=length
        for tmp,name,ext,h,length in pending:
            digest=h.hexdigest()
            if not (BLOBS/digest).exists(): os.replace(tmp,BLOBS/digest)
            run("INSERT INTO files(project,owner,card,name,hash,bytes,source,rights,kind) VALUES(?,?,?,?,?,?,?,?,?)",
                pid,g.user["id"],cid,name,digest,length,src,rights,"image" if ext in RASTER else "file")
        note(pid,"收录候选",f"{len(pending)} 份"); db().commit()
    finally:
        for x in pending: Path(x[0]).unlink(missing_ok=True)
    flash(f"已收录 {len(pending)} 份候选，尚未发布。")
    return jump(pid,"inbox",cid)

@app.post("/p/<int:pid>/file/<int:fid>/assign")
def assign(pid,fid):
    p=access(pid); f=only_file(p,fid); cid=num("card",True)
    if not review(p) and f["owner"]!=g.user["id"]: abort(403)
    if cid: card_in(pid,cid)
    if one("SELECT 1 FROM media WHERE file=?",fid): abort(409,"已发布媒介不可挪动，请另建候选。")
    run("UPDATE files SET card=? WHERE id=?",cid,fid); note(pid,"调整候选归属",str(fid)); db().commit()
    return jump(pid,"inbox",cid)

@app.post("/p/<int:pid>/file/<int:fid>/rights")
def rights_change(pid,fid):
    p=access(pid,"manage"); f=only_file(p,fid); rights=field("rights",20)
    if rights not in RIGHTS: abort(400)
    if one("SELECT 1 FROM media WHERE file=?",fid): abort(409,"已发布参考不可直接改授权，使用撤权操作。")
    run("UPDATE files SET rights=?,source=? WHERE id=?",rights,field("source",700),fid)
    note(pid,"确认来源与用途范围",str(fid)); db().commit()
    return jump(pid,"inbox",f["card"])

@app.get("/p/<int:pid>/f/<int:fid>/thumb")
def thumb(pid,fid):
    p=access(pid); f=only_file(p,fid)
    if f["kind"]!="image": abort(404)
    dest=ROOT/"thumbs"
    dest.mkdir(exist_ok=True)
    out=dest/(f["hash"]+".webp")
    if not out.exists():
        with THUMB_LOCK:
            if not out.exists():
                try:
                    with Image.open(BLOBS/f["hash"]) as source:
                        if source.width*source.height>24_000_000: abort(404)
                        source.draft("RGB",(512,512))
                        source.thumbnail((512,512))
                        im=ImageOps.exif_transpose(source).convert("RGBA")
                        b=io.BytesIO(); im.save(b,"WEBP",quality=77); data=b.getvalue()
                        fd,tmp=tempfile.mkstemp(dir=dest)
                        with os.fdopen(fd,"wb") as fp: fp.write(data)
                        os.replace(tmp,out)
                    entries=[(x.stat(),x) for x in dest.glob("*.webp")]
                    total=sum(st.st_size for st,_ in entries)
                    if total>THUMB_LIMIT:
                        for st,x in sorted(entries,key=lambda pair:pair[0].st_mtime):
                            if x!=out: x.unlink(missing_ok=True); total-=st.st_size
                            if total<=THUMB_LIMIT: break
                except (OSError,ValueError,Image.DecompressionBombError,Image.DecompressionBombWarning): abort(404)
    return send_file(out,mimetype="image/webp",max_age=0)

@app.get("/p/<int:pid>/f/<int:fid>/download")
def download(pid,fid):
    p=access(pid); f=only_file(p,fid)
    if f["rights"]!="export": abort(403,"该文件未许可导出。")
    return send_file(BLOBS/f["hash"],as_attachment=True,mimetype="application/octet-stream",download_name=f["name"])

@app.post("/p/<int:pid>/card/<int:cid>/publish")
def publish(pid,cid):
    p=access(pid,"manage"); card_in(pid,cid); variant=field("variant",60); desc=field("note",1600,False)
    selected=request.form.getlist("selected",type=int)
    try:
        selected.sort(key=lambda x:(int(request.form.get(f"order_{x}","0")),x))
    except ValueError: abort(400,"顺序需要是整数。")
    if not selected or len(selected)>20 or len(set(selected))!=len(selected): abort(400,"请选择 1–20 份不同文件。")
    media=[]
    run("BEGIN IMMEDIATE")
    for fid in selected:
        f=only_file(p,fid); role=field(f"role_{fid}",20)
        if f["card"]!=cid or f["rights"]=="unknown" or role not in ("封面","正式参考","补充参考"): abort(400,"只能发布本卡中已确认来源与使用范围的候选。")
        media.append((fid,role,field(f"note_{fid}",400,False)))
    if not any(x[1]!="封面" for x in media): abort(400,"要有至少一份可用参考，不能只有封面。")
    seq=val("SELECT coalesce(max(seq),0)+1 FROM versions WHERE card=? AND variant=?",cid,variant)
    vid=run("INSERT INTO versions(card,variant,seq,note,state,publisher) VALUES(?,?,?,?,?,?)",cid,variant,seq,desc,"published",g.user["id"]).lastrowid
    db().executemany("INSERT INTO media VALUES(?,?,?,?,?)",[(vid,fid,i,role,n) for i,(fid,role,n) in enumerate(media)])
    note(pid,"发布版本",f"{variant} v{seq}"); db().commit(); flash(f"已发布 {variant} v{seq}，旧引用不变。")
    return jump(pid,"library",cid)

@app.post("/p/<int:pid>/v/<int:vid>/state")
def status(pid,vid):
    access(pid,"manage"); run("BEGIN IMMEDIATE"); v=version_in(pid,vid); state=field("state",20)
    if state not in ("retired","revoked") or v["state"]=="revoked" or (state=="retired" and v["state"]!="published"): abort(400)
    if state=="revoked" and field("reason",250,False)== "": abort(400,"撤权需要填写原因；引用记录会保留。")
    run("UPDATE versions SET state=? WHERE id=?",state,vid)
    note(pid,"撤销素材使用权限" if state=="revoked" else "停用版本",f"{v['card_name']} · {v['variant']} v{v['seq']} · {field('reason',250,False)}")
    db().commit(); return jump(pid,"needs",v["card"])

@app.post("/p/<int:pid>/shot")
def add_shot(pid):
    access(pid)
    try: run("INSERT INTO shots(project,code,title) VALUES(?,?,?)",pid,field("code",40),field("title",120))
    except sqlite3.IntegrityError: abort(409,"项目中已存在该场次／镜头编号。")
    db().commit(); return jump(pid,"uses")

@app.post("/p/<int:pid>/need")
def need(pid):
    access(pid); c=card_in(pid,num("card")); s=shot_in(pid,num("shot"))
    run("INSERT OR IGNORE INTO needs VALUES(?,?)",s["id"],c["id"]); db().commit()
    return jump(pid,"uses")

@app.post("/p/<int:pid>/use")
def bind(pid):
    p=access(pid); s=shot_in(pid,num("shot"))
    selection=field("selection",80).split(":")
    try: vid,fid=map(int,selection)
    except ValueError: abort(400)
    run("BEGIN IMMEDIATE")
    v=version_in(pid,vid); only_file(p,fid)
    m=one("SELECT role FROM media WHERE version=? AND file=?",vid,fid)
    if v["state"]!="published" or not m or m["role"]=="封面": abort(400,"这个版本或文件不可引用。")
    previous=num("previous",True)
    position=val("SELECT coalesce(max(position),0)+1 FROM uses WHERE shot=?",s["id"])
    if previous:
        prev=one("SELECT position FROM uses WHERE id=? AND shot=? AND active=1",previous,s["id"])
        if not prev: abort(409,"引用已更新。")
        position=prev["position"]
        if run("UPDATE uses SET active=0 WHERE id=? AND shot=? AND active=1",previous,s["id"]).rowcount!=1: abort(409,"引用已更新。")
    run("INSERT INTO uses(shot,version,file,note,position,actor) VALUES(?,?,?,?,?,?)",s["id"],vid,fid,field("note",800,False),position,g.user["id"])
    run("INSERT OR IGNORE INTO needs VALUES(?,?)",s["id"],v["card"])
    note(pid,"记录镜头引用",f"{s['code']} · {v['card_name']} v{v['seq']}"); db().commit()
    return jump(pid,"uses")

@app.post("/p/<int:pid>/shot/<int:sid>/export")
def export(pid,sid):
    p=access(pid); shot=shot_in(pid,sid)
    plan=allq("""SELECT x.file,x.note,v.id AS version_id,v.variant,v.seq,v.state,c.name AS asset,m.role,m.note AS ref_note
        FROM uses x JOIN versions v ON v.id=x.version JOIN cards c ON c.id=v.card
        JOIN media m ON m.file=x.file AND m.version=x.version WHERE x.shot=? AND x.active=1 ORDER BY x.position,x.id""",sid)
    rows=[]; allowed={}
    for a in plan:
        try: f=only_file(p,a["file"])
        except Exception as e:
            if getattr(e,"code",None) not in (403,404): raise
            f=None
        can=f and f["rights"]=="export" and a["state"]!="revoked"
        name=f"{f['id']}_{f['name']}" if can else None
        if can: allowed[name]=f
        rows.append(dict(asset=a["asset"],variant=a["variant"],version=a["seq"],role=a["role"],reference_note=a["ref_note"] if f else None,
                         shot_note=a["note"] if f else None,file=name,version_id=a["version_id"],sha256=f["hash"] if can else None,status="已包含" if can else "仅记录，未导出文件"))
    if sum(f["bytes"] for f in allowed.values())>512*1024**2: abort(413,"导出文件合计超过 512 MiB。请按需下载。")
    manifest=json.dumps({"shot":shot_name(shot),"references":rows},ensure_ascii=False,indent=2)
    archive=tempfile.TemporaryFile(dir=ROOT)
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_STORED) as z:
        z.writestr("manifest.json",manifest)
        for name,f in allowed.items(): z.write(BLOBS/f["hash"],"media/"+name)
    archive.seek(0)
    eid=run("INSERT INTO exports(shot,actor,manifest) VALUES(?,?,?)",sid,g.user["id"],manifest).lastrowid
    note(pid,"导出引用清单",f"{shot['code']} · #{eid}"); db().commit()
    return send_file(archive,as_attachment=True,mimetype="application/zip",download_name=f"shot-{sid}.zip")

if __name__=="__main__":
    from waitress import serve
    host=os.environ.get("VAULT_HOST","127.0.0.1"); port=int(os.environ.get("VAULT_PORT","8769"))
    print(f"片库 · http://{host}:{port}",flush=True)
    serve(app,host=host,port=port,threads=4,max_request_body_size=app.config["MAX_CONTENT_LENGTH"])
