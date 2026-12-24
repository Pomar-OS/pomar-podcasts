#!/usr/bin/env python3
"""Programas de amostra para os testes e as capturas: feeds locais (RSS 2.0 com itunes/podcast/psc e Atom),
capas desenhadas aqui, áudio WAV gerado e capítulos JSON, servidos por um http.server em 127.0.0.1 com
ETag/Last-Modified (respostas 304) e uma busca falsa no formato da API do iTunes.

Uso: python3 amostra.py PASTA [PORTA]      (gera e serve; imprime as URLs dos feeds)
"""
import email.utils
import hashlib
import json
import math
import os
import struct
import sys
import threading
import time
import wave
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from xml.sax.saxutils import escape

DIA = 86400
PROGRAMAS = [
    {'arq': 'cafe.xml', 'titulo': 'Café com Código', 'autor': 'Estúdio Pomar', 'cat': 'Tecnologia',
     'cores': ('#2b5876', '#4e4376'), 'forma': 'ondas',
     'desc': 'Conversas sem pressa sobre software livre, programação e o computador que dura. Um episódio por semana, '
             'com convidados e muita história de bastidor.',
     'eps': [('Por que o Linux ainda roda no meu Mac de 2011', 52 * 60, 1, True),
             ('Python sem medo: do script ao aplicativo', 47 * 60, 8, False),
             ('Terminal para quem tem medo de terminal', 38 * 60, 15, False),
             ('Backups que funcionam de verdade', 61 * 60, 22, False),
             ('O que é um feed RSS e por que ele não morreu', 29 * 60, 29, False),
             ('Teclados, atalhos e produtividade', 44 * 60, 36, False),
             ('Episódio zero: apresentação', 12 * 60, 43, False)]},
    {'arq': 'historias.atom', 'titulo': 'Histórias do Pomar', 'autor': 'Rádio Quintal', 'cat': 'História',
     'cores': ('#f7971e', '#c0392b'), 'forma': 'sol', 'atom': True,
     'desc': 'Pequenas histórias de cidades do interior, contadas por quem viveu. Atom, para testar o leitor.',
     'eps': [('A feira de domingo', 24 * 60, 2, False), ('O trem que parou de passar', 31 * 60, 9, False),
             ('Cartas que nunca chegaram', 27 * 60, 16, False)]},
    {'arq': 'ciencia.xml', 'titulo': 'Ciência em Cinco Minutos', 'autor': 'Laboratório Aberto', 'cat': 'Ciência',
     'cores': ('#11998e', '#38ef7d'), 'forma': 'atomo',
     'desc': 'Uma pergunta, cinco minutos, uma resposta. Ciência explicada sem complicação, de segunda a sexta.',
     'eps': [('Por que o céu é azul?', 5 * 60, 0, False), ('Como funciona a memória do computador', 6 * 60, 3, False),
             ('O que é um buraco negro', 5 * 60 + 30, 4, False), ('A física da bicicleta', 4 * 60 + 50, 5, False),
             ('Por que o pão cresce', 5 * 60 + 10, 6, False)]},
    {'arq': 'jazz.xml', 'titulo': 'Noites de Jazz', 'autor': 'Clube da Vitrola', 'cat': 'Música',
     'cores': ('#141e30', '#243b55'), 'forma': 'disco',
     'desc': 'Discos clássicos e novos nomes do jazz brasileiro e internacional, com comentários de quem coleciona.',
     'eps': [('Os grandes discos de 1959', 58 * 60, 4, False), ('Bossa nova e o jazz da costa oeste', 63 * 60, 11, False)]},
    {'arq': 'horta.xml', 'titulo': 'Horta na Varanda', 'autor': 'Ana e Beto', 'cat': 'Casa e Jardim',
     'cores': ('#56ab2f', '#a8e063'), 'forma': 'folha',
     'desc': 'Como plantar temperos, verduras e frutas em pouco espaço.',
     'eps': [('Manjericão que não morre', 21 * 60, 7, False), ('Composteira de apartamento', 26 * 60, 14, False)]},
]


