"""Página local de revisão do Director: assistir cada candidato e responder APROVAR / REJEITAR / AJUSTAR CONTEXTO.
As respostas são gravadas sozinhas em <pasta>/respostas.json (sem editar arquivos). Só escuta em 127.0.0.1.

Uso:  .venv/bin/python -m clipo.director.revisao <pasta-com-revisao/>   → abre http://127.0.0.1:8765
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGINA = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>CLIPØ Director — revisão</title>
<style>
:root{--bg:#111114;--card:#1c1c22;--tx:#eee;--mut:#9a9aa6;--roxo:#C65BFF;--ok:#3fbf6f;--no:#e0524a;--aj:#e3a73b}
body{background:var(--bg);color:var(--tx);font:15px/1.5 -apple-system,system-ui,sans-serif;margin:0;padding:16px}
h1{font-size:20px;margin:0 0 4px} .sub{color:var(--mut);margin-bottom:16px}
.card{background:var(--card);border-radius:12px;padding:16px;margin:0 auto 20px;max-width:980px}
.card.feito{outline:2px solid var(--roxo)} video{width:100%;border-radius:8px;background:#000}
.top{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap}
.id{font-weight:700;font-size:18px} .quando{color:var(--mut)}
details{margin:10px 0} summary{cursor:pointer;color:var(--roxo)} .ficha{white-space:pre-wrap;color:#d8d8e0}
.prob{color:var(--aj);margin:6px 0} .bts{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
button{border:0;border-radius:8px;padding:10px 16px;font-weight:700;color:#fff;cursor:pointer;font-size:15px}
.a{background:var(--ok)} .r{background:var(--no)} .j{background:var(--aj)}
textarea{width:100%;box-sizing:border-box;margin-top:8px;background:#111;color:var(--tx);border:1px solid #333;
border-radius:8px;padding:8px;font:inherit} .salvo{color:var(--roxo);font-weight:700;margin-top:6px;min-height:1.4em}
</style></head><body>
<h1>CLIPØ Director — revisão às cegas</h1>
<div class="sub">Assista e decida. A origem de cada candidato (Director ou sistema anterior) está escondida de propósito.
Suas respostas são salvas automaticamente. Nada é publicado.</div>
<div id="lista"></div>
<script>
const C = __CARTOES__, R = __RESPOSTAS__;
const esc = s => String(s).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
function card(c){
  const r = R[c.id] || {};
  return `<div class="card ${r.decisao?'feito':''}" id="${c.id}"><div class="top"><span class="id">${c.id}</span>
  <span class="quando">na live: ${esc(c.quando)}</span></div>
  <video controls preload="metadata" src="${c.video}"></video>
  <div class="prob">Possível problema: ${esc(c.problema)}</div>
  <details><summary>Ficha de história (gerada pela IA — pode errar)</summary><div class="ficha">${esc(c.ficha)}</div></details>
  <div class="bts"><button class="a" onclick="enviar('${c.id}','APROVAR')">APROVAR</button>
  <button class="r" onclick="enviar('${c.id}','REJEITAR')">REJEITAR</button>
  <button class="j" onclick="enviar('${c.id}','AJUSTAR CONTEXTO')">AJUSTAR CONTEXTO</button></div>
  <textarea id="t-${c.id}" rows="2" placeholder="Comentário opcional (ex.: começar 10 s antes, faltou o final…)">${esc(r.comentario||'')}</textarea>
  <div class="salvo" id="s-${c.id}">${r.decisao?('Salvo: '+esc(r.decisao)):''}</div></div>`;
}
document.getElementById('lista').innerHTML = C.map(card).join('');
async function enviar(id, decisao){
  const comentario = document.getElementById('t-'+id).value;
  const r = await fetch('/resposta', {method:'POST', headers:{'Content-Type':'application/json'},
                        body: JSON.stringify({id, decisao, comentario})});
  document.getElementById('s-'+id).textContent = r.ok ? 'Salvo: '+decisao : 'ERRO ao salvar — tente de novo';
  if (r.ok) document.getElementById(id).classList.add('feito');
}
</script></body></html>"""


def servir(pasta: Path, porta: int = 8765, abrir: bool = True):
    rev = pasta if (pasta / "cartoes.json").exists() else pasta / "revisao"
    resp_f = rev.parent / "respostas.json"

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _envia(self, cod, corpo: bytes, tipo: str, extra=None):
            self.send_response(cod)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(corpo)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(corpo)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                cart = (rev / "cartoes.json").read_text(encoding="utf-8")
                resp = resp_f.read_text(encoding="utf-8") if resp_f.exists() else "{}"
                resp = json.dumps({k: v[-1] for k, v in json.loads(resp).items()}) if resp.strip() != "{}" else "{}"
                cart, resp = cart.replace("</", "<\\/"), resp.replace("</", "<\\/")   # texto da IA não fecha o <script>
                pag = PAGINA.replace("__CARTOES__", cart).replace("__RESPOSTAS__", resp)
                return self._envia(200, pag.encode(), "text/html; charset=utf-8")
            m = re.fullmatch(r"/(m\d+\.mp4)", self.path)
            if not m or not (rev / m.group(1)).exists():
                return self._envia(404, b"nao encontrado", "text/plain")
            f = rev / m.group(1)
            tam = f.stat().st_size
            rg = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if rg:                                                   # Safari exige pedidos por intervalo
                a = int(rg.group(1) or 0); z = int(rg.group(2)) if rg.group(2) else tam - 1
                z = min(z, tam - 1)
                with open(f, "rb") as fh:
                    fh.seek(a); corpo = fh.read(z - a + 1)
                return self._envia(206, corpo, "video/mp4", {"Content-Range": f"bytes {a}-{z}/{tam}",
                                                             "Accept-Ranges": "bytes"})
            return self._envia(200, f.read_bytes(), "video/mp4", {"Accept-Ranges": "bytes"})

        def do_POST(self):
            if self.path != "/resposta":
                return self._envia(404, b"", "text/plain")
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if d.get("decisao") not in ("APROVAR", "REJEITAR", "AJUSTAR CONTEXTO") or not re.fullmatch(r"m\d+", d.get("id", "")):
                return self._envia(400, b"", "text/plain")
            todas = json.loads(resp_f.read_text(encoding="utf-8")) if resp_f.exists() else {}
            todas.setdefault(d["id"], []).append({"decisao": d["decisao"], "comentario": d.get("comentario", "")[:2000],
                                                  "quando": time.strftime("%Y-%m-%d %H:%M:%S")})
            resp_f.write_text(json.dumps(todas, ensure_ascii=False, indent=1), encoding="utf-8")
            return self._envia(200, b"ok", "text/plain")

    srv = ThreadingHTTPServer(("127.0.0.1", porta), H)
    url = f"http://127.0.0.1:{porta}"
    print(f"Revisão aberta em {url}  (Ctrl+C para fechar). Respostas em {resp_f}", flush=True)
    if abrir:
        webbrowser.open(url)
    srv.serve_forever()


if __name__ == "__main__":
    servir(Path(sys.argv[1]).resolve(), abrir="--nao-abrir" not in sys.argv)
