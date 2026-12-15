# -*- coding: utf-8 -*-
"""部署 1213 纪念页到 Cloudflare Worker。

用法：
    python scripts/deploy.py                # 构建 + 上传
    python scripts/deploy.py --build-only   # 只构建
    python scripts/deploy.py --verify       # 构建 + 上传 + 线上自检

凭据：从 DSH 凭据库取 cloudflare-api-token（免 Windows Hello）。
"""
import json
import pathlib
import subprocess
import sys
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path.home() / "Documents" / "deepseek-harness" /
                       "default-workspace" / "default-workspace" / "诊断" / "tools"))
import secretstore  # noqa: E402

WORKER = "nj1213-memorial"
HOSTNAME = "nankingmassacre1213.firefly0619.xyz"
ZONE = "firefly0619.xyz"
ACCOUNT_ID = "d864672494b62a4200d199cbcb718f39"
PAGES_PROJECT = "nj1213"
API = "https://api.cloudflare.com/client/v4"


def build():
    r = subprocess.run([sys.executable, str(ROOT / "src" / "build_worker.py")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout.strip() or r.stderr.strip())
    return r.returncode == 0


def api(path, method="GET", token="", data=None, headers=None):
    h = {"Authorization": "Bearer " + token}
    if headers:
        h.update(headers)
    req = urllib.request.Request(API + path, headers=h, method=method, data=data)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {}


def upload(token, account_id, worker_js, bindings=None):
    import uuid
    boundary = "----dsh" + uuid.uuid4().hex
    metadata = {"main_module": "worker.js", "compatibility_date": "2026-12-01"}
    if bindings:
        metadata["bindings"] = bindings
    meta = json.dumps(metadata)
    body = b""
    body += ("--%s\r\nContent-Disposition: form-data; name=\"metadata\"\r\nContent-Type: application/json\r\n\r\n%s\r\n"
             % (boundary, meta)).encode()
    body += ("--%s\r\nContent-Disposition: form-data; name=\"worker.js\"; filename=\"worker.js\"\r\n"
             "Content-Type: application/javascript+module\r\n\r\n" % boundary).encode()
    body += worker_js
    body += ("\r\n--%s--\r\n" % boundary).encode()
    status, res = api("/accounts/%s/workers/scripts/%s" % (account_id, WORKER), "PUT", token, body,
                      {"content-type": "multipart/form-data; boundary=" + boundary})
    print("上传 ->", status, "success=", res.get("success"))
    return status == 200


def main():
    if not build():
        return 1
    if "--build-only" in sys.argv:
        return 0

    token, loc = secretstore.get("cloudflare-api-token")
    if not token:
        print("取不到 cloudflare-api-token")
        return 1
    print("凭据来源:", loc)

    status, z = api("/zones?name=" + ZONE, token=token)
    if status != 200 or not z.get("result"):
        print("查 zone 失败:", status)
        return 1
    account_id = z["result"][0]["account"]["id"]

    worker_js = (ROOT / "dist" / "worker.js").read_bytes()
    bindings = []
    infra_path = ROOT / "data" / "infra.json"
    if infra_path.exists():
        try:
            infra = json.loads(infra_path.read_text(encoding="utf-8"))
            d1 = infra.get("d1") or {}
            if d1.get("id"):
                bindings.append({"type": "d1", "name": d1.get("binding", "DB"), "id": d1["id"]})
        except Exception as e:
            print("读取 data/infra.json 失败：", e)
    if not upload(token, account_id, worker_js, bindings):
        return 1

    # ---- 同步静态首页到 Pages（首页不耗 Worker 额度）----
    pages_ok = deploy_pages(token, account_id)

    if "--verify" in sys.argv:
        url = "https://" + HOSTNAME + "/api/living?t=" + str(uuid_now())
        try:
            # 注意：Cloudflare 会拦截 python-urllib 默认 UA，这里伪装成浏览器
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode())
            print("线上自检 /api/living ->", len(data.get("living", [])), "条")
        except Exception as e:
            print("线上自检失败:", e)
    print("完成。页面：https://" + HOSTNAME + "/")
    return 0 if pages_ok else 0


def deploy_pages(token, account_id):
    """用 wrangler 把 dist/site 部署到 Pages 项目 nj1213。找不到 wrangler 就跳过。"""
    import os
    import shutil
    site = ROOT / "dist" / "site"
    if not (site / "index.html").exists():
        print("跳过 Pages：dist/site 不存在")
        return False

    candidates = [
        os.environ.get("WRANGLER_CMD", ""),
        str(pathlib.Path(os.environ.get("TEMP", "")) / "wrangler-tools" / "node_modules" / ".bin" / "wrangler.cmd"),
        shutil.which("wrangler") or "",
        shutil.which("wrangler.cmd") or "",
    ]
    wrangler = next((c for c in candidates if c and pathlib.Path(c).exists()), None)
    if not wrangler:
        print("跳过 Pages：没找到 wrangler（设 WRANGLER_CMD 或装到 %TEMP%\\wrangler-tools）")
        return False

    env = dict(os.environ)
    env.update({
        "CLOUDFLARE_API_TOKEN": token,
        "CLOUDFLARE_ACCOUNT_ID": ACCOUNT_ID,
        "WRANGLER_SEND_METRICS": "false",
    })
    r = subprocess.run([wrangler, "pages", "deploy", str(site),
                        "--project-name", PAGES_PROJECT, "--branch", "main",
                        "--commit-dirty=true"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=env, cwd=str(site))
    tail = (r.stdout or "") + (r.stderr or "")
    line = [l for l in tail.splitlines() if "Deployment complete" in l or "Take a peek" in l]
    print("Pages:", "成功 " + (line[-1].strip() if line else "") if r.returncode == 0 else "失败")
    if r.returncode != 0:
        print(tail[-400:])
    return r.returncode == 0


def uuid_now():
    import time
    return int(time.time() // 60)


if __name__ == "__main__":
    sys.exit(main())