def gerar_wav(caminho, seg=3, freq=440):
    """Tom baixo; até 3 s em 16 bits/8 kHz (testes), mais longo em 8 bits/2 kHz (capturas, ~2 KB/s)."""
    taxa, largura = (8000, 2) if seg <= 3 else (2000, 1)
    um = b''.join(struct.pack('<h', int(1200 * math.sin(2 * math.pi * freq * k / taxa))) if largura == 2 else
                  bytes([128 + int(6 * math.sin(2 * math.pi * 220 * k / taxa))]) for k in range(taxa))
    with wave.open(caminho, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(largura)
        w.setframerate(taxa)
        for _ in range(seg):
            w.writeframes(um)


def gerar_capa(caminho, prog, tam=600):
    """Capa abstrata desenhada com o Qt (precisa de uma QGuiApplication)."""
    from PyQt5.QtCore import QPointF, QRectF, Qt
    from PyQt5.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPen
    img = QImage(tam, tam, QImage.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, tam, tam)
    g.setColorAt(0, QColor(prog['cores'][0]))
    g.setColorAt(1, QColor(prog['cores'][1]))
    p.fillRect(0, 0, tam, tam, g)
    branco = QColor(255, 255, 255, 60)
    c = QPointF(tam * 0.5, tam * 0.40)
    forma = prog['forma']
    if forma == 'ondas':
        p.setPen(QPen(QColor(255, 255, 255, 90), tam * 0.02))
        for k in range(5):
            r = tam * (0.08 + 0.07 * k)
            p.drawArc(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), 30 * 16, 120 * 16)
            p.drawArc(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), 210 * 16, 120 * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 200))
        p.drawEllipse(c, tam * 0.05, tam * 0.05)
    elif forma == 'sol':
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 70))
        p.drawEllipse(c, tam * 0.22, tam * 0.22)
        p.setBrush(QColor(255, 240, 200, 200))
        p.drawEllipse(c, tam * 0.14, tam * 0.14)
        p.setBrush(QColor(0, 0, 0, 50))
        p.drawRect(QRectF(0, tam * 0.52, tam, tam * 0.5))
    elif forma == 'atomo':
        p.setPen(QPen(QColor(255, 255, 255, 170), tam * 0.012))
        p.setBrush(Qt.NoBrush)
        for ang in (0, 60, 120):
            p.save()
            p.translate(c)
            p.rotate(ang)
            p.drawEllipse(QPointF(0, 0), tam * 0.26, tam * 0.09)
            p.restore()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 230))
        p.drawEllipse(c, tam * 0.035, tam * 0.035)
    elif forma == 'disco':
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(10, 10, 12))
        p.drawEllipse(c, tam * 0.25, tam * 0.25)
        p.setPen(QPen(QColor(255, 255, 255, 25), 2))
        for k in range(8):
            p.drawEllipse(c, tam * (0.1 + 0.018 * k), tam * (0.1 + 0.018 * k))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#e0a33c'))
        p.drawEllipse(c, tam * 0.07, tam * 0.07)
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 170))
        p.save()
        p.translate(c)
        p.rotate(-35)
        p.drawEllipse(QPointF(0, 0), tam * 0.2, tam * 0.09)
        p.restore()
        p.setBrush(branco)
        p.drawEllipse(QPointF(tam * 0.8, tam * 0.15), tam * 0.12, tam * 0.12)
    p.setPen(QColor(255, 255, 255))
    f = QFont()
    f.setPixelSize(int(tam * 0.085))
    f.setBold(True)
    p.setFont(f)
    p.drawText(QRectF(tam * 0.07, tam * 0.66, tam * 0.86, tam * 0.24), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
               prog['titulo'])
    f.setPixelSize(int(tam * 0.04))
    f.setBold(False)
    p.setFont(f)
    p.setPen(QColor(255, 255, 255, 200))
    p.drawText(QRectF(tam * 0.07, tam * 0.9, tam * 0.86, tam * 0.06), Qt.AlignLeft, prog['autor'].upper())
    p.end()
    img.save(caminho)


