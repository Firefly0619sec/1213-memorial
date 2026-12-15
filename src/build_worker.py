# -*- coding: utf-8 -*-
"""把 src/index.html + data/*.json 构建成两套产物：

    dist/worker.js          Cloudflare Worker 脚本（含 /api/* 与整页 HTML）
    dist/site/              Cloudflare Pages 静态站点
        index.html          预渲染好名单的首页（无 JS 也能读）
        robots.txt
        favicon.ico / favicon.png
        og.png              分享卡片（1200×630）
        sitemap.xml

关键设计：名单类内容在构建时就渲染进 HTML，JS 只做增量刷新——
这样即使禁用 JavaScript、或被只抓静态 HTML 的爬虫访问，名字依然在页面上。
"""
import html as htmllib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "index.html"
DATA = ROOT / "data"
DIST = ROOT / "dist"
SITE = DIST / "site"

html = SRC.read_text(encoding="utf-8")
survivors = json.loads((DATA / "survivors.json").read_text(encoding="utf-8"))
deceased = json.loads((DATA / "deceased.json").read_text(encoding="utf-8"))
living = json.loads((DATA / "living.json").read_text(encoding="utf-8"))
ack = json.loads((DATA / "acknowledgments.json").read_text(encoding="utf-8"))

SITE_URL = "https://nankingmassacre1213.firefly0619.xyz/"


# ---------------------------------------------------------------- 数据加工
def enrich_ack(data):
    """为每个人补出「维基 / 百度 / 官方 / 搜索」入口。"""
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


ack = sort_films(enrich_ack(ack))


# ---------------------------------------------------------------- 渲染函数
def esc(s):
    return htmllib.escape(str(s or ""))


def dot(s):
    return str(s).replace("-", ".") if s else ""


def render_deceased(items):
    out = []
    for p in items:
        cls = "person light-out" + (" has-photo" if p.get("photo") else "")
        out.append('<div class="%s">' % cls)
        if p.get("photo"):
            out.append('<img class="photo" alt="%s 生前照片" loading="lazy" src="%s" '
                       'width="220" height="253">' % (esc(p.get("name")), esc(p["photo"])))
        else:
            out.append('<div class="ava"></div>')
        out.append('<span class="name">%s</span>' % esc(p.get("name")))
        born = dot(p.get("born")) if p.get("born") else "生年不详"
        out.append('<span class="state">%s — %s</span>' % (esc(born), esc(dot(p.get("passed")))))
        if p.get("age"):
            out.append('<span class="age">享年 %s</span>' % esc(p["age"]))
        if p.get("photo"):
            if p.get("article"):
                out.append('<span class="src"><a href="%s" target="_blank" rel="noopener noreferrer">纪念馆报道</a></span>'
                           % esc(p["article"]))
            else:
                out.append('<span class="src">图：纪念馆</span>')
        out.append("</div>")
    return "".join(out)


def render_living(items):
    out = []
    for p in items:
        out.append('<div class="person alive namecard">')
        out.append('<span class="name">%s</span>' % esc(p.get("name")))
        st = ("%s 岁 · 在世" % p["age"]) if p.get("age") else "在世"
        out.append('<span class="state">%s</span>' % esc(st))
        out.append("</div>")
    return "".join(out)


def render_ack(groups):
    out = []
    for g in groups:
        out.append('<div class="ack-group">')
        out.append("<h3>%s</h3>" % esc(g.get("title")))
        if g.get("intro"):
            out.append('<p class="gintro">%s</p>' % esc(g["intro"]))
        out.append('<div class="ack-grid">')
        for p in g.get("people", []):
            out.append('<div class="ack">')
            out.append('<div class="n">%s</div>' % esc(p.get("name")))
            if p.get("orig"):
                out.append('<span class="o">%s</span>' % esc(p["orig"]))
            if p.get("role"):
                out.append('<span class="r">%s</span>' % esc(p["role"]))
            if p.get("desc"):
                out.append('<p class="d">%s</p>' % esc(p["desc"]))
            links = p.get("links") or ([{"label": "资料", "url": p["source"]}] if p.get("source") else [])
            if links:
                out.append('<details class="srcdd"><summary>资料来源</summary><ul>')
                for l in links:
                    out.append('<li><a href="%s" target="_blank" rel="noopener noreferrer">%s</a></li>'
                               % (esc(l["url"]), esc(l["label"])))
                out.append("</ul></details>")
            out.append("</div>")
        out.append("</div></div>")
    return "".join(out)


# ---------------------------------------------------------------- 注入静态内容
html = html.replace('<div class="wall" id="deceasedWall"></div>',
                    '<div class="wall" id="deceasedWall">%s</div>' % render_deceased(deceased.get("deceased", [])))
html = html.replace('<div class="wall" id="livingWall"></div>',
                    '<div class="wall" id="livingWall">%s</div>' % render_living(living.get("living", [])))
html = html.replace('<div id="ackGroups"></div>',
                    '<div id="ackGroups">%s</div>' % render_ack(ack.get("groups", [])))
