"""Integration checks using real SQLite, real images and actual view/POST handlers."""
import tempfile, os, unittest, re, zipfile, io, json
from pathlib import Path
data = tempfile.TemporaryDirectory()
os.environ["VAULT_DATA"]=data.name
from app import app, db
from PIL import Image

def png(color):
    image=Image.new("RGB",(16,16),color)
    b=io.BytesIO(); image.save(b,"PNG"); return b.getvalue()

class ProductionFlow(unittest.TestCase):
    def post(self,c,path,fields,status=302):
        with c.session_transaction() as s:
            fields={**fields,"csrf":s["csrf"]}
        r=c.post(path,data=fields)
        if r.status_code!=status:
            self.fail(f"{path}: expected {status}, got {r.status_code}: {r.data.decode(errors='ignore')[-1100:]}")
        return r
    def client(self):
        c=app.test_client()
        self.assertEqual(c.get("/").status_code,200)
        return c
    def sql(self,q,*args):
        with app.app_context():
            return [dict(row) for row in db().execute(q,args)]
    def check_page(self,c,url,word):
        r=c.get(url)
        self.assertEqual(r.status_code,200)
        self.assertIn(word,r.get_data(as_text=True))
        return r
    def test_publication_and_export(self):
        owner=self.client()
        self.post(owner,"/",{"name":"producer","password":"producer123!"})
        self.post(owner,"/projects",{"name":"灯串安装短片","description":"资产验收"})
        self.check_page(owner,"/p/1?tab=needs","建立空卡")
        self.post(owner,"/p/1/card",{"name":"S14 灯串","kind":"产品","brief":"从白模借灯座结构"})
        self.post(owner,"/p/1/member",{"name":"director","password":"director123!","role":"member"})
        director=self.client()
        self.post(director,"/",{"name":"director","password":"director123!"})
        self.check_page(director,"/p/1?tab=needs&card=1","S14 灯串")
        first=png("blue"); second=png("red"); night=png("black")
        self.post(director,"/p/1/upload",{"card":"1","source":"测试样例","rights":"unknown","files":[(io.BytesIO(first),"灯座.png"),(io.BytesIO(night),"夜景.png")]})
        self.check_page(owner,"/p/1?tab=inbox&card=1","灯座.png")
        with owner.get("/p/1/f/1/thumb") as response:
            self.assertEqual(response.mimetype,"image/webp")
        def publication(file_ids, notes):
            out={"variant":"暖白","note":"正式资产检查"}
            out["selected"]=[str(x) for x in file_ids]
            for i,n in zip(file_ids,notes):
                out.update({f"role_{i}":"正式参考" if i!=2 else "补充参考",f"note_{i}":n,f"order_{i}":str(file_ids.index(i)+1)})
            return out
        v1=publication([1,2],["只借轮廓","只借暖色氛围"])
        self.post(owner,"/p/1/card/1/publish",v1,400)
        for i in (1,2):
            self.post(owner,f"/p/1/file/{i}/rights",{"source":"项目自制","rights":"export"})
        self.post(director,"/p/1/card/1/publish",v1,403)
        self.post(owner,"/p/1/card/1/publish",v1)
        self.check_page(director,"/p/1?tab=library&card=1","暖白")
        self.post(director,"/p/1/shot",{"code":"07","title":"产品近景"})
        self.post(director,"/p/1/use",{"shot":"1","selection":"1:1","note":"只用凹槽"})
        self.post(director,"/p/1/use",{"shot":"1","selection":"1:2","note":"保留原构图"})
        self.post(owner,"/p/1/upload",{"card":"1","source":"测试样例二","rights":"export","files":(io.BytesIO(second),"灯座.png")})
        self.post(owner,"/p/1/card/1/publish",publication([3],["第二版光色"]))
        self.post(director,"/p/1/shot",{"code":"08","title":"新版细节"})
        self.post(director,"/p/1/use",{"shot":"2","selection":"2:3","note":"用新版"})
        def export(sid):
            r=self.post(director,f"/p/1/shot/{sid}/export",{},200)
            try: return zipfile.ZipFile(io.BytesIO(r.data))
            finally: r.close()
        self.check_page(director,"/p/1?tab=uses","产品近景")
        def check_old():
            with export(1) as z:
                manifest=json.loads(z.read("manifest.json"))["references"]
                self.assertEqual([r["version"] for r in manifest],[1,1])
                self.assertEqual([r["reference_note"] for r in manifest],["只借轮廓","只借暖色氛围"])
                self.assertEqual([r["role"] for r in manifest],["正式参考","补充参考"])
                self.assertEqual(z.read("media/"+manifest[0]["file"]),first)
                self.assertEqual(z.read("media/"+manifest[1]["file"]),night)
        check_old()
        with export(2) as z:
            m=json.loads(z.read("manifest.json"))["references"][0]
            self.assertEqual(m["version"],2)
            self.assertEqual(z.read("media/"+m["file"]),second)
        self.post(owner,"/p/1/v/1/state",{"state":"retired","reason":""})
        check_old()
        self.post(director,"/p/1/use",{"shot":"2","selection":"1:1","note":"不可再使用"},400)
        self.post(owner,"/p/1/v/1/state",{"state":"revoked","reason":"项目撤回这两份旧参考"})
        self.assertEqual(director.get("/p/1/f/1/thumb").status_code,403)
        self.assertEqual(director.get("/p/1/f/1/download").status_code,403)
        with export(1) as z:
            self.assertEqual(z.namelist(),["manifest.json"])
            self.assertEqual(len(json.loads(z.read("manifest.json"))["references"]),2)
        self.post(director,"/projects",{"name":"另一个项目","description":""})
        self.assertEqual(owner.get("/p/2").status_code,404)
        self.assertEqual(director.get("/p/2/f/3/thumb").status_code,404)
        self.post(owner,"/p/1/card/1/edit",{"name":"S14 灯串","kind":"产品","brief":"管理员编辑","revision":"0"})
        self.post(owner,"/p/1/card/1/edit",{"name":"S14 灯串","kind":"产品","brief":"不能覆盖新版","revision":"0"},409)
        self.assertEqual(director.post("/p/1/shot",data={"code":"09","title":"缺 CSRF"}).status_code,400)
        self.post(owner,"/p/1/member/remove",{"user":"2"})
        self.assertEqual(director.get("/p/1/f/3/thumb").status_code,404)
        self.assertEqual(len(self.sql("SELECT * FROM uses")),3)
        self.assertEqual(len(self.sql("SELECT * FROM exports")),4)
        self.check_page(owner,"/p/1?tab=team","移除项目成员")

if __name__=="__main__":
    unittest.main(verbosity=2)
