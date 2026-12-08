"""Linha de comando do motor CLIPØ.

Exemplos:
  clipo verificar
  clipo analisar 01_Lives/teste.mp4 --teste 180
  clipo analisar "https://youtu.be/XXXX" --autorizado
  clipo youtube "https://youtu.be/XXXX"
  clipo webcam 02_Cortes_IA/<pasta> --definir 1500 40 400 225
  clipo revisar 02_Cortes_IA/<pasta> c01 --aprovar --inicio 61 --fim 92
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .config import CORTES_IA_DIR, AnalysisConfig, bin_path


def _dir(p: str) -> Path:
    d = Path(p)
    if not d.exists():
        d = CORTES_IA_DIR / p
    if not (d / "cortes.json").exists():
        sys.exit(f"Pasta de análise inválida: {p}")
    return d


def cmd_verificar(_):
    ok = True
    for b in ("ffmpeg", "ffprobe"):
        try:
            v = subprocess.run([bin_path(b), "-version"], capture_output=True, text=True).stdout.split("\n")[0]
            print(f"✅ {b}: {v}")
        except Exception as e:
            ok = False
            print(f"❌ {b}: {e}")
    try:
        conf = subprocess.run([bin_path("ffmpeg"), "-hide_banner", "-buildconf"], capture_output=True, text=True).stdout
        for feat in ("libass", "videotoolbox", "libx264", "libfreetype"):
            has = feat in conf
            ok &= has or feat == "libfreetype"
            print(f"{'✅' if has else '❌'} ffmpeg com {feat}")
    except Exception:
        pass
    for mod in ("numpy", "cv2", "scenedetect", "librosa", "soundfile", "mlx_whisper", "yt_dlp"):
        try:
            m = __import__(mod)
            print(f"✅ {mod} {getattr(m, '__version__', '')}")
        except Exception as e:
            ok = False
            print(f"❌ {mod}: {e}")
    try:
        import mlx.core as mx
        print(f"✅ MLX dispositivo: {mx.default_device()}")
    except Exception as e:
        ok = False
        print(f"❌ MLX: {e}")
    sys.exit(0 if ok else 1)


def cmd_analisar(a):
    from .ingest import LiveEmAndamento
    from .pipeline import ResultadoProtegido, analyze

    from .config import aplicar_perfil

    cfg = aplicar_perfil(AnalysisConfig(limit_seconds=a.teste, altura_max_download=a.qualidade), a.perfil)
    if a.max_cortes is not None:
        cfg.max_candidates = a.max_cortes
    if a.modelo:
        cfg.whisper_model = a.modelo
    try:
        out = analyze(a.fonte, cfg, autorizado=a.autorizado, rotulo=a.rotulo, sobrescrever=a.sobrescrever)
    except LiveEmAndamento as e:
        sys.exit(f"⏳ {e}")
    except PermissionError as e:
        sys.exit(f"🔒 {e}")
    except ResultadoProtegido as e:
        sys.exit(f"🛡️ {e}")
    print((out / "relatorio.md").read_text())


def cmd_youtube(a):
    from .ingest import LIVE_MSG, youtube_status

    st = youtube_status(a.url)
    print(json.dumps(st, ensure_ascii=False, indent=1))
    if st["live_status"] in ("is_live", "is_upcoming", "post_live"):
        print(LIVE_MSG)


def cmd_webcam(a):
    from .webcam import manual_webcam, save_preview

    d = _dir(a.pasta)
    analise = json.loads((d / "analise.json").read_text())
    v = analise["video"]
    if a.definir:
        cam = manual_webcam(*a.definir, width=v["width"], height=v["height"])
    elif a.auto:
        (d / "webcam.json").unlink(missing_ok=True)
        print("Webcam volta para detecção automática na próxima análise.")
        return
    else:
        print((d / "webcam.json").read_text())
        return
    (d / "webcam.json").write_text(json.dumps(cam, ensure_ascii=False, indent=1))
    save_preview(v["path"], analise["duracao_analisada"] / 2, cam, d / "webcam_preview.jpg", v["width"], v["height"])
    print(f"Webcam salva: {cam}. Rode 'clipo analisar' de novo para recalcular (usa cache, é rápido).")


def cmd_revisar(a):
    from .pipeline import review

    status = "aprovado" if a.aprovar else "rejeitado" if a.rejeitar else "pendente" if a.pendente else None
    c = review(_dir(a.pasta), a.id, status, a.inicio, a.fim, a.nota)
    print(json.dumps(c, ensure_ascii=False, indent=1))


def cmd_renderizar(a):
    from pathlib import Path as _P

    from .config import ROOT
    from .ingest import probe
    from .render import render_clip

    d = _dir(a.pasta)
    analise = json.loads((d / "analise.json").read_text())
    corte = next((c for c in json.loads((d / "cortes.json").read_text()) if c["id"] == a.id), None)
    if corte is None:
        raise SystemExit(f"Corte {a.id} não existe em {d}.")
    info = probe(_P(analise["video"]["path"]), analise["video"]["source"])
    tr = json.loads((d / "transcricao.json").read_text())
    plano = json.loads(_P(a.plano).read_text()) if a.plano else None
    out = _P(a.saida) if a.saida else ROOT / "03_Para_Editar" / d.name / f"{a.id}-vertical.mp4"
    r = render_clip(info, tr, corte["inicio"], corte["fim"], out, plano)
    print(f"Pronto: {r['mp4']} ({r['duracao']:.1f} s, {len(r['plano'])} cenas)")


def cmd_live(a):
    from .avaliacao import parse_tempo
    from . import live

    if a.acao == "status":
        print(json.dumps(live.status(a.url, a.cookies), ensure_ascii=False, indent=1))
        return
    if not a.autorizado:
        sys.exit("🔒 Confirme a autorização de uso do conteúdo com --autorizado.")
    if not (a.inicio and a.fim and a.saida):
        sys.exit("capturar precisa de --inicio, --fim e --saida.")
    out = live.capturar(a.url, parse_tempo(a.inicio), parse_tempo(a.fim), Path(a.saida), a.qualidade, a.cookies)
    print(f"Pronto: {out}")


def cmd_publicar(a):
    from datetime import datetime, timezone

    from . import publicacao as pub

    reg = pub.Registro()
    agora = datetime.now(timezone.utc)
    if a.acao == "aprovar":
        if not (a.mp4 and a.gancho and a.resumo):
            sys.exit("aprovar precisa de: <mp4> --gancho ... --resumo ...")
        meta = pub.gerar_metadados(gancho=a.gancho, resumo=a.resumo, streamer=a.streamer,
                                   canal_original=a.canal, extras=tuple(a.extras or ()))
        print(json.dumps(meta, ensure_ascii=False, indent=1))
        chave = reg.aprovar(Path(a.mp4), meta, publicado_manual=a.publicado_manual, youtube_id=a.youtube_id)
        print(f"Registrado ({chave[:12]}).")
    elif a.acao == "planejar":
        for k, t in reg.planejar(agora):
            print(f"{k[:12]} → {t.astimezone(pub.FUSO):%d/%m %H:%M} (Brasília)")
    elif a.acao == "fila":
        for k, it in sorted(reg.carregar()["itens"].items(), key=lambda kv: kv[1]["publish_at"] or "9999"):
            quando = (datetime.fromisoformat(it["publish_at"]).astimezone(pub.FUSO).strftime("%d/%m %H:%M")
                      if it["publish_at"] else "—")
            print(f"{it['estado']:16} {quando:12} {it.get('youtube_id') or '':12} {it['titulo']}")
    elif a.acao == "processar":
        cliente = pub.ClienteGoogle() if a.confirmar else None
        for linha in pub.processar(reg, cliente, agora, confirmar=a.confirmar, limite=a.limite):
            print(linha)
    elif a.acao == "conectar":
        pub.ClienteGoogle(autorizar_se_preciso=True)
        print("Conta conectada (token salvo em .clipo/publicacao/token.json).")


def cmd_armazenamento(a):
    from . import armazenamento as arm

    r = arm.varrer()
    arm.registrar(r)
    print(f"Disco: {r['disco']['livre_gb']} GB livres de {r['disco']['total_gb']} GB — alerta: {r['disco']['alerta']}")
    print("Por categoria (GB):", r["por_categoria_gb"])
    print(f"Poderia ser liberado no futuro (com sua aprovação): {r['estimativa_recuperavel_gb']} GB — NADA foi apagado.")
    for i in r["itens_recuperaveis"][: a.top]:
        print(f"  {i['mb']:8.1f} MB  {i['categoria']:13} {i['caminho']}")


def cmd_radar(a):
    from . import radar

    if a.acao == "fotografar":
        for nome, canal in radar.fontes_ativas(radar.carregar_criadores()):
            itens = radar.coletar(canal["url"], 200 if canal.get("plataforma") == "kick" else 30)
            radar.fotografar(itens, nome, canal["url"])
            print(f"{nome}: {len(itens)} itens ({canal['url']})")
    else:
        t = radar.tendencia()
        med = sorted(((i, x) for i, x in t.items() if x["crescimento_medido_vph"] is not None),
                     key=lambda kv: -kv[1]["crescimento_medido_vph"])
        print(f"{len(t)} itens; {len(med)} com crescimento MEDIDO (2+ fotografias ≥10 min).")
        for i, x in med[: a.top]:
            print(f"  {x['crescimento_medido_vph']:8.1f} views/h  (total {x['views_total']})  {i}")


def cmd_gabarito(a):
    from . import avaliacao as av

    d = _dir(a.pasta)
    if a.acao == "preparar":
        versoes = [_dir(v) for v in (a.versoes or [a.pasta])]
        g = av.preparar(d, versoes, previas=not a.sem_previas)
        pend = [it["id"] for it in g["itens"] if not it.get("avaliacao")]
        print(f"Gabarito: {d / 'gabarito.json'} — {len(g['itens'])} itens, {len(pend)} para avaliar.")
        if not a.sem_previas:
            print(f"Prévias para assistir: {d / 'avaliacao'}/<id>.mp4")
    elif a.acao == "marcar":
        it = av.marcar(d, a.id, a.nota, a.motivo, a.bordas, a.comentario)
        print(f"{it['id']} ({av.fmt(it['inicio'])}–{av.fmt(it['fim'])}): {it['avaliacao']} {it['motivos']}")
    elif a.acao == "momento":
        m = av.adicionar_momento(d, av.parse_tempo(a.inicio), av.parse_tempo(a.fim), a.nota)
        print(f"Momento registrado: {av.fmt(m['inicio'])}–{av.fmt(m['fim'])}")
    else:  # listar
        g = av.carregar_gabarito(d)
        for it in sorted(g["itens"], key=lambda x: x["id"]):
            print(f"{it['id']}  {av.fmt(it['inicio'])}–{av.fmt(it['fim'])}  {it.get('avaliacao') or 'PENDENTE':8s} "
                  f"{' '.join(it.get('motivos') or [])}  | {it['trecho'][:70]}")
        print(f"Motivos sugeridos: {', '.join(av.MOTIVOS_SUGERIDOS)}")


def cmd_avaliar(a):
    from . import avaliacao as av

    d = _dir(a.pasta)
    versoes = [_dir(v) for v in (a.versoes or [a.pasta])]
    txt = av.relatorio(d, versoes)
    (d / "avaliacao.md").write_text(txt)
    print(txt)
    print(f"Salvo em {d / 'avaliacao.md'}")


DELEGADOS = {"entregar": "clipo.entrega", "qc": "clipo.qualidade"}


def main(argv=None):
    import sys
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in DELEGADOS:          # repassa tudo (inclusive --help) ao módulo
        return __import__(DELEGADOS[argv[0]], fromlist=["main"]).main(argv[1:])
    p = argparse.ArgumentParser(prog="clipo", description="Motor de análise CLIPØ")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("verificar", help="testa FFmpeg, Python e dependências").set_defaults(fn=cmd_verificar)

    s = sub.add_parser("analisar", help="analisa arquivo local ou link do YouTube")
    s.add_argument("fonte")
    s.add_argument("--teste", type=float, metavar="SEGUNDOS", help="analisa só os primeiros N segundos")
    s.add_argument("--autorizado", action="store_true", help="confirmo que o vídeo é meu ou autorizado")
    s.add_argument("--modelo", help="modelo Whisper (padrão: large-v3-turbo)")
    s.add_argument("--max-cortes", type=int, default=None, help="padrão: 15 (curto) / 30 (gta6)")
    s.add_argument("--perfil", default="curto", choices=["curto", "gta6"],
                   help="curto = 15–60 s (original); gta6 = 60–90 s, até 120 s, em arcos")
    s.add_argument("--rotulo", help="sufixo da pasta de saída (para não sobrescrever testes anteriores)")
    s.add_argument("--sobrescrever", action="store_true", help="permite gravar por cima de outra versão")
    s.add_argument("--qualidade", type=int, default=1080, choices=[720, 1080, 1440, 2160],
                   help="links: resolução máxima a baixar (padrão 1080)")
    s.set_defaults(fn=cmd_analisar)

    s = sub.add_parser("youtube", help="consulta status de um link (ao vivo, VOD…) sem baixar")
    s.add_argument("url")
    s.set_defaults(fn=cmd_youtube)

    s = sub.add_parser("live", help="live em andamento: status e captura de UM bloco (DVR), sem baixar tudo")
    s.add_argument("acao", choices=["status", "capturar"])
    s.add_argument("url")
    s.add_argument("--inicio", help="posição na live (ex.: 1:30:00)"); s.add_argument("--fim")
    s.add_argument("--saida", help="arquivo .mp4 novo (nunca sobrescreve)")
    s.add_argument("--qualidade", type=int, default=1440, choices=[720, 1080, 1440, 2160])
    s.add_argument("--cookies", default="chrome", help="navegador com a sessão (lives com restrição de idade)")
    s.add_argument("--autorizado", action="store_true", help="confirmo que o uso é autorizado")
    s.set_defaults(fn=cmd_live)

    s = sub.add_parser("publicar", help="YouTube Shorts: fila, metadados e agendamento (envio só com --confirmar)")
    s.add_argument("acao", choices=["aprovar", "planejar", "fila", "processar", "conectar"])
    s.add_argument("mp4", nargs="?")
    s.add_argument("--gancho", help="aprovar: frase/situação real do corte (vira o título)")
    s.add_argument("--resumo", help="aprovar: 1–2 frases sobre o que acontece")
    s.add_argument("--streamer", default="Tony"); s.add_argument("--canal", default="youtube.com/@tonyboyoficial")
    s.add_argument("--extras", nargs="*", help="hashtags extras (sem #)")
    s.add_argument("--publicado-manual", action="store_true", help="registrar vídeo já postado (nunca reenvia)")
    s.add_argument("--youtube-id")
    s.add_argument("--limite", type=int, default=5)
    s.add_argument("--confirmar", action="store_true", help="processar: ENVIA de verdade (privado + agendamento)")
    s.set_defaults(fn=cmd_publicar)

    s = sub.add_parser("armazenamento", help="diagnóstico de espaço (NÃO apaga nada)")
    s.add_argument("--top", type=int, default=15)
    s.set_defaults(fn=cmd_armazenamento)

    s = sub.add_parser("radar", help="radar multicriador: fotografar metadados / ver tendência medida")
    s.add_argument("acao", choices=["fotografar", "tendencia"])
    s.add_argument("--top", type=int, default=15)
    s.set_defaults(fn=cmd_radar)

    s = sub.add_parser("webcam", help="mostra ou define manualmente a posição da webcam")
    s.add_argument("pasta")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--definir", nargs=4, type=float, metavar=("X", "Y", "L", "A"),
                   help="em pixels do vídeo original ou valores 0–1")
    g.add_argument("--auto", action="store_true", help="volta para detecção automática")
    s.set_defaults(fn=cmd_webcam)

    s = sub.add_parser("revisar", help="aprova/rejeita/ajusta um corte")
    s.add_argument("pasta"); s.add_argument("id")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--aprovar", action="store_true")
    g.add_argument("--rejeitar", action="store_true")
    g.add_argument("--pendente", action="store_true")
    s.add_argument("--inicio", type=float); s.add_argument("--fim", type=float)
    s.add_argument("--nota")
    s.set_defaults(fn=cmd_revisar)

    s = sub.add_parser("renderizar", help="Fase 2 (teste): gera UM corte vertical 1080×1920")
    s.add_argument("pasta"); s.add_argument("id")
    s.add_argument("--plano", help="JSON com o layout por cena (conferido); sem ele, planeja automaticamente")
    s.add_argument("--saida", help="MP4 de saída (padrão: 03_Para_Editar/<pasta>/<id>-vertical.mp4)")
    s.set_defaults(fn=cmd_renderizar)

    s = sub.add_parser("gabarito", help="Etapa 0: avaliação humana às cegas dos cortes")
    s.add_argument("acao", choices=["preparar", "marcar", "momento", "listar"])
    s.add_argument("pasta")
    s.add_argument("id", nargs="?", help="marcar: id do item (m01…)")
    s.add_argument("nota", nargs="?", choices=["bom", "medio", "ruim"])
    s.add_argument("--versoes", nargs="+", help="preparar: pastas de resultados a juntar (às cegas)")
    s.add_argument("--sem-previas", action="store_true")
    s.add_argument("--motivo", nargs="*", help="ex.: engracado inesperado so_gritaria sem_contexto…")
    s.add_argument("--bordas", choices=["ok", "inicio", "fim", "ambas"], help="problema percebido nas bordas")
    s.add_argument("--comentario")
    s.add_argument("--inicio", help="momento: início (ex.: 2:15)"); s.add_argument("--fim", help="momento: fim")
    s.set_defaults(fn=cmd_gabarito)

    s = sub.add_parser("avaliar", help="Etapa 0: métricas automáticas + humanas por versão")
    s.add_argument("pasta", help="pasta com o gabarito.json")
    s.add_argument("--versoes", nargs="+", help="pastas de resultados a comparar")
    s.set_defaults(fn=cmd_avaliar)

    # Entrega final e controle de qualidade: repassam os argumentos aos módulos (mesma sintaxe de python -m)
    sub.add_parser("entregar", add_help=False,
                       help="render limpo → marca d'água (FFmpeg, etapa única) → controle de qualidade → MP4 final")
    sub.add_parser("qc", add_help=False, help="controle de qualidade obrigatório de um vídeo pronto")

    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