html = html.replace('<p class="muted" id="ackIntro"></p>',
                    '<p class="muted" id="ackIntro">%s</p>' % esc(ack.get("note", "")))
html = html.replace('<strong id="survivorCount">19 位</strong>',
                    '<strong id="survivorCount">%s 位</strong>' % esc(survivors.get("count")))
_lsrc = living.get("source") or {}
_lnote = "%s来源：<a href=\"%s\" target=\"_blank\" rel=\"noopener noreferrer\">%s</a>" % (
    ("名单截至 %s，" % esc(living.get("asOf"))) if living.get("asOf") else "",
    esc(_lsrc.get("url", "")), esc(_lsrc.get("name", "新华社")))
html = html.replace('<p class="muted small-note" id="livingNote"></p>',
                    '<p class="muted small-note" id="livingNote">%s</p>' % _lnote)
_ao = survivors.get("asOf", "")
if len(_ao) == 10:
    _ao = "%s 年 %d 月 %d 日" % (_ao[:4], int(_ao[5:7]), int(_ao[8:10]))
html = html.replace('<span id="survivorDate">2026 年 12 月 3 日</span>',
                    '<span id="survivorDate">%s</span>' % esc(_ao))

# 分享卡片 / canonical / favicon
meta_block = """  <link rel="canonical" href="{url}">
  <link rel="icon" href="/favicon.ico" sizes="any">
  <link rel="icon" type="image/png" href="/favicon.png">
  <link rel="apple-touch-icon" href="/favicon.png">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="1213 纪念页">
  <meta property="og:title" content="1937.12.13 — 南京大屠杀死难者国家公祭日">
  <meta property="og:description" content="南京大屠杀惨案发生 {years} 周年 · 第{ord}个国家公祭日。铭记历史，珍爱和平。">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{url}og.png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:locale" content="zh_CN">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="1937.12.13 — 南京大屠杀死难者国家公祭日">
  <meta name="twitter:description" content="铭记历史，珍爱和平。">
  <meta name="twitter:image" content="{url}og.png">
""".format(url=SITE_URL, years=deceased.get("year", 2026) - 1937, ord=deceased.get("year", 2026) - 2013)
html = html.replace("</head>", meta_block + "</head>", 1)