def _rss(prog, base, agora):
    itens = []
    for k, (titulo, dur, dias, caps) in enumerate(prog['eps']):
        n = len(prog['eps']) - k
        data = email.utils.formatdate(agora - dias * DIA - 3600 * 5, usegmt=True)
        extra = ''
        if caps:
            extra += f'<podcast:chapters url="{base}/capitulos-{n}.json" type="application/json+chapters"/>'
        if k == 1:
            extra += ('<psc:chapters version="1.2"><psc:chapter start="00:00:00" title="Abertura"/>'
                      '<psc:chapter start="00:01:30.5" title="O tema do dia"/>'
                      '<psc:chapter start="00:40:00" title="Perguntas dos ouvintes"/></psc:chapters>')
        desc = escape(f'<p>Neste episódio: {titulo.lower()}. {prog["desc"]}</p><p>Links e notas no site.</p>')
        itens.append(f"""
    <item>
      <title>{escape(titulo)}</title>
      <guid isPermaLink="false">{prog['arq']}-{n}</guid>
      <pubDate>{data}</pubDate>
      <link>{base}/ep/{n}</link>
      <description>{desc}</description>
      <enclosure url="{base}/audio.wav?ep={prog['arq']}-{n}" type="audio/wav" length="48044"/>
      <itunes:duration>{dur // 3600}:{dur // 60 % 60:02d}:{dur % 60:02d}</itunes:duration>
      <itunes:episode>{n}</itunes:episode>
      <itunes:episodeType>{'trailer' if titulo.startswith('Episódio zero') else 'full'}</itunes:episodeType>
      {extra}
    </item>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"
     xmlns:podcast="https://podcastindex.org/namespace/1.0" xmlns:psc="http://podlove.org/simple-chapters"
     xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>{escape(prog['titulo'])}</title>
    <link>{base}/</link>
    <language>pt-br</language>
    <description>{escape(prog['desc'])}</description>
    <itunes:author>{escape(prog['autor'])}</itunes:author>
    <itunes:image href="{base}/{prog['arq']}.png"/>
    <itunes:category text="{escape(prog['cat'])}"/>
    {''.join(itens)}
  </channel>
</rss>
"""


def _atom(prog, base, agora):
    ents = []
    for k, (titulo, dur, dias, _c) in enumerate(prog['eps']):
        n = len(prog['eps']) - k
        quando = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(agora - dias * DIA - 7200))
        ents.append(f"""
  <entry>
    <title>{escape(titulo)}</title>
    <id>urn:pomar:{prog['arq']}:{n}</id>
    <published>{quando}</published>
    <updated>{quando}</updated>
    <summary>{escape(f'Episódio {n}: {titulo}. ' + prog['desc'])}</summary>
    <link rel="alternate" href="{base}/ep/{n}"/>
    <link rel="enclosure" href="{base}/audio.wav?ep={prog['arq']}-{n}" type="audio/wav" length="48044"/>
    <itunes:duration>{dur}</itunes:duration>
  </entry>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <title>{escape(prog['titulo'])}</title>
  <subtitle>{escape(prog['desc'])}</subtitle>
  <author><name>{escape(prog['autor'])}</name></author>
  <logo>{base}/{prog['arq']}.png</logo>
  <link rel="alternate" href="{base}/"/>
  <id>urn:pomar:{prog['arq']}</id>
  <updated>{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(agora))}</updated>
  {''.join(ents)}
</feed>
"""


def gerar(pasta, base, capas=True, agora=None, seg_audio=3):
    """Escreve feeds, capas, áudio e capítulos em pasta; devolve as URLs dos feeds."""
    os.makedirs(pasta, exist_ok=True)
    agora = agora or time.time()
    gerar_wav(os.path.join(pasta, 'audio.wav'), seg_audio)
    urls = []
    for prog in PROGRAMAS:
        texto = _atom(prog, base, agora) if prog.get('atom') else _rss(prog, base, agora)
        with open(os.path.join(pasta, prog['arq']), 'w', encoding='utf-8') as f:
            f.write(texto)
        if capas:
            gerar_capa(os.path.join(pasta, prog['arq'] + '.png'), prog)
        urls.append(f'{base}/{prog["arq"]}')
    caps = {'version': '1.2.0', 'chapters': [
        {'startTime': 0, 'title': 'Abertura'}, {'startTime': 95, 'title': 'Um MacBook de 2011 em 2026'},
        {'startTime': 600, 'title': 'Escolhendo a distribuição'}, {'startTime': 1500, 'title': 'A placa de vídeo'},
        {'startTime': 2400, 'title': 'Deixando com cara de Mac'}, {'startTime': 2900, 'title': 'Recados'},
        {'startTime': 3000, 'title': 'oculto', 'toc': False}]}
    with open(os.path.join(pasta, f'capitulos-{len(PROGRAMAS[0]["eps"])}.json'), 'w') as f:
        json.dump(caps, f)
    busca = {'resultCount': 3, 'results': [
        {'collectionName': p['titulo'], 'artistName': p['autor'], 'feedUrl': f'{base}/{p["arq"]}',
         'artworkUrl600': f'{base}/{p["arq"]}.png', 'primaryGenreName': p['cat'], 'trackCount': len(p['eps'])}
        for p in PROGRAMAS]}
    with open(os.path.join(pasta, 'busca.json'), 'w') as f:
        json.dump(busca, f, ensure_ascii=False)
    return urls


class Servidor(SimpleHTTPRequestHandler):
    """Arquivos da pasta com ETag e Last-Modified; /busca devolve busca.json. Conta os pedidos."""
    pedidos = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        caminho = 'busca.json' if u.path == '/busca' else u.path.lstrip('/')
        arq = os.path.join(self.directory, caminho)
        if not os.path.isfile(arq):
            self.send_error(404)
            Servidor.pedidos.append((u.path, 404))
            return
        st = os.stat(arq)
        etag = '"' + hashlib.md5(f'{st.st_mtime_ns}-{st.st_size}'.encode()).hexdigest()[:12] + '"'
        mod = email.utils.formatdate(st.st_mtime, usegmt=True)
        if self.headers.get('If-None-Match') == etag or (not self.headers.get('If-None-Match') and
                                                         self.headers.get('If-Modified-Since') == mod):
            self.send_response(304)
            self.send_header('ETag', etag)
            self.end_headers()
            Servidor.pedidos.append((u.path, 304))
            return
        with open(arq, 'rb') as f:
            dados = f.read()
        faixa = self.headers.get('Range', '')
        inicio, total = 0, len(dados)
        if faixa.startswith('bytes='):             # o tocador busca por Range (como nos servidores de podcast)
            a, _, b = faixa[6:].split(',')[0].partition('-')
            inicio = int(a or 0)
            fim = min(total - 1, int(b) if b else total - 1)
            dados = dados[inicio:fim + 1]
            self.send_response(206)
            self.send_header('Content-Range', f'bytes {inicio}-{fim}/{total}')
        else:
            self.send_response(200)
        self.send_header('Accept-Ranges', 'bytes')
        tipo = {'.xml': 'application/rss+xml', '.atom': 'application/atom+xml', '.png': 'image/png',
                '.wav': 'audio/wav', '.json': 'application/json'}.get(os.path.splitext(arq)[1], 'text/plain')
        self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(dados)))
        self.send_header('ETag', etag)
        self.send_header('Last-Modified', mod)
        self.end_headers()
        self.wfile.write(dados)
        Servidor.pedidos.append((u.path, 200))


def servir(pasta, porta=0):
    """Liga o servidor em 127.0.0.1 numa thread; devolve (servidor, url_base)."""
    def fabrica(*a, **k):
        return Servidor(*a, directory=pasta, **k)
    s = ThreadingHTTPServer(('127.0.0.1', porta), fabrica)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f'http://127.0.0.1:{s.server_address[1]}'


if __name__ == '__main__':
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PyQt5.QtGui import QGuiApplication
    app = QGuiApplication(sys.argv)
    pasta = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else 'amostra-podcasts')
    s, base = servir(pasta, int(sys.argv[2]) if len(sys.argv) > 2 else 8765)
    for u in gerar(pasta, base, seg_audio=52 * 60):     # áudio do tamanho do episódio, para as capturas
        print(u, flush=True)
    print(f'servindo {pasta} em {base} (Ctrl+C para sair)', flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        s.shutdown()
