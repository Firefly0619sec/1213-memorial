# 1213 纪念页

> 1937.12.13 — 今　南京大屠杀死难者国家公祭日

**线上：** https://nankingmassacre1213.firefly0619.xyz/
**许可：** 代码 [MIT](LICENSE) · 内容 [署名非商业](CONTENT-LICENSE.md)
**反馈：** [Issue / PR](https://github.com/Firefly0619sec/1213-memorial/issues) · feedback@firefly0619.xyz

---

## 这是什么

一个为南京大屠杀死难者国家公祭日制作的**静态纪念页面**。

它不做交互、不做账号、不收集数据，只做四件事：

1. **把时间摆正** —— 周年数、公祭日序数、北京时间、倒计时，每年自动推进
2. **把名字留住** —— 本年度离世者、在世幸存者、遇难者名单墙
3. **把帮助者记下** —— 国际友人、国内人士、当代人士、影像作品
4. **把来源交代清楚** —— 每个数字都能指回纪念馆、新华社、央视的原文

> 个人纪念页面，**非官方站点**。内容经人工核对，如与官方发布不一致，以官方为准。

---

## 页面上有什么

| 区块 | 内容 |
| --- | --- |
| 顶部 | 年份戳、周年数、公祭日序数、北京时间（服务端校时）、倒计时 |
| 主体 | 遇难同胞 300000 + 烛火 |
| 那一年冬天 | 1937-12-13 起六周的历史叙述 |
| 今天，我们记得 | 公祭日 / 仪式 / 默哀 / 在世人数 |
| 今年，他们离开了 | 本年度离世者：黑白肖像（外链纪念馆原文）+ 生卒 + 享年 |
| 仍在的 19 位 | 在世幸存者姓名 + 年龄（新华社口径）|
| 百人群像 | 新华社官方群像原图（在世彩色、已故黑白）|
| 遇难者名单墙 | 3,000 → 10,665 个名字的来历，以及"三十多万人没有留下名字" |
| 鸣谢 | 5 组 23 条：国际友人 8 / 国内人士 3 / 当代人士 6 / 影像作品 5 / 相关题材 2 |
| 页脚 | 反馈邮箱、GitHub、AI 披露 |

---

## 内容原则

这些原则写在 [docs/数据来源与核对.md](docs/数据来源与核对.md) 里，每条都能追到出处：

- **不推算**：查不到的生年就写"生年不详"，不按享年倒推
- **不改图**：照片只外链，不下载、不转存；黑白是 CSS 效果，不动原图
- **不裁切群像**：拼版格子错位会把 A 的脸配给 B 的名字，宁可不做
- **不混类别**：1937 年的当事人、1945 年后的研究者、其他受害者群体，分开列
- **口径写清**：国礼瓷是"以个人身份获赠者仅三人"，不是"三方"

---

## 技术架构

```
https://nankingmassacre1213.firefly0619.xyz/
├── /  /robots.txt  → Cloudflare Pages（静态资产，不耗 Worker 额度）
└── /api/*          → Cloudflare Worker
        /api/survivors      在世人数
        /api/deceased       本年度离世者
        /api/living         在世名单
        /api/acknowledgments 鸣谢
        /api/time           服务端校时（Edge + gov.cn Date 头）
        /api/photo          纪念馆图片代理（域名白名单）
```

- 名单在**构建时预渲染进 HTML**：禁用 JavaScript 也能读到所有名字
- 无源站、无数据库、无 KV，所有数据在构建时内联
- 首页走 Pages 静态，只有接口调用 Worker

详见 [docs/技术说明.md](docs/技术说明.md)。

---

## 仓库结构

```
1213-memorial/
├── data/               # 全部内容数据（改这里）
│   ├── survivors.json     在世人数
│   ├── deceased.json      本年度离世者
│   ├── living.json        在世名单
│   └── acknowledgments.json 鸣谢
├── src/
│   ├── index.html      # 页面（HTML+CSS+JS 单文件）
│   └── build_worker.py # 构建：预渲染 + Worker 脚本 + 静态站点
├── scripts/
│   └── deploy.py       # 构建 + 部署（Worker + Pages）
├── docs/               # 数据来源、更新手册、技术说明
└── LICENSE / CONTENT-LICENSE.md
```

---

## 本地构建

```powershell
# 只构建（生成 dist/worker.js 与 dist/site/）
python src/build_worker.py

# 构建 + 部署（需要 Cloudflare API Token；Pages 部分需要 wrangler）
python scripts/deploy.py --verify
```

预览静态页：

```powershell
python -m http.server 8808 --directory dist/site
```

> 本地没有 Worker，`/api/*` 会 404；页面会自动回退到构建时预渲染的内容——这是预期行为。

---

## 每年更新

每年 12 月 13 日前核对三份数据（在世人数、离世者、在世名单），改完重新部署即可。

详细步骤见 [docs/更新手册.md](docs/更新手册.md)。

规划设计见 [docs/献花功能设计.md](docs/献花功能设计.md)（献烛计数，未实现）。

---

## 参与

欢迎两类反馈：

- **事实纠错** —— 姓名、日期、数字有误，请附出处
- **版权问题** —— 若权利人认为某处使用不当，联系后会立即处理或**先行下架**

提 [Issue](https://github.com/Firefly0619sec/1213-memorial/issues) 或发邮件到 feedback@firefly0619.xyz 均可。

---

## AI 披露

本页面的结构、代码与文案整理由 AI 辅助完成（DeepSeek Harness）。
姓名、日期、照片、引文等事实均来自纪念馆官网与新华社、央视等公开报道，并逐条标注来源；
AI 不生成史实、不虚构人物。内容经人工核对后发布。

---

## 许可

- 代码（`src/`、`scripts/`）：[MIT](LICENSE)
- 内容（文案、整理）：可转载，须署名、非商业 —— [CONTENT-LICENSE.md](CONTENT-LICENSE.md)
- 照片与史料：版权归原权利人，本仓库**不存储**，仅外链引用