# ---------------------------------------------------------------- 图标与分享图
def make_images():
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("跳过图片生成：没有 Pillow")
        return

    def font(size):
        for path in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc",
                     r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\msjh.ttc"):
            if pathlib.Path(path).exists():
                try:
                    return ImageFont.truetype(path, size)
                except Exception:
                    continue
        return ImageFont.load_default()

    # favicon：深底 + 一点烛火橙
    fav = Image.new("RGB", (64, 64), "#0a0a0b")
    d = ImageDraw.Draw(fav)
    d.rounded_rectangle((6, 6, 58, 58), radius=12, outline="#8c2f2a", width=2)
    d.ellipse((26, 18, 38, 34), fill="#e8a33d")
    d.rectangle((29, 34, 35, 48), fill="#d8d2c8")
    fav.save(SITE / "favicon.png")
    fav.save(SITE / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])

    # og 分享图 1200×630
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), "#0a0a0b")
    dd = ImageDraw.Draw(img)
    for i in range(H):  # 顶部微微泛红
        a = max(0, 1 - i / (H * 0.55))
        dd.line([(0, i), (W, i)], fill=(int(10 + 18 * a), int(10 + 6 * a), int(11 + 4 * a)))
    dd.text((90, 120), "1937.12.13 — 2026.12.13", font=font(46), fill="#d8d2c8")
    dd.text((90, 210), "南京大屠杀死难者国家公祭日", font=font(58), fill="#f2ece3")
    def ord_cn(n):
        cn = "零一二三四五六七八九"
        if n < 10:
            return cn[n]
        if n == 10:
            return "十"
        if n < 20:
            return "十" + cn[n % 10]
        return cn[n // 10] + "十" + (cn[n % 10] if n % 10 else "")

    dd.text((90, 305), "%d 周年 · 第%s个国家公祭日" % (deceased.get("year", 2026) - 1937,
                                                   ord_cn(deceased.get("year", 2026) - 2013)),
            font=font(32), fill="#9a948e")
    dd.text((90, 420), "300000", font=font(120), fill="#f2ece3")
    dd.text((90, 560), "铭记历史　珍爱和平　·　nankingmassacre1213.firefly0619.xyz", font=font(26), fill="#8f887f")
    # 烛火
    dd.ellipse((980, 380, 1030, 450), fill="#e8a33d")
    dd.rectangle((998, 450, 1014, 560), fill="#d8d2c8")
    img.save(SITE / "og.png")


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

Sitemap: %s
""" % SITE_URL + "sitemap.xml\n", encoding="utf-8")
(SITE / "sitemap.xml").write_text(
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    '  <url><loc>%s</loc><changefreq>monthly</changefreq><priority>1.0</priority></url>\n'
    '</urlset>\n' % SITE_URL, encoding="utf-8")
make_images()


# ---------------------------------------------------------------- Worker
TEMPLATE = r"""const HTML = {html};
const SURVIVORS = {sv};
const DECEASED = {dc};
const LIVING = {lv};
const ACK = {ak};

const TRUSTED = 'https://www.gov.cn/';
const PHOTO_HOSTS = ['www.19371213.org.cn', 'www.19371213.com.cn', '19371213.org.cn', '19371213.com.cn'];

const ROBOTS = `# 1213 纪念页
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
Sitemap: https://nankingmassacre1213.firefly0619.xyz/sitemap.xml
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

/* 北京时间当天日期 YYYY-MM-DD */
function bjDay() {{
  return new Date(Date.now() + 8 * 3600 * 1000).toISOString().slice(0, 10);
}}

async function ipHash(request) {{
  const ip = request.headers.get('CF-Connecting-IP') || '0.0.0.0';
  const data = new TextEncoder().encode(ip + '|nj1213-2026');
  const buf = await crypto.subtle.digest('SHA-256', data);
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('');
}}

/* 网络前缀：IPv4 取整段；IPv6 取 /64（同一宽带通常一个 /64，避免地址轮换绕过） */
function netPrefix(ip) {{
  if (!ip) return '0.0.0.0';
  if (ip.includes(':')) {{
    const parts = ip.split(':');
    return parts.slice(0, 4).join(':') + '::/64';
  }}
  return ip;
}}

async function netHash(request) {{
  const ip = request.headers.get('CF-Connecting-IP') || '';
  const data = new TextEncoder().encode(netPrefix(ip) + '|nj1213-net');
  const buf = await crypto.subtle.digest('SHA-256', data);
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('');
}}

/* 访客 ID：前端生成的随机 UUID（不透明、无个人信息）；缺省时退回网络前缀 */
function visitorId(request) {{
  const v = (request.headers.get('X-Visitor') || '').trim();
  return /^[A-Za-z0-9_-]{{8,64}}$/.test(v) ? v : '';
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
  async fetch(request, env) {{
    const url = new URL(request.url);

    if (url.pathname === '/api/survivors') return json(SURVIVORS, 3600);
    if (url.pathname === '/api/deceased') return json(DECEASED, 60);
    if (url.pathname === '/api/living') return json(LIVING, 60);
    if (url.pathname === '/api/acknowledgments') return json(ACK, 300);

    if (url.pathname === '/robots.txt') {{
      return new Response(ROBOTS, {{
        headers: {{
          'content-type': 'text/plain; charset=utf-8',
          'cache-control': 'public, max-age=86400',
        }},
      }});
    }}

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

    if (url.pathname === '/api/tributes') {{
      try {{
        const day = bjDay();
        const t = await env.DB.prepare('SELECT count FROM tributes WHERE day = ?').bind(day).first();
        const s = await env.DB.prepare('SELECT COALESCE(SUM(count), 0) AS total FROM tributes').first();
        return json({{ today: (t && t.count) || 0, total: (s && s.total) || 0, date: day }}, 60);
      }} catch (e) {{
        return json({{ today: 0, total: 0, error: 'unavailable' }}, 60);
      }}
    }}

    if (url.pathname === '/api/tribute' && request.method === 'POST') {{
      try {{
        const day = bjDay();
        const net = await netHash(request);
        const vid = visitorId(request);
        const key = vid ? ('v:' + vid) : ('ip:' + net);
        const row = await env.DB.prepare('SELECT n FROM tribute_ips WHERE day = ? AND ip_hash = ?')
          .bind(day, key).first();
        const used = (row && row.n) || 0;
        let counted = false;
        if (used === 0) {{
          /* 同一出口（NAT / 同一 IPv6 /64）每天最多计入 30 个访客，防批量刷 */
          const c = await env.DB.prepare('SELECT COUNT(*) AS c FROM tribute_ips WHERE day = ? AND net = ?')
            .bind(day, net).first();
          if (((c && c.c) || 0) >= 30) {{
            return json({{ ok: true, counted: false, reason: 'network_limit' }});
          }}
          await env.DB.batch([
            env.DB.prepare('INSERT INTO tributes (day, count) VALUES (?, 1) ON CONFLICT(day) DO UPDATE SET count = count + 1').bind(day),
            env.DB.prepare('INSERT INTO tribute_ips (day, ip_hash, n, net) VALUES (?, ?, 1, ?) ON CONFLICT(day, ip_hash) DO UPDATE SET n = n + 1').bind(day, key, net),
          ]);
          counted = true;
        }}
        const t = await env.DB.prepare('SELECT count FROM tributes WHERE day = ?').bind(day).first();
        const s = await env.DB.prepare('SELECT COALESCE(SUM(count), 0) AS total FROM tributes').first();
        return json({{ ok: true, counted, today: (t && t.count) || 0, total: (s && s.total) || 0, date: day }});
      }} catch (e) {{
        return json({{ ok: false, reason: 'error' }}, 0);
      }}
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

static_chars = len(html) - len(SRC.read_text(encoding="utf-8"))
print("built: %s (%d bytes)" % (out, len(worker)))
print("built: %s (index.html +%d 字符静态名单, robots, sitemap, favicon, og)" % (SITE, static_chars))
