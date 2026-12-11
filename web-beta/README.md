# 片库网页试用版

这个目录是独立的浏览器试用实现，需 Cloudflare Worker、D1（`DB`）和私有 R2（`MEDIA`）。**不要把这版 Worker 直接公开：它依赖部署平台在整个站点和 API 入口外层做访问控制，只适用于个人私有试用。** 团队账号及项目级协作权限请使用仓库根目录的 Python 自托管版。

- 源码无需安装 npm 依赖，可用 Node.js 22+ 构建。先创建 `web-beta/.openai/hosting.json`，配置你的私有部署项目 ID 及绑定（D1 名为 DB，R2 名为 MEDIA），再执行 `npm run build` 和 `npm test`。构建入口在 `dist/server/index.js`。
- 在 D1 上按顺序应用 `drizzle/` 的迁移。站点与数据之间的绑定、站点账号与密钥、素材、备份和环境配置不属于代码仓库。
- 文件单个最多 20 MiB，镜头 ZIP 最多 32 MiB，适合小项目验收；示例图为程序合成。别用此试用版存放唯一一份生产资料。
