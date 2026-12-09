#!/usr/bin/env python3
"""Time de agentes da adver.base: os membros que rodam sozinhos no GitHub Actions.

    python scripts/team.py publish    # Publicador: sobe no Instagram e no Facebook os posts da fila que já venceram
    python scripts/team.py review     # Revisor: confere a fila (regras de marca, imagens, horários)
    python scripts/team.py watchdog   # Medidor + Vigia: grava os números do dia e abre alerta se algo parou

Toda falha vira uma issue no repositório, atribuída ao Ignácio, com o rótulo "falha".
Uma falha repetida comenta na issue aberta em vez de abrir outra.

Só biblioteca padrão do Python. Segredo usado: META_PAGE_TOKEN (token de página de longa duração).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "queue"
METRICS = ROOT / "metrics" / "daily.csv"
GRAPH = "https://graph.facebook.com/v25.0/"
IG_ID = "17841423915195173"
PAGE_ID = "1507905515730255"
RAW = "https://raw.githubusercontent.com/{repo}/main/{path}"
REPO = os.environ.get("GITHUB_REPOSITORY", "adveroperator/adver-base-media")
OWNER = REPO.split("/")[0]
MAX_ATTEMPTS = 3
BRT = timezone(timedelta(hours=-3))
RUN_URL = (
    f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    if os.environ.get("GITHUB_RUN_ID")
    else "(rodado fora do GitHub Actions)"
)


# ---------- utilidades ----------

def now():
    return datetime.now(timezone.utc)


def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def brt(dt):
    return dt.astimezone(BRT).strftime("%d/%m %H:%M")


class GraphError(Exception):
    pass


def _scrub(text):
    token = os.environ.get("META_PAGE_TOKEN", "")
    return text.replace(token, "[token]") if token else text


def graph(method, path, params=None):
    token = os.environ.get("META_PAGE_TOKEN")
    if not token:
        raise GraphError("Falta o segredo META_PAGE_TOKEN no repositório (Settings > Secrets and variables > Actions).")
    params = dict(params or {})
    params["access_token"] = token
    data = urllib.parse.urlencode(params).encode()
    url = GRAPH + path
    if method == "GET":
        req = urllib.request.Request(url + ("&" if "?" in url else "?") + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            err = json.loads(body).get("error", {})
            msg = f"{err.get('message')} (code {err.get('code')}, subcode {err.get('error_subcode')})"
        except Exception:
            msg = body[:300]
        raise GraphError(_scrub(f"Meta API {method} {path.split('?')[0]}: HTTP {e.code}: {msg}"))
    except urllib.error.URLError as e:
        raise GraphError(f"Sem conexão com a Meta API: {e.reason}")


def github(method, path, payload=None):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print(f"[sem GITHUB_TOKEN] {method} {path} {payload}")
        return None
    req = urllib.request.Request(
        "https://api.github.com/" + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")


def alert(title, body):
    """Abre uma issue de falha, ou comenta na que já está aberta com o mesmo título."""
    print(f"ALERTA: {title}\n{body}")
    full = f"{body}\n\nExecução: {RUN_URL}\nHora: {brt(now())} (Brasília)"
    try:
        open_issues = github("GET", f"repos/{REPO}/issues?state=open&labels=falha&per_page=100") or []
        same = next((i for i in open_issues if i["title"] == title), None)
        if same:
            github("POST", f"repos/{REPO}/issues/{same['number']}/comments", {"body": "Aconteceu de novo.\n\n" + full})
        else:
            github("POST", f"repos/{REPO}/issues", {
                "title": title, "body": full, "labels": ["falha"], "assignees": [OWNER],
            })
    except Exception as e:  # o alerta nunca pode derrubar o resto
        print(f"Não consegui abrir a issue de alerta: {e}")


def resolve(title, note):
    """Fecha a issue de falha com esse título, se houver, quando o problema sumiu."""
    try:
        open_issues = github("GET", f"repos/{REPO}/issues?state=open&labels=falha&per_page=100") or []
        for i in open_issues:
            if i["title"] == title:
                github("POST", f"repos/{REPO}/issues/{i['number']}/comments", {"body": note})
                github("PATCH", f"repos/{REPO}/issues/{i['number']}", {"state": "closed"})
    except Exception as e:
        print(f"Não consegui fechar a issue: {e}")


def load_queue():
    items = []
    for f in sorted(QUEUE.glob("*.json")):
        item = json.loads(f.read_text())
        item["_file"] = f
        items.append(item)
    return items


def save(item):
    f = item.pop("_file")
    f.write_text(json.dumps(item, ensure_ascii=False, indent=2) + "\n")
    item["_file"] = f


def image_urls(item):
    folder = item["images"]
    slug = folder.rstrip("/").split("/")[-1]
    return [RAW.format(repo=REPO, path=f"{folder}/{slug}-{i:02d}.jpg") for i in range(1, item["count"] + 1)]


def caption(item):
    return item["caption"].strip() + ("\n\n" + item["hashtags"].strip() if item.get("hashtags") else "")


# ---------- Publicador ----------

def publish_instagram(item, text):
    recent = graph("GET", f"{IG_ID}/media?fields=caption,permalink&limit=20").get("data", [])
    hit = next((m for m in recent if (m.get("caption") or "")[:80] == text[:80]), None)
    if hit:
        return hit["permalink"], True
    urls = image_urls(item)
    if len(urls) == 1:
        container = graph("POST", f"{IG_ID}/media", {"image_url": urls[0], "caption": text})["id"]
    else:
        kids = [graph("POST", f"{IG_ID}/media", {"is_carousel_item": "true", "image_url": u})["id"] for u in urls]
        container = graph("POST", f"{IG_ID}/media", {
            "media_type": "CAROUSEL", "children": ",".join(kids), "caption": text,
        })["id"]
    for _ in range(30):
        status = graph("GET", f"{container}?fields=status_code").get("status_code")
        if status == "FINISHED":
            break
        if status == "ERROR":
            raise GraphError("O Instagram recusou as imagens do carrossel (status ERROR). Confira se os JPG existem no repositório.")
        time.sleep(3)
    media_id = graph("POST", f"{IG_ID}/media_publish", {"creation_id": container})["id"]
    return graph("GET", f"{media_id}?fields=permalink")["permalink"], False


def publish_facebook(item, text):
    feed = graph("GET", f"{PAGE_ID}/posts?fields=message,permalink_url&limit=20").get("data", [])
    hit = next((m for m in feed if (m.get("message") or "")[:80] == text[:80]), None)
    if hit:
        return hit["permalink_url"], True
    photos = [graph("POST", f"{PAGE_ID}/photos", {"url": u, "published": "false"})["id"] for u in image_urls(item)]
    params = {"message": text}
    for i, pid in enumerate(photos):
        params[f"attached_media[{i}]"] = json.dumps({"media_fbid": pid})
    post_id = graph("POST", f"{PAGE_ID}/feed", params)["id"]
    return graph("GET", f"{post_id}?fields=permalink_url")["permalink_url"], False


def cmd_publish():
    due = [i for i in load_queue()
           if i.get("status", "queued") == "queued" and parse_ts(i["publish_at"]) <= now()]
    if not due:
        print("Nada vencido na fila.")
        return 0
    failures = 0
    for item in due[:1]:  # no máximo um post por execução: nunca despejar a fila de uma vez
        title = f"FALHA: Publicador — {item['title']}"
        text = caption(item)
        spec_path = ROOT / "specs" / (Path(item["images"]).name + ".json")
        probs = check_item(item, json.loads(spec_path.read_text()) if spec_path.exists() else None)
        if probs:
            item["status"] = "failed"
            item["last_error"] = "Revisor reprovou: " + "; ".join(probs)
            save(item)
            alert(title, f"O Revisor barrou o post **{item['title']}** antes de publicar:\n\n"
                  + "\n".join(f"- {x}" for x in probs)
                  + f"\n\nCorrija `queue/{item['_file'].name}` e volte o `status` para `queued`.")
            continue
        try:
            if not item.get("instagram"):
                item["instagram"], dup = publish_instagram(item, text)
                print(("Já estava no Instagram: " if dup else "Instagram: ") + item["instagram"])
                save(item)
            if not item.get("facebook"):
                item["facebook"], dup = publish_facebook(item, text)
                print(("Já estava no Facebook: " if dup else "Facebook: ") + item["facebook"])
            item["status"] = "published"
            item["published_at"] = now().isoformat(timespec="seconds")
            item.pop("last_error", None)
            save(item)
            resolve(title, f"Publicado: {item['instagram']} e {item['facebook']}")
        except Exception as e:
            failures += 1
            item["attempts"] = item.get("attempts", 0) + 1
            item["last_error"] = str(e)
            if item["attempts"] >= MAX_ATTEMPTS:
                item["status"] = "failed"
            save(item)
            where = "Instagram" if not item.get("instagram") else "Facebook (o Instagram já subiu)"
            alert(title, (
                f"O post **{item['title']}**, marcado para {brt(parse_ts(item['publish_at']))} (Brasília), "
                f"não subiu no {where}.\n\nErro: `{e}`\n\n"
                f"Tentativa {item['attempts']} de {MAX_ATTEMPTS}. "
                + ("Parei de tentar: corrija e volte o `status` para `queued` no arquivo da fila."
                   if item["status"] == "failed" else "Tento de novo na próxima execução, daqui a uns 30 minutos.")
                + f"\n\nArquivo: `queue/{item['_file'].name}`"
            ))
    return 0  # a falha já virou issue; o workflow fica verde para não duplicar o aviso


# ---------- Revisor (portão automático) ----------

BANNED = ["agência", "inovador", "transformar", "transforme", "soluções", "presença digital", "personalizado",
          "chatbot", "robô", "andar de baixo", "andar de cima", "preço na cara", "fique rico", "ganhe dinheiro",
          "renda extra garantida"]
import re
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def check_item(item, spec=None):
    """Regras que não dependem de gosto. Devolve a lista de problemas (vazia = aprovado)."""
    p = []
    text = item.get("caption", "")
    tags = item.get("hashtags", "").split()
    if not text.strip():
        p.append("legenda vazia")
    if len(caption(item)) > 2200:
        p.append("legenda passa de 2200 caracteres")
    if not 3 <= len(tags) <= 5 or not all(t.startswith("#") for t in tags):
        p.append("hashtags: use de 3 a 5, todas começando com #")
    if not 2 <= item.get("count", 0) <= 10:
        p.append("carrossel precisa de 2 a 10 lâminas")
    try:
        at = parse_ts(item["publish_at"]).astimezone(BRT)
        if not ((at.hour, at.minute) >= (6, 30) and (at.hour, at.minute) <= (23, 0)):
            p.append("horário fora da janela 06:30 a 23:00 de Brasília")
    except Exception:
        p.append("publish_at inválido (use ISO em UTC, ex. 2026-12-15T13:30:00Z)")
    texts = [item.get("title", ""), text]
    if spec:
        for s in spec.get("slides", []):
            texts += [s.get("title", ""), s.get("sub", ""), s.get("body", ""), s.get("button", "")]
        if any("?" in (s.get("title") or "") for s in spec.get("slides", [])):
            p.append("interrogação em título de lâmina")
    blob = "\n".join(t for t in texts if t)
    low = blob.lower()
    for w in BANNED:
        if w in low:
            p.append(f'palavra proibida: "{w}"')
    if "!" in blob:
        p.append("ponto de exclamação")
    if "—" in blob or "–" in blob:
        p.append("travessão")
    if "·" in blob:
        p.append("ponto médio como separador")
    if EMOJI.search(blob):
        p.append("emoji no texto")
    folder = ROOT / item.get("images", "")
    slug = folder.name
    for i in range(1, item.get("count", 0) + 1):
        f = folder / f"{slug}-{i:02d}.jpg"
        if not f.exists():
            p.append(f"falta a imagem {f.relative_to(ROOT)}")
        else:
            with open(f, "rb") as fh:
                head = fh.read(2)
            if head != b"\xff\xd8":
                p.append(f"{f.name} não é JPG")
    return p


def cmd_review():
    """Confere toda a fila ainda não publicada. Sai com erro se algo reprovar (usado pelo Produtor antes do push)."""
    items = [i for i in load_queue() if i.get("status", "queued") == "queued"]
    bad = 0
    days = {}
    for i in items:
        spec_path = ROOT / "specs" / (Path(i["images"]).name + ".json")
        spec = json.loads(spec_path.read_text()) if spec_path.exists() else None
        probs = check_item(i, spec)
        try:
            d = parse_ts(i["publish_at"]).astimezone(BRT)
            if d.date() in days:
                probs.append(f"dois posts no mesmo dia ({d.date()}) com {days[d.date()]}")
            days[d.date()] = i["_file"].name
        except Exception:
            pass
        print(("REPROVADO " if probs else "ok ") + i["_file"].name + "".join("\n   - " + x for x in probs))
        bad += bool(probs)
    times = [parse_ts(i["publish_at"]).astimezone(BRT).strftime("%H:%M") for i in items]
    if len(times) != len(set(times)):
        print("REPROVADO: dois posts no mesmo horário; cada dia tem que ter um horário diferente")
        bad += 1
    return 1 if bad else 0


# ---------- Medidor + Vigia ----------

def cmd_watchdog():
    problems = 0
    items = load_queue()

    # 1. Medidor: números do dia
    try:
        ig = graph("GET", f"{IG_ID}?fields=followers_count,follows_count,media_count")
        fb = graph("GET", f"{PAGE_ID}?fields=followers_count,fan_count")
        METRICS.parent.mkdir(exist_ok=True)
        if not METRICS.exists():
            METRICS.write_text("date,ig_followers,ig_following,ig_posts,fb_followers\n")
        today = now().astimezone(BRT).date().isoformat()
        lines = [l for l in METRICS.read_text().splitlines() if not l.startswith(today)]
        lines.append(f"{today},{ig.get('followers_count')},{ig.get('follows_count')},"
                     f"{ig.get('media_count')},{fb.get('followers_count')}")
        METRICS.write_text("\n".join(lines) + "\n")
        print("Números de hoje:", lines[-1])
        resolve("FALHA: Medidor — não consegui ler os números", "Leitura voltou a funcionar.")
    except Exception as e:
        problems += 1
        alert("FALHA: Medidor — não consegui ler os números", f"Erro: `{e}`")

    # 2. Vigia: post vencido que não subiu
    for i in items:
        if i.get("status", "queued") == "queued" and parse_ts(i["publish_at"]) < now() - timedelta(hours=3):
            problems += 1
            alert(f"FALHA: Vigia — post atrasado: {i['title']}",
                  f"Era para subir em {brt(parse_ts(i['publish_at']))} (Brasília) e ainda está na fila. "
                  "O Publicador pode estar parado: veja a aba Actions.")

    # 3. Vigia: fila acabando
    upcoming = [i for i in items if i.get("status", "queued") == "queued" and parse_ts(i["publish_at"]) > now()]
    title = "FALHA: Vigia — fila de posts acabando"
    if len(upcoming) < 3:
        problems += 1
        last = max((parse_ts(i["publish_at"]) for i in upcoming), default=None)
        alert(title, (f"Só {len(upcoming)} post(s) agendado(s) daqui para frente"
                      + (f", o último em {brt(last)}" if last else "")
                      + ". Sem post novo na fila, o perfil para de publicar."))
    else:
        resolve(title, f"Fila com {len(upcoming)} posts.")

    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.exit({"publish": cmd_publish, "watchdog": cmd_watchdog, "review": cmd_review}.get(cmd, lambda: print(__doc__) or 2)())
