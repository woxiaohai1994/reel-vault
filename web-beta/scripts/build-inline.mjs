import {readFileSync as read,writeFileSync as write} from "node:fs";
const css=read("web/base.css","utf8"), ui=read("web/app.js","utf8");
const samples=JSON.parse(read("web/samples.json","utf8"));
const assets=`const UI=${JSON.stringify(ui)};\nconst CSS=${JSON.stringify(css)};\nconst SAMPLES=${JSON.stringify(samples)};\n`;
write("dist/server/index.js",assets+read("worker/index.js","utf8").replace(/^import .*?\n/,""));
