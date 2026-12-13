# -*- coding: utf-8 -*-
"""把 src/index.html + data/*.json 打包成 Cloudflare Worker 脚本（输出 dist/worker.js）。

项目结构：
    1213-memorial/
      src/index.html      页面（含 CSS/JS）
      src/build_worker.py 本脚本
      data/survivors.json 在世人数（年度更新）
      data/deceased.json  本年度离世者（姓名/生卒/照片/报道链接）
      data/living.json    在世名单（姓名/年龄）
      dist/worker.js      构建产物（部署用）

Worker 路由：
    /                 页面
    /api/survivors    在世人数
    /api/deceased     本年度离世者
    /api/living       在世名单
    /api/time         服务端校时
    /api/photo?u=     纪念馆图片代理（仅允许纪念馆域名）
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "index.html"
DATA = ROOT / "data"
DIST = ROOT / "dist"

html = SRC.read_text(encoding="utf-8")
survivors = json.loads((DATA / "survivors.json").read_text(encoding="utf-8"))
deceased = json.loads((DATA / "deceased.json").read_text(encoding="utf-8"))
living = json.loads((DATA / "living.json").read_text(encoding="utf-8"))
ack = json.loads((DATA / "acknowledgments.json").read_text(encoding="utf-8"))


def enrich_ack(data):
    """为每个人补出「维基百科 / 百度百科 / 官方资料」三个入口。

    JSON 里可用 wiki / baike 字段覆盖默认条目名（消歧义用）。
    """
    from urllib.parse import quote
    for g in data.get("groups", []):
        for p in g.get("people", []):
            name = p.get("name", "")
            wiki = p.get("wiki") or name
            baike = p.get("baike") or name
            links = [
                {"label": "维基百科", "url": "https://zh.wikipedia.org/wiki/" + quote(wiki.replace(" ", "_"))},
                {"label": "百度百科", "url": "https://baike.baidu.com/item/" + quote(baike)},
            ]
            if p.get("source"):
                links.append({"label": "官方资料", "url": p["source"]})
            links.append({"label": "维基搜索", "url": "https://zh.wikipedia.org/w/index.php?search=" + quote(name)})
            links.append({"label": "百度搜索", "url": "https://baike.baidu.com/search?word=" + quote(name)})
            p["links"] = links
    return data


ack = enrich_ack(ack)


def sort_films(data):
    """影像作品按年份升序；其它分组保持人工排序。"""
    import re
    for g in data.get("groups", []):
        if g.get("key") != "film":
            continue
        def year(p):
            m = re.match(r"\s*(\d{4})", p.get("orig", ""))
            return int(m.group(1)) if m else 9999
        g["people"] = sorted(g.get("people", []), key=year)
    return data


ack = sort_films(ack)

TEMPLATE = r"""const HTML = {html};
const SURVIVORS = {sv};
const DECEASED = {dc};
const LIVING = {lv};
const ACK = {ak};

/* 校时：优先用 Edge 时间；同时尝试读取权威站点的 Date 头做一次合理性校验 */
const TRUSTED = 'https://www.gov.cn/';
const PHOTO_HOSTS = ['www.19371213.org.cn', 'www.19371213.com.cn', '19371213.org.cn', '19371213.com.cn'];

/* AI 训练爬虫不欢迎；AI 搜索/用户代理放行（便于被正确引用） */
const ROBOTS = `# 1213 纪念页
# 训练型 AI 爬虫：不允许
User-agent: GPTBot
Disallow: /

User-agent: ClaudeBot
Disallow: /

User-agent: Google-Extended
Disallow: /

User-agent: CCBot
Disallow: /

User-agent: Bytespider
Disallow: /

# AI 搜索/用户代理：允许（便于被正确引用）
User-agent: OAI-SearchBot
Allow: /

User-agent: ChatGPT-User
Allow: /

User-agent: PerplexityBot
Allow: /

# 其余：仅禁止接口与代理
User-agent: *
Allow: /
Disallow: /api/
`;

async function trustedNow() {{
  const edge = Date.now();
  try {{
    const r = await fetch(TRUSTED, {{ method: 'HEAD', cf: {{ cacheTtl: 0 }} }});
    const h = r.headers.get('date');
    if (h) {{
      const t = Date.parse(h);
      if (Number.isFinite(t) && Math.abs(t - edge) < 120000) {{
        return {{ now: t, source: 'gov.cn（已校验·Edge）' }};
      }}
    }}
  }} catch (e) {{ /* 拿不到就用 Edge 时间 */ }}
  return {{ now: edge, source: 'Cloudflare Edge' }};
}}

function json(obj, maxAge) {{
  return new Response(JSON.stringify(obj), {{
    headers: {{
      'content-type': 'application/json; charset=utf-8',
      'cache-control': 'public, max-age=' + (maxAge || 60),
      'access-control-allow-origin': '*',
    }},
  }});
}}

export default {{
  async fetch(request) {{
    const url = new URL(request.url);

    if (url.pathname === '/api/survivors') return json(SURVIVORS, 3600);
    if (url.pathname === '/robots.txt') {{
      return new Response(ROBOTS, {{
        headers: {{
          'content-type': 'text/plain; charset=utf-8',
          'cache-control': 'public, max-age=86400',
        }},
      }});
    }}
    if (url.pathname === '/api/deceased') return json(DECEASED, 60);
    if (url.pathname === '/api/living') return json(LIVING, 60);
    if (url.pathname === '/api/acknowledgments') return json(ACK, 300);

    if (url.pathname === '/api/time') {{
      const t = await trustedNow();
      return new Response(JSON.stringify(t), {{
        headers: {{
          'content-type': 'application/json; charset=utf-8',
          'cache-control': 'no-store',
          'access-control-allow-origin': '*',
        }},
      }});
    }}

    if (url.pathname === '/api/photo') {{
      const target = url.searchParams.get('u') || '';
      let ok = false;
      try {{
        const t = new URL(target);
        ok = (t.protocol === 'http:' || t.protocol === 'https:') && PHOTO_HOSTS.includes(t.hostname);
      }} catch (e) {{ ok = false; }}
      if (!ok) return new Response('forbidden', {{ status: 403 }});
      const r = await fetch(target, {{ cf: {{ cacheTtl: 3600 }} }});
      if (!r.ok) return new Response('upstream ' + r.status, {{ status: 502 }});
      return new Response(r.body, {{
        headers: {{
          'content-type': r.headers.get('content-type') || 'image/jpeg',
          'cache-control': 'public, max-age=86400',
          'access-control-allow-origin': '*',
        }},
      }});
    }}

    return new Response(HTML, {{
      headers: {{
        'content-type': 'text/html; charset=utf-8',
        'cache-control': 'public, max-age=300',
      }},
    }});
  }},
}};
"""

worker = TEMPLATE.format(
    html=json.dumps(html, ensure_ascii=False),
    sv=json.dumps(survivors, ensure_ascii=False, indent=2),
    dc=json.dumps(deceased, ensure_ascii=False, indent=2),
    lv=json.dumps(living, ensure_ascii=False, indent=2),
    ak=json.dumps(ack, ensure_ascii=False, indent=2),
)

DIST.mkdir(exist_ok=True)
out = DIST / "worker.js"
out.write_text(worker, encoding="utf-8")

# ---- 同时产出 Pages 静态站点（首页 + robots.txt）----
SITE = ROOT / "dist" / "site"
SITE.mkdir(parents=True, exist_ok=True)
(SITE / "index.html").write_text(html, encoding="utf-8")
(SITE / "robots.txt").write_text("""# 1213 纪念页
User-agent: GPTBot
Disallow: /

User-agent: ClaudeBot
Disallow: /

User-agent: Google-Extended
Disallow: /

User-agent: CCBot
Disallow: /

User-agent: OAI-SearchBot
Allow: /

User-agent: ChatGPT-User
Allow: /

User-agent: PerplexityBot
Allow: /

User-agent: *
Allow: /
Disallow: /api/
""", encoding="utf-8")

print("built: %s (%d bytes)" % (out, len(worker)))
print("built: %s (index.html + robots.txt)" % SITE)
