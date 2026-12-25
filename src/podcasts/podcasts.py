#!/usr/bin/env python3
"""Podcasts do Pomar OS: ouvir e seguir programas, no jeito do app de podcasts do macOS (desenho próprio).

- Barra de cima: −15 s, reproduzir, +30 s; visor no centro (capa, episódio, programa — capítulo, progresso clicável
  com as marcas dos capítulos); velocidade (0,5–3×), timer de sono, volume do app, Capítulos e A Seguir.
- Lateral: Buscar; Início (A Seguir), Novos (descobrir pela busca pública do iTunes); Biblioteca: Programas,
  Salvos, Baixados, Últimos Episódios.
- Página do programa: capa, descrição, Seguir, episódios com data, duração, reproduzido, anel de progresso e
  botão de baixar. Opções por programa: manter os N mais recentes e baixar episódios novos.
- Seguir por URL (RSS ou Atom), importar e exportar OPML. Atualiza ao abrir e a cada hora (GET condicional).
- Posição guardada por episódio; reproduzido aos 95%. Downloads removidos vão para a Lixeira.
- MPRIS: Central de Controle e teclas de mídia. Som pelo QtMultimedia (o mesmo motor da Música).
"""
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

_AQUI = os.path.dirname(os.path.abspath(__file__))
for _p in (os.environ.get('POMAR_PODCASTS_LIB', ''), '/usr/local/share/pomar/podcasts', _AQUI,
           os.path.join(_AQUI, '..', 'comum')):
    if _p and os.path.isdir(_p) and _p not in sys.path:
        sys.path.append(_p)
import podcasts_dados as D  # noqa: E402
try:
    import marca  # noqa: E402
except ImportError:
    marca = None

from PyQt5.QtCore import (QEvent, QFileSystemWatcher, QObject, QPoint, QPointF, QRect, QRectF, QSize,  # noqa: E402
                          QTimer, QUrl, Qt, pyqtSignal)
from PyQt5.QtGui import (QColor, QFont, QFontMetrics, QIcon, QImage, QKeySequence, QLinearGradient,  # noqa: E402
                         QPainter, QPainterPath, QPalette, QPen, QPixmap, QPolygonF)
from PyQt5.QtWidgets import (QAbstractItemView, QAction, QActionGroup, QApplication, QFileDialog,  # noqa: E402
                             QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy,
                             QStackedWidget, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

__version__ = '1.0.0'
APP_ID = 'macbook-podcasts'
COR = QColor('#e0533c')           # caqui: a cor do nosso Podcasts
CFG_DIR = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
APARENCIA = os.path.join(CFG_DIR, 'macbook-aparencia')
INTERVALO = int(os.environ.get('POMAR_PODCASTS_INTERVALO', 3600))       # atualizar a cada hora
CATEGORIAS = [('Em destaque', 'podcast brasil'), ('Notícias', 'notícias'), ('Tecnologia', 'tecnologia'),
              ('Ciência', 'ciência'), ('Humor', 'humor'), ('História', 'história'), ('Negócios', 'negócios'),
              ('Esportes', 'esportes'), ('Saúde', 'saúde'), ('Educação', 'educação'), ('Cultura', 'cultura')]
SONO = [(0, 'Desligado'), (5, '5 minutos'), (10, '10 minutos'), (15, '15 minutos'), (30, '30 minutos'),
        (45, '45 minutos'), (60, '1 hora'), (-1, 'Fim do Episódio')]


def nome_app():
    return marca.nome('podcasts', 'Podcasts') if marca else 'Podcasts'


def tema_escuro():
    v = os.environ.get('MACBOOK_APARENCIA', '').strip()
    if v in ('claro', 'escuro'):
        return v == 'escuro'
    try:
        with open(APARENCIA) as f:
            return f.read().strip() == 'escuro'
    except OSError:
        app = QApplication.instance()
        return bool(app) and app.palette().color(QPalette.Window).lightness() < 128


def cores():
    if tema_escuro():
        return {'fundo': QColor(30, 30, 32), 'lateral': QColor(38, 38, 41), 'barra': QColor(42, 42, 45),
                'texto': QColor(242, 242, 244), 'sub': QColor(156, 156, 162), 'linha': QColor(255, 255, 255, 24),
                'visor': QColor(56, 56, 60), 'sel': QColor(255, 255, 255, 28), 'pilula': QColor(255, 255, 255, 30),
                'cartao': QColor(48, 48, 52), 'escuro': True}
    return {'fundo': QColor(255, 255, 255), 'lateral': QColor(243, 242, 245), 'barra': QColor(247, 246, 248),
            'texto': QColor(28, 28, 30), 'sub': QColor(128, 128, 134), 'linha': QColor(0, 0, 0, 22),
            'visor': QColor(234, 233, 237), 'sel': QColor(0, 0, 0, 20), 'pilula': QColor(0, 0, 0, 14),
            'cartao': QColor(246, 245, 248), 'escuro': False}


def css(c):
    return f'rgba({c.red()},{c.green()},{c.blue()},{c.alpha()})'


def fonte(px, peso=QFont.Normal, base=None):
    f = QFont(base) if base else QFont()
    f.setPixelSize(px)
    f.setWeight(peso)
    return f


# ---------------------------------------------------------------- símbolos (desenhados aqui)
def simbolo(nome, cor, tam):
    px = QPixmap(tam, tam)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(tam / 24, tam / 24)
    lapis = QPen(cor, 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(lapis)
    p.setBrush(Qt.NoBrush)

    def cheio():
        p.setPen(Qt.NoPen)
        p.setBrush(cor)

    def seta_circular(sentido, numero):
        # arco de 300° com a ponta da seta; o número no meio
        p.setPen(lapis)
        if sentido < 0:
            p.drawArc(QRectF(3.5, 3.5, 17, 17), 100 * 16, -300 * 16)
            pts = [QPointF(9.0, 1.6), QPointF(12.4, 3.6), QPointF(9.2, 6.0)]
        else:
            p.drawArc(QRectF(3.5, 3.5, 17, 17), 80 * 16, 300 * 16)
            pts = [QPointF(15.0, 1.6), QPointF(11.6, 3.6), QPointF(14.8, 6.0)]
        p.setBrush(cor)
        p.setPen(QPen(cor, 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolygon(QPolygonF(pts))
        f = QFont()
        f.setPixelSize(7)
        f.setBold(True)
        p.setFont(f)
        p.setPen(cor)
        p.drawText(QRectF(4, 7.5, 16, 10), Qt.AlignCenter, numero)

    if nome == 'play':
        cheio()
        p.drawPolygon(QPolygonF([QPointF(6.5, 3.5), QPointF(20.5, 12), QPointF(6.5, 20.5)]))
    elif nome == 'pausa':
        cheio()
        p.drawRoundedRect(QRectF(5.5, 4, 4.5, 16), 1.2, 1.2)
        p.drawRoundedRect(QRectF(14, 4, 4.5, 16), 1.2, 1.2)
    elif nome == 'voltar':
        seta_circular(-1, '15')
    elif nome == 'avancar':
        seta_circular(1, '30')
    elif nome == 'fila':
        for y in (6, 12, 18):
            p.drawLine(QPointF(9, y), QPointF(21, y))
        cheio()
        p.drawPolygon(QPolygonF([QPointF(2.5, 3.5), QPointF(7, 6), QPointF(2.5, 8.5)]))
        for y in (12, 18):
            p.drawEllipse(QPointF(4.5, y), 1.4, 1.4)
    elif nome == 'capitulos':
        for y in (6, 12, 18):
            p.drawLine(QPointF(8, y), QPointF(21, y))
        f = QFont()
        f.setPixelSize(6)
        f.setBold(True)
        p.setFont(f)
        p.setPen(cor)
        for k, y in enumerate((6, 12, 18)):
            p.drawText(QRectF(0, y - 4, 6, 8), Qt.AlignCenter, str(k + 1))
    elif nome == 'lua':
        cam = QPainterPath()
        cam.addEllipse(QRectF(3.5, 3.5, 17, 17))
        corte = QPainterPath()
        corte.addEllipse(QRectF(9, 0.5, 16, 16))
        cheio()
        p.drawPath(cam.subtracted(corte))
    elif nome == 'som':
        cheio()
        cam = QPainterPath()
        cam.moveTo(3, 9)
        cam.lineTo(7, 9)
        cam.lineTo(12, 4.5)
        cam.lineTo(12, 19.5)
        cam.lineTo(7, 15)
        cam.lineTo(3, 15)
        cam.closeSubpath()
        p.drawPath(cam)
        p.setPen(lapis)
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(10, 8, 8, 8), -60 * 16, 120 * 16)
    elif nome == 'baixar':
        p.drawEllipse(QRectF(2.5, 2.5, 19, 19))
        p.drawLine(QPointF(12, 7), QPointF(12, 16))
        p.drawLine(QPointF(8.2, 12.5), QPointF(12, 16.3))
        p.drawLine(QPointF(15.8, 12.5), QPointF(12, 16.3))
    elif nome == 'baixado':
        cheio()
        p.drawEllipse(QRectF(2.5, 2.5, 19, 19))
        p.setPen(QPen(QColor(255, 255, 255), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(QPointF(12, 7), QPointF(12, 16))
        p.drawLine(QPointF(8.2, 12.5), QPointF(12, 16.3))
        p.drawLine(QPointF(15.8, 12.5), QPointF(12, 16.3))
    elif nome == 'mais':
        cheio()
        for x in (6, 12, 18):
            p.drawEllipse(QPointF(x, 12), 1.7, 1.7)
    elif nome == 'check':
        p.drawPolyline(QPolygonF([QPointF(5, 12.5), QPointF(10, 17.5), QPointF(19, 6.5)]))
    elif nome == 'mais_sinal':
        p.drawLine(QPointF(12, 5), QPointF(12, 19))
        p.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif nome == 'inicio':
        p.drawEllipse(QRectF(3, 3, 18, 18))
        cheio()
        p.drawPolygon(QPolygonF([QPointF(10, 8), QPointF(16.5, 12), QPointF(10, 16)]))
    elif nome == 'novos':
        for x, y in ((3.5, 3.5), (13, 3.5), (3.5, 13), (13, 13)):
            p.drawRoundedRect(QRectF(x, y, 7.5, 7.5), 2, 2)
    elif nome == 'programas':
        p.drawRoundedRect(QRectF(3, 7, 14, 14), 2.5, 2.5)
        p.drawLine(QPointF(7, 4), QPointF(19, 4))
        p.drawLine(QPointF(20, 4), QPointF(20, 16))
    elif nome == 'salvos':
        cam = QPainterPath()
        cam.moveTo(6.5, 3.5)
        cam.lineTo(17.5, 3.5)
        cam.lineTo(17.5, 20.5)
        cam.lineTo(12, 16)
        cam.lineTo(6.5, 20.5)
        cam.closeSubpath()
        p.drawPath(cam)
    elif nome == 'ultimos':
        p.drawEllipse(QRectF(3, 3, 18, 18))
        p.drawLine(QPointF(12, 7), QPointF(12, 12))
        p.drawLine(QPointF(12, 12), QPointF(15.5, 14))
    elif nome == 'lupa':
        p.drawEllipse(QRectF(4, 4, 12, 12))
        p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))
    elif nome == 'fones':
        p.setPen(QPen(cor, 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawArc(QRectF(4, 4, 16, 16), 0, 180 * 16)
        cheio()
        p.drawRoundedRect(QRectF(3, 12, 4.5, 8), 2, 2)
        p.drawRoundedRect(QRectF(16.5, 12, 4.5, 8), 2, 2)
    elif nome == 'parar':
        cheio()
        p.drawRoundedRect(QRectF(8, 8, 8, 8), 1.5, 1.5)
    p.end()
    return px


def anel(p, centro, raio, fracao, cor, fundo, espessura=2.0):
    """Anel de progresso (12 h e sentido horário), como o do botão de reproduzir."""
    r = QRectF(centro.x() - raio, centro.y() - raio, 2 * raio, 2 * raio)
    p.save()
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(fundo, espessura))
    p.drawEllipse(r)
    if fracao > 0:
        p.setPen(QPen(cor, espessura, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 90 * 16, -int(360 * 16 * min(1.0, fracao)))
    p.restore()


# ---------------------------------------------------------------- trabalho em segundo plano
class Trabalho(QObject):
    """Executa funções em threads e devolve o resultado na thread da tela."""
    _pronto = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.pendentes = 0
        self._pronto.connect(self._entregar)

    def fazer(self, fn, pronto=None, erro=None):
        self.pendentes += 1

        def rodar():
            try:
                r = (True, fn())
            except BaseException as e:      # noqa: BLE001 - o erro vira mensagem na tela
                r = (False, e)
            self._pronto.emit((pronto, erro, r))
        self.pool.submit(rodar)

    def _entregar(self, x):
        pronto, erro, (ok, v) = x
        self.pendentes -= 1
        if ok and pronto:
            pronto(v)
        elif not ok and erro:
            erro(v)


# ---------------------------------------------------------------- capas
class Capas(QObject):
    """Capas dos programas e episódios: cache em disco e na memória; enquanto baixa, uma capa gerada."""
    chegou = pyqtSignal(str)

    def __init__(self, trabalho):
        super().__init__()
        self.t = trabalho
        self.mem, self.cor_media, self.baixando, self.falhou = {}, {}, set(), set()

    def imagem(self, url):
        arq = D.arquivo_capa(url)
        if arq and os.path.exists(arq):
            img = QImage(arq)
            if not img.isNull():
                return img
        if url and url.startswith('file://'):
            img = QImage(QUrl(url).toLocalFile())
            if not img.isNull():
                return img
        if url and url not in self.baixando and url not in self.falhou and not url.startswith('file://'):
            self.baixando.add(url)

            def baixar():
                r = D.baixar(url, tempo=20)
                with open(arq + '.tmp', 'wb') as f:
                    f.write(r.dados)
                os.replace(arq + '.tmp', arq)
                return url

            def ok(u):
                self.baixando.discard(u)
                self.mem = {k: v for k, v in self.mem.items() if k[0] != u}
                self.chegou.emit(u)

            def falha(_e, u=url):
                self.baixando.discard(u)
                self.falhou.add(u)
            self.t.fazer(baixar, ok, falha)
        return None

    def pixmap(self, url, tam, titulo='', raio=None):
        k = (url, tam, titulo)
        if k in self.mem:
            return self.mem[k]
        img = self.imagem(url) if url else None
        px = QPixmap(tam, tam)
        px.fill(Qt.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        cam = QPainterPath()
        cam.addRoundedRect(QRectF(0, 0, tam, tam), raio if raio is not None else max(4, tam * 0.06),
                           raio if raio is not None else max(4, tam * 0.06))
        p.setClipPath(cam)
        if img is not None:
            img = img.scaled(tam, tam, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawImage(0, 0, img, (img.width() - tam) // 2, (img.height() - tam) // 2)
            if url not in self.cor_media:
                self.cor_media[url] = QColor(img.scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).pixel(0, 0))
        else:
            capa_gerada(p, tam, titulo or '?')
        p.setClipping(False)
        p.setPen(QPen(QColor(0, 0, 0, 28), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(cam)
        p.end()
        if len(self.mem) > 500:
            self.mem.clear()
        self.mem[k] = px
        return px

    def cor(self, url, titulo=''):
        if url in self.cor_media:
            return self.cor_media[url]
        self.pixmap(url, 64, titulo)
        return self.cor_media.get(url) or cor_do_titulo(titulo)


def cor_do_titulo(t):
    h = sum(ord(c) * (i + 1) for i, c in enumerate(t or '?')) % 360
    return QColor.fromHsv(h, 150, 170)


def capa_gerada(p, tam, titulo):
    """Capa para quem não tem imagem: degradê da cor do título e as iniciais."""
    base = cor_do_titulo(titulo)
    g = QLinearGradient(0, 0, tam, tam)
    g.setColorAt(0, base.lighter(130))
    g.setColorAt(1, base.darker(140))
    p.fillRect(QRectF(0, 0, tam, tam), g)
    p.drawPixmap(int(tam * 0.32), int(tam * 0.16), simbolo('fones', QColor(255, 255, 255, 70), int(tam * 0.36)))
    ini = ''.join(w[0] for w in titulo.split()[:2] if w[:1].isalnum()).upper() or '?'
    p.setPen(QColor(255, 255, 255, 235))
    p.setFont(fonte(max(8, int(tam * 0.22)), QFont.Bold))
    p.drawText(QRectF(0, tam * 0.5, tam, tam * 0.4), Qt.AlignCenter, ini)


# ---------------------------------------------------------------- som
class Tocador(QObject):
    """QMediaPlayer (o motor da Música), com velocidade. Os testes trocam por um falso."""
    posicao = pyqtSignal(int)
    duracao = pyqtSignal(int)
    tocando = pyqtSignal(bool)
    terminou = pyqtSignal()
    erro = pyqtSignal(str)

    def __init__(self, pai=None):
        super().__init__(pai)
        from PyQt5.QtMultimedia import QMediaContent, QMediaPlayer
        self._mc, self._MP = QMediaContent, QMediaPlayer
        self.p = QMediaPlayer(self)
        self.p.setNotifyInterval(250)
        self.p.positionChanged.connect(lambda v: self.posicao.emit(int(v)))
        self.p.durationChanged.connect(lambda v: self.duracao.emit(int(v)))
        self.p.stateChanged.connect(lambda s: self.tocando.emit(s == QMediaPlayer.PlayingState))
        self.p.mediaStatusChanged.connect(lambda s: self.terminou.emit() if s == QMediaPlayer.EndOfMedia else None)
        self.p.error.connect(lambda *_: self.erro.emit(self.p.errorString()))

    def abrir(self, url):
        self.p.setMedia(self._mc(QUrl.fromLocalFile(url) if url.startswith('/') else QUrl(url)))

    def tocar(self):
        self.p.play()

    def pausar(self):
        self.p.pause()

    def parar(self):
        self.p.stop()

    def buscar(self, ms):
        self.p.setPosition(int(ms))

    def pos(self):
        return int(self.p.position())

    def set_volume(self, v):
        self.p.setVolume(int(v))          # volume do app; o do sistema não é tocado

    def set_velocidade(self, v):
        self.p.setPlaybackRate(float(v))


class Controle(QObject):
    """O episódio tocando, a posição guardada, 95% = reproduzido, a fila A Seguir e o timer de sono."""
    mudou_ep = pyqtSignal(object)
    mudou_estado = pyqtSignal(bool)
    progresso = pyqtSignal(int, int)
    marcou = pyqtSignal(str)            # um episódio passou a reproduzido
    mudou_fila = pyqtSignal()
    sono_mudou = pyqtSignal()

    def __init__(self, tocador, bib):
        super().__init__()
        self.t, self.bib = tocador, bib
        self.atual = None
        self.esta_tocando = False
        self.ms, self.total = 0, 0
        self.volume = 80
        self.velocidade = bib.velocidade if bib.velocidade in D.VELOCIDADES else 1.0
        self._busca_pendente = None
        self._gravado = 0
        self.sono_min = 0               # 0 desligado, -1 fim do episódio, >0 minutos
        self.sono_fim = 0
        self.relogio_sono = QTimer(self, interval=1000)
        self.relogio_sono.timeout.connect(self._sono_tique)
        tocador.posicao.connect(self._pos)
        tocador.duracao.connect(self._dur)
        tocador.tocando.connect(self._estado)
        tocador.terminou.connect(self._fim)
        tocador.set_volume(self.volume)

    # ---------- carregar
    def tocar_ep(self, eid, tocar=True):
        e = self.bib.episodio(eid)
        if not e:
            return False
        self.guardar()
        self.atual = e
        self.bib.atual = eid
        self.bib.tirar_da_fila(eid)
        self.ms = 0
        self.total = int(self.bib.duracao(eid) * 1000)
        pos = 0 if self.bib.tocado(eid) else self.bib.posicao(eid)
        if self.bib.tocado(eid):
            self.bib.marcar_tocado(eid, False)
        self._busca_pendente = int(pos * 1000) if pos > 1 else None
        self.ms = int(pos * 1000)
        self.t.abrir(self.bib.arquivo(eid) or e['url'])
        self.t.set_velocidade(self.velocidade)
        if self._busca_pendente and self.total:
            pass                         # a busca vai quando a duração real chegar (o som ainda não abriu)
        if tocar:
            self.t.tocar()
        self.mudou_ep.emit(e)
        self.mudou_fila.emit()
        return True

    def restaurar(self):
        """Ao abrir: deixa pronto (sem tocar) o episódio que estava tocando."""
        if self.bib.atual and self.bib.episodio(self.bib.atual):
            self.tocar_ep(self.bib.atual, tocar=False)

    # ---------- sinais do tocador
    def _pos(self, ms):
        if self._busca_pendente is not None:
            return
        self.ms = ms
        if self.atual:
            if self.bib.marcar_posicao(self.atual['id'], ms / 1000, self.total / 1000):
                self.marcou.emit(self.atual['id'])
                self.mudou_fila.emit()
            if time.time() - self._gravado > 10:
                self.guardar()
        self.progresso.emit(ms, self.total)

    def _dur(self, ms):
        if ms <= 0:
            return
        self.total = ms
        if self._busca_pendente is not None:
            alvo = min(self._busca_pendente, max(0, ms - 2000))
            self._busca_pendente = None
            self.t.buscar(alvo)
            self.ms = alvo
        self.progresso.emit(self.ms, ms)

    def _estado(self, v):
        self.esta_tocando = v
        if not v:
            self.guardar()
        self.mudou_estado.emit(v)

    def _fim(self):
        if not self.atual:
            return
        eid = self.atual['id']
        self.bib.marcar_tocado(eid, True)
        self.marcou.emit(eid)
        if self.sono_min == -1:
            self.desligar_sono()
            self._parado()
            return
        prox = self.bib.proximo_da_fila()
        if prox:
            self.tocar_ep(prox)
        else:
            self._parado()

    def _parado(self):
        self.t.parar()
        self.esta_tocando = False
        self.guardar()
        self.mudou_estado.emit(False)
        self.mudou_fila.emit()

    # ---------- comandos
    def guardar(self):
        if self.atual and self._busca_pendente is None and self.ms > 0:
            self.bib.marcar_posicao(self.atual['id'], self.ms / 1000, self.total / 1000)
        self.bib.velocidade = self.velocidade
        try:
            self.bib.gravar()
        except OSError:
            pass
        self._gravado = time.time()

    def alternar(self):
        if self.atual is None:
            return False
        if self.esta_tocando:
            self.t.pausar()
        else:
            self.t.tocar()
        return True

    def pular(self, seg):
        if self.atual is None:
            return
        alvo = max(0, self.ms + int(seg * 1000))
        if self.total:
            alvo = min(alvo, self.total - 500)
        self.buscar(alvo)

    def buscar(self, ms):
        if self._busca_pendente is not None:
            self._busca_pendente = int(ms)
        else:
            self.t.buscar(int(ms))
        self.ms = int(ms)
        self.progresso.emit(self.ms, self.total)

    def set_velocidade(self, v):
        self.velocidade = min(3.0, max(0.5, float(v)))
        self.t.set_velocidade(self.velocidade)
        self.bib.velocidade = self.velocidade

    def mais_rapido(self, passo=1):
        vs = D.VELOCIDADES
        i = min(range(len(vs)), key=lambda k: abs(vs[k] - self.velocidade))
        self.set_velocidade(vs[max(0, min(len(vs) - 1, i + passo))])

    def set_volume(self, v):
        self.volume = max(0, min(100, int(v)))
        self.t.set_volume(self.volume)

    def capitulos(self):
        return (self.atual or {}).get('capitulos') or []

    def capitulo(self):
        return D.capitulo_em(self.capitulos(), self.ms / 1000)

    def ir_capitulo(self, passo):
        cs = self.capitulos()
        if not cs:
            self.pular(30 if passo > 0 else -15)
            return
        i = self.capitulo()
        if passo < 0 and i >= 0 and self.ms / 1000 - cs[i]['inicio'] > 3:
            alvo = i
        else:
            alvo = max(0, min(len(cs) - 1, i + passo))
        self.buscar(int(cs[alvo]['inicio'] * 1000))

    # ---------- timer de sono
    def dormir(self, minutos):
        self.sono_min = minutos
        self.sono_fim = time.time() + minutos * 60 if minutos > 0 else 0
        if minutos > 0:
            self.relogio_sono.start()
        else:
            self.relogio_sono.stop()
        self.sono_mudou.emit()

    def desligar_sono(self):
        self.dormir(0)

    def sono_restante(self):
        return max(0, int(self.sono_fim - time.time())) if self.sono_min > 0 else 0

    def _sono_tique(self):
        if self.sono_min > 0 and time.time() >= self.sono_fim:
            if self.esta_tocando:
                self.t.pausar()
            self.desligar_sono()
        else:
            self.sono_mudou.emit()


# ---------------------------------------------------------------- MPRIS (Central de Controle, teclas de mídia)
_LACO_DBUS = False
BARRAMENTO = 'org.mpris.MediaPlayer2.macbook_podcasts'


def criar_mpris(janela):
    try:
        import dbus
        import dbus.service
        from dbus.mainloop.pyqt5 import DBusQtMainLoop
    except Exception:
        return None
    global _LACO_DBUS
    if not _LACO_DBUS:
        DBusQtMainLoop(set_as_default=True)
        _LACO_DBUS = True
    RAIZ, PLAYER = 'org.mpris.MediaPlayer2', 'org.mpris.MediaPlayer2.Player'

    class Mpris(dbus.service.Object):
        def __init__(self):
            self.nome = dbus.service.BusName(BARRAMENTO, dbus.SessionBus())
            super().__init__(self.nome, '/org/mpris/MediaPlayer2')

        def _meta(self):
            e = janela.ctl.atual
            if not e:
                return dbus.Dictionary({'mpris:trackid': dbus.ObjectPath('/org/mpris/MediaPlayer2/TrackList/NoTrack')},
                                       signature='sv')
            p = janela.bib.programa(e['programa']) or {}
            m = {'mpris:trackid': dbus.ObjectPath('/br/pomar/podcasts/' + e['id']),
                 'mpris:length': dbus.Int64(int(janela.ctl.total * 1000)),
                 'xesam:title': e['titulo'], 'xesam:artist': dbus.Array([p.get('autor') or p.get('titulo', '')],
                                                                        signature='s'),
                 'xesam:album': p.get('titulo', ''), 'xesam:url': e['url']}
            arq = D.arquivo_capa(janela.bib.capa_url(e))
            if arq and os.path.exists(arq):
                m['mpris:artUrl'] = QUrl.fromLocalFile(arq).toString()
            return dbus.Dictionary(m, signature='sv')

        def props(self, iface):
            c = janela.ctl
            if iface == RAIZ:
                return {'CanQuit': True, 'CanRaise': True, 'HasTrackList': False, 'Identity': nome_app(),
                        'DesktopEntry': APP_ID, 'SupportedUriSchemes': dbus.Array(['http', 'https', 'file'], signature='s'),
                        'SupportedMimeTypes': dbus.Array(['audio/mpeg', 'audio/mp4'], signature='s')}
            return {'PlaybackStatus': 'Playing' if c.esta_tocando else ('Paused' if c.atual else 'Stopped'),
                    'LoopStatus': 'None', 'Shuffle': False, 'Metadata': self._meta(), 'Volume': c.volume / 100.0,
                    'Position': dbus.Int64(c.ms * 1000), 'Rate': float(c.velocidade), 'MinimumRate': 0.5,
                    'MaximumRate': 3.0, 'CanGoNext': c.atual is not None, 'CanGoPrevious': c.atual is not None,
                    'CanPlay': True, 'CanPause': True, 'CanSeek': True, 'CanControl': True}

        @dbus.service.method('org.freedesktop.DBus.Properties', in_signature='ss', out_signature='v')
        def Get(self, iface, prop):
            return self.props(iface)[prop]

        @dbus.service.method('org.freedesktop.DBus.Properties', in_signature='s', out_signature='a{sv}')
        def GetAll(self, iface):
            return self.props(iface)

        @dbus.service.method('org.freedesktop.DBus.Properties', in_signature='ssv')
        def Set(self, iface, prop, valor):
            if prop == 'Volume':
                janela.mudar_volume(int(float(valor) * 100))
            elif prop == 'Rate':
                janela.ctl.set_velocidade(float(valor))
                janela.atualizar_barra()

        @dbus.service.signal('org.freedesktop.DBus.Properties', signature='sa{sv}as')
        def PropertiesChanged(self, iface, mudou, invalidas):
            pass

        def avisar(self):
            self.PropertiesChanged(PLAYER, {k: v for k, v in self.props(PLAYER).items()
                                            if k in ('PlaybackStatus', 'Metadata', 'Volume', 'Rate')}, [])

        @dbus.service.method(RAIZ)
        def Raise(self):
            janela.showNormal()
            janela.raise_()
            janela.activateWindow()

        @dbus.service.method(RAIZ)
        def Quit(self):
            janela.close()

        @dbus.service.method(PLAYER)
        def PlayPause(self):
            janela.reproduzir()

        @dbus.service.method(PLAYER)
        def Play(self):
            if not janela.ctl.esta_tocando:
                janela.reproduzir()

        @dbus.service.method(PLAYER)
        def Pause(self):
            if janela.ctl.esta_tocando:
                janela.ctl.alternar()

        @dbus.service.method(PLAYER)
        def Stop(self):
            if janela.ctl.esta_tocando:
                janela.ctl.alternar()

        @dbus.service.method(PLAYER)
        def Next(self):                  # tecla ⏭: avança 30 s, como no Mac
            janela.ctl.pular(30)

        @dbus.service.method(PLAYER)
        def Previous(self):              # tecla ⏮: volta 15 s
            janela.ctl.pular(-15)

        @dbus.service.method(PLAYER, in_signature='x')
        def Seek(self, us):
            janela.ctl.pular(us / 1e6)

        @dbus.service.method(PLAYER, in_signature='ox')
        def SetPosition(self, _ep, us):
            janela.ctl.buscar(us // 1000)

        @dbus.service.method(PLAYER, in_signature='s')
        def OpenUri(self, uri):
            janela.seguir_url(uri)

    try:
        return Mpris()
    except Exception:
        return None


# ---------------------------------------------------------------- barra de cima
class Botao(QWidget):
    clicado = pyqtSignal()

    def __init__(self, nome, tam=20, dica='', caixa=None):
        super().__init__()
        self.nome, self.tam = nome, tam
        self.ativo = False
        self.texto = ''
        c = caixa or tam + 14
        self.setFixedSize(c, c)
        self.setToolTip(dica)
        self._sobre = False

    def enterEvent(self, e):
        self._sobre = True
        self.update()

    def leaveEvent(self, e):
        self._sobre = False
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = cores()
        if not self.isEnabled():
            p.setOpacity(0.35)
        if self.ativo or self._sobre:
            cam = QPainterPath()
            cam.addRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 7, 7)
            p.fillPath(cam, QColor(COR.red(), COR.green(), COR.blue(), 40) if self.ativo else c['sel'])
        cor = COR if self.ativo else c['texto']
        if self.texto:
            p.setPen(cor)
            p.setFont(fonte(13, QFont.DemiBold))
            p.drawText(self.rect(), Qt.AlignCenter, self.texto)
            return
        x = (self.width() - self.tam) // 2
        p.drawPixmap(x, (self.height() - self.tam) // 2, simbolo(self.nome, cor, self.tam))

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.pos()) and self.isEnabled():
            self.clicado.emit()


class Visor(QWidget):
    """O visor da barra: capa, episódio, programa — capítulo, progresso clicável com as marcas dos capítulos."""
    buscar = pyqtSignal(int)
    clicado = pyqtSignal()

    def __init__(self, janela):
        super().__init__()
        self.j = janela
        self.ms, self.total = 0, 0
        self.setMinimumWidth(320)
        self.setMaximumWidth(600)
        self.setFixedHeight(48)

    def prog(self, ms, total):
        self.ms, self.total = ms, total
        self.update()

    def ret_barra(self):
        return QRectF(56, self.height() - 9, self.width() - 68, 3)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = cores()
        cam = QPainterPath()
        cam.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        p.fillPath(cam, c['visor'])
        ep = self.j.ctl.atual
        if not ep:
            p.drawPixmap(QRect((self.width() - 24) // 2, 12, 24, 24), simbolo('fones', c['sub'], 24))
            return
        prog = self.j.bib.programa(ep['programa']) or {}
        p.drawPixmap(4, 4, self.j.capas.pixmap(self.j.bib.capa_url(ep), 40, prog.get('titulo', ''), 5))
        larg = self.width() - 68
        f = fonte(12, QFont.DemiBold)
        p.setFont(f)
        p.setPen(c['texto'])
        p.drawText(QRectF(56, 4, larg, 16), Qt.AlignHCenter | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(ep['titulo'], Qt.ElideRight, int(larg)))
        f = fonte(11)
        p.setFont(f)
        p.setPen(c['sub'])
        sub = prog.get('titulo', '')
        cs = self.j.ctl.capitulos()
        i = D.capitulo_em(cs, self.ms / 1000)
        if i >= 0 and cs[i]['titulo']:
            sub = f'{sub} — {cs[i]["titulo"]}'
        p.drawText(QRectF(56, 19, larg, 15), Qt.AlignHCenter | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(sub, Qt.ElideRight, int(larg)))
        b = self.ret_barra()
        cam = QPainterPath()
        cam.addRoundedRect(b, 1.5, 1.5)
        p.fillPath(cam, c['linha'])
        if self.total > 0:
            w = b.width() * min(1, self.ms / self.total)
            cam = QPainterPath()
            cam.addRoundedRect(QRectF(b.left(), b.top(), w, b.height()), 1.5, 1.5)
            p.fillPath(cam, c['sub'])
            for cap in cs[1:]:           # marcas dos capítulos
                x = b.left() + b.width() * min(1, cap['inicio'] * 1000 / self.total)
                p.fillRect(QRectF(x - 0.75, b.top() - 1, 1.5, b.height() + 2), c['visor'])
        p.setFont(fonte(9))
        p.drawText(QRectF(56, b.top() - 12, 60, 11), Qt.AlignLeft, D.relogio(self.ms / 1000))
        p.drawText(QRectF(b.right() - 60, b.top() - 12, 60, 11), Qt.AlignRight,
                   '-' + D.relogio(max(0, self.total - self.ms) / 1000 / max(0.5, self.j.ctl.velocidade)))

    def mousePressEvent(self, e):
        b = self.ret_barra().adjusted(0, -8, 0, 6)
        if self.j.ctl.atual and self.total > 0 and b.contains(QPointF(e.pos())):
            v = (e.pos().x() - b.left()) / b.width()
            self.buscar.emit(int(max(0, min(1, v)) * self.total))
        elif self.j.ctl.atual:
            self.clicado.emit()


class Volume(QWidget):
    mudou = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.valor = 80
        self.setFixedSize(84, 24)
        self.setToolTip('Volume do app')

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = cores()
        y = self.height() / 2
        r = QRectF(6, y - 2, self.width() - 12, 4)
        cam = QPainterPath()
        cam.addRoundedRect(r, 2, 2)
        p.fillPath(cam, c['linha'])
        w = r.width() * self.valor / 100
        cam = QPainterPath()
        cam.addRoundedRect(QRectF(r.left(), r.top(), w, r.height()), 2, 2)
        p.fillPath(cam, c['sub'])
        p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(QPointF(r.left() + w, y), 6, 6)

    def _de(self, x):
        self.valor = int(max(0, min(100, (x - 6) / (self.width() - 12) * 100)))
        self.update()
        self.mudou.emit(self.valor)

    def mousePressEvent(self, e):
        self._de(e.pos().x())

    def mouseMoveEvent(self, e):
        if e.buttons():
            self._de(e.pos().x())

    def wheelEvent(self, e):
        self.valor = max(0, min(100, self.valor + (5 if e.angleDelta().y() > 0 else -5)))
        self.update()
        self.mudou.emit(self.valor)


# ---------------------------------------------------------------- listas de episódios
ALTURA_EP = 128


def areas(r, com_capa, largura_pilula):
    """Retângulos de uma linha de episódio (o desenho e o clique usam os mesmos)."""
    x0 = r.left() + 24
    a = {}
    if com_capa:
        a['capa'] = QRect(x0, r.top() + 18, 76, 76)
        x0 += 92
    cy = r.top() + (r.height() - 30) // 2
    a['mais'] = QRect(r.right() - 20 - 30, cy, 30, 30)
    a['baixar'] = QRect(a['mais'].left() - 36, cy, 30, 30)
    direita = a['baixar'].left() - 20
    a['data'] = QRect(x0, r.top() + 14, direita - x0, 15)
    a['titulo'] = QRect(x0, r.top() + 30, direita - x0, 20)
    a['desc'] = QRect(x0, r.top() + 52, direita - x0, 34)
    a['pilula'] = QRect(x0, r.bottom() - 14 - 28, largura_pilula, 28)
    return a


class DelegadoEpisodio(QStyledItemDelegate):
    def __init__(self, janela, com_capa=False):
        super().__init__()
        self.j, self.com_capa = janela, com_capa

    def sizeHint(self, op, i):
        return QSize(400, ALTURA_EP)

    def texto_pilula(self, eid):
        b = self.j.bib
        if self.j.ctl.atual and self.j.ctl.atual['id'] == eid:
            rest = max(0, self.j.ctl.total - self.j.ctl.ms) / 1000 or b.restante(eid)
            return f'{D.tempo_txt(rest)} restantes' if rest else 'Tocando'
        if b.tocado(eid):
            return 'Reproduzido'
        if b.posicao(eid) > 0 and b.duracao(eid):
            return f'{D.tempo_txt(b.restante(eid))} restantes'
        d = b.duracao(eid)
        return D.tempo_txt(d) if d else 'Reproduzir'

    def largura_pilula(self, eid):
        return QFontMetrics(fonte(12, QFont.DemiBold)).horizontalAdvance(self.texto_pilula(eid)) + 46

    def paint(self, p, op, i):
        eid = i.data(Qt.UserRole)
        e = self.j.bib.episodio(eid)
        if not e:
            return
        c = cores()
        b = self.j.bib
        r = op.rect
        a = areas(r, self.com_capa, self.largura_pilula(eid))
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if op.state & QStyle.State_Selected:
            cam = QPainterPath()
            cam.addRoundedRect(QRectF(r).adjusted(10, 3, -10, -3), 10, 10)
            p.fillPath(cam, c['sel'])
        elif op.state & QStyle.State_MouseOver:
            cam = QPainterPath()
            cam.addRoundedRect(QRectF(r).adjusted(10, 3, -10, -3), 10, 10)
            p.fillPath(cam, QColor(c['sel'].red(), c['sel'].green(), c['sel'].blue(), c['sel'].alpha() // 2))
        prog = b.programa(e['programa']) or {}
        if self.com_capa:
            p.drawPixmap(a['capa'], self.j.capas.pixmap(b.capa_url(e), 76, prog.get('titulo', ''), 7))
        # data (e o ponto de "novo")
        x = a['data'].left()
        if b.novo(eid):
            p.setPen(Qt.NoPen)
            p.setBrush(COR)
            p.drawEllipse(QPointF(x + 4, a['data'].center().y() + 0.5), 3.5, 3.5)
            x += 13
        f = fonte(11, QFont.DemiBold)
        p.setFont(f)
        p.setPen(c['sub'])
        topo = D.data_txt(e['data'])
        if self.com_capa and prog.get('titulo'):
            topo = f'{topo} · {prog["titulo"].upper()}' if topo else prog['titulo'].upper()
        if e.get('tipo_ep') == 'trailer':
            topo += ' · TRAILER'
        elif e.get('tipo_ep') == 'bonus':
            topo += ' · BÔNUS'
        p.drawText(QRect(x, a['data'].top(), a['data'].right() - x, a['data'].height()), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(topo, Qt.ElideRight, a['data'].right() - x))
        f = fonte(14, QFont.DemiBold)
        p.setFont(f)
        p.setPen(c['sub'] if b.tocado(eid) else c['texto'])
        p.drawText(a['titulo'], Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(e['titulo'], Qt.ElideRight, a['titulo'].width()))
        f = fonte(12)
        p.setFont(f)
        p.setPen(c['sub'])
        desc = ' '.join((e.get('descricao') or '').split())
        fm = QFontMetrics(f)
        linha1 = fm.elidedText(desc, Qt.ElideNone, a['desc'].width())
        # duas linhas: corta a primeira na última palavra que cabe
        corte = len(desc)
        while corte > 0 and fm.horizontalAdvance(desc[:corte]) > a['desc'].width():
            corte = desc.rfind(' ', 0, corte)
        linha1 = desc[:corte] if corte > 0 else fm.elidedText(desc, Qt.ElideRight, a['desc'].width())
        linha2 = fm.elidedText(desc[len(linha1):].strip(), Qt.ElideRight, a['desc'].width())
        p.drawText(QRect(a['desc'].left(), a['desc'].top(), a['desc'].width(), 17), Qt.AlignLeft | Qt.AlignVCenter, linha1)
        p.drawText(QRect(a['desc'].left(), a['desc'].top() + 17, a['desc'].width(), 17), Qt.AlignLeft | Qt.AlignVCenter,
                   linha2)
        self.pintar_pilula(p, a['pilula'], eid, c)
        self.pintar_baixar(p, a['baixar'], eid, c)
        p.drawPixmap(a['mais'].adjusted(5, 5, -5, -5), simbolo('mais', c['sub'], 20))
        p.setPen(QPen(c['linha'], 1))
        p.drawLine(a['data'].left() if not self.com_capa else a['capa'].left(), r.bottom(), r.right() - 20, r.bottom())
        p.restore()

    def pintar_pilula(self, p, ret, eid, c):
        b = self.j.bib
        tocando = self.j.ctl.atual and self.j.ctl.atual['id'] == eid
        cam = QPainterPath()
        cam.addRoundedRect(QRectF(ret), ret.height() / 2, ret.height() / 2)
        p.fillPath(cam, QColor(COR.red(), COR.green(), COR.blue(), 34) if tocando else c['pilula'])
        cor = COR
        centro = QPointF(ret.left() + 15, ret.center().y() + 0.5)
        if tocando:
            frac = self.j.ctl.ms / self.j.ctl.total if self.j.ctl.total else 0
        else:
            frac = b.progresso(eid) if not b.tocado(eid) else 0
        if b.tocado(eid) and not tocando:
            p.drawPixmap(int(centro.x() - 7), int(centro.y() - 7), simbolo('check', c['sub'], 14))
        else:
            anel(p, centro, 9, frac, cor, QColor(cor.red(), cor.green(), cor.blue(), 60), 1.8)
            ic = 'pausa' if tocando and self.j.ctl.esta_tocando else 'play'
            p.drawPixmap(int(centro.x() - 4.5 + (0.6 if ic == 'play' else 0)), int(centro.y() - 4.5),
                         simbolo(ic, cor, 9))
        p.setFont(fonte(12, QFont.DemiBold))
        p.setPen(c['sub'] if b.tocado(eid) and not tocando else cor)
        p.drawText(QRect(ret.left() + 30, ret.top(), ret.width() - 36, ret.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   self.texto_pilula(eid))

    def pintar_baixar(self, p, ret, eid, c):
        r = ret.adjusted(5, 5, -5, -5)
        if eid in self.j.downloads:
            frac = self.j.downloads[eid]
            anel(p, QPointF(r.center()) + QPointF(0.5, 0.5), 9, frac, COR, c['linha'], 2.0)
            p.drawPixmap(r, simbolo('parar', COR, 20))
        elif self.j.bib.arquivo(eid):
            p.drawPixmap(r, simbolo('baixado', c['sub'], 20))
        else:
            p.drawPixmap(r, simbolo('baixar', COR, 20))


class ListaEpisodios(QListWidget):
    """Lista de episódios desenhada; fixa = sem rolagem própria (vai dentro da página do programa)."""

    def __init__(self, janela, com_capa=False, fixa=False):
        super().__init__()
        self.j, self.fixa = janela, fixa
        self.deleg = DelegadoEpisodio(janela, com_capa)
        self.setItemDelegate(self.deleg)
        self.setFrameShape(QFrame.NoFrame)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.itemDoubleClicked.connect(lambda it: self.j.tocar(it.data(Qt.UserRole)))
        if fixa:
            self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.ids = []

    def definir(self, eps):
        self.ids = [e['id'] for e in eps]
        self.clear()
        for e in eps:
            it = QListWidgetItem()
            it.setData(Qt.UserRole, e['id'])
            it.setSizeHint(QSize(400, ALTURA_EP))
            self.addItem(it)
        if self.fixa:
            self.setFixedHeight(max(1, len(eps)) * ALTURA_EP + 4)

    def wheelEvent(self, e):
        if self.fixa:
            e.ignore()
        else:
            super().wheelEvent(e)

    def mouseReleaseEvent(self, e):
        it = self.itemAt(e.pos())
        if it is not None and e.button() == Qt.LeftButton:
            eid = it.data(Qt.UserRole)
            a = areas(self.visualItemRect(it), self.deleg.com_capa, self.deleg.largura_pilula(eid))
            if a['pilula'].contains(e.pos()):
                self.j.tocar_ou_pausar(eid)
                return
            if a['baixar'].contains(e.pos()):
                self.j.alternar_download(eid)
                return
            if a['mais'].contains(e.pos()):
                self.j.menu_episodio(eid, self.viewport().mapToGlobal(a['mais'].bottomLeft()))
                return
            if self.deleg.com_capa and a.get('capa') and a['capa'].contains(e.pos()):
                self.j.abrir_programa(self.j.bib.episodio(eid)['programa'])
                return
        super().mouseReleaseEvent(e)

    def _menu(self, pos):
        it = self.itemAt(pos)
        if it:
            self.j.menu_episodio(it.data(Qt.UserRole), self.viewport().mapToGlobal(pos))


# ---------------------------------------------------------------- grades de programas
class DelegadoPrograma(QStyledItemDelegate):
    def __init__(self, janela, tam):
        super().__init__()
        self.j, self.tam = janela, tam

    def sizeHint(self, op, i):
        return QSize(self.tam + 20, self.tam + 54)

    def paint(self, p, op, i):
        d = i.data(Qt.UserRole)              # programa da biblioteca ou resultado da busca
        c = cores()
        r = op.rect
        t = self.tam
        x = r.left() + (r.width() - t) // 2
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(x, r.top() + 4, self.j.capas.pixmap(d.get('capa', ''), t, d.get('titulo', '')))
        if op.state & QStyle.State_MouseOver:
            cam = QPainterPath()
            cam.addRoundedRect(QRectF(x, r.top() + 4, t, t), t * 0.06, t * 0.06)
            p.fillPath(cam, QColor(0, 0, 0, 36))
        n = d.get('novos', 0)
        if n:                                    # quantos episódios novos
            txt = str(n)
            w = max(22, QFontMetrics(fonte(11, QFont.Bold)).horizontalAdvance(txt) + 12)
            cam = QPainterPath()
            cam.addRoundedRect(QRectF(x + t - w - 6, r.top() + 10, w, 20), 10, 10)
            p.fillPath(cam, COR)
            p.setPen(QColor('white'))
            p.setFont(fonte(11, QFont.Bold))
            p.drawText(QRectF(x + t - w - 6, r.top() + 10, w, 20), Qt.AlignCenter, txt)
        f = fonte(12, QFont.DemiBold)
        p.setFont(f)
        p.setPen(c['texto'])
        p.drawText(QRect(x, r.top() + t + 10, t, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(d.get('titulo', ''), Qt.ElideRight, t))
        f = fonte(12)
        p.setFont(f)
        p.setPen(c['sub'])
        sub = d.get('sub') or d.get('autor', '')
        p.drawText(QRect(x, r.top() + t + 27, t, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(sub, Qt.ElideRight, t))
        p.restore()


class GradeProgramas(QListWidget):
    aberto = pyqtSignal(dict)

    def __init__(self, janela, tam=172, horizontal=False):
        super().__init__()
        self.j, self.tam = janela, tam
        self.setViewMode(QListWidget.IconMode)
        self.setMovement(QListWidget.Static)
        self.setUniformItemSizes(True)
        self.setGridSize(QSize(tam + 28, tam + 60))
        self.setFrameShape(QFrame.NoFrame)
        self.setItemDelegate(DelegadoPrograma(janela, tam))
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        if horizontal:
            self.setFlow(QListWidget.LeftToRight)
            self.setWrapping(False)
            self.setFixedHeight(tam + 72)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        else:
            self.setResizeMode(QListWidget.Adjust)
        self.itemClicked.connect(lambda it: self.aberto.emit(it.data(Qt.UserRole)))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)

    def definir(self, itens):
        self.clear()
        for d in itens:
            it = QListWidgetItem()
            it.setData(Qt.UserRole, d)
            it.setToolTip(d.get('titulo', ''))
            self.addItem(it)

    def wheelEvent(self, e):
        if self.flow() == QListWidget.LeftToRight and not e.angleDelta().x():
            e.ignore()                   # roda vertical vai para a página
        else:
            super().wheelEvent(e)

    def _menu(self, pos):
        it = self.itemAt(pos)
        if not it:
            return
        d = it.data(Qt.UserRole)
        m = QMenu(self)
        if d.get('id') and self.j.bib.programa(d['id']) and self.j.bib.programa(d['id']).get('seguindo'):
            m.addAction('Ir para o Programa', lambda: self.j.abrir_programa(d['id']))
            m.addAction('Atualizar', lambda: self.j.atualizar([d['id']]))
            m.addSeparator()
            m.addAction('Deixar de Seguir', lambda: self.j.deixar_de_seguir(d['id']))
        elif d.get('feed'):
            m.addAction('Ver Programa', lambda: self.j.abrir_resultado(d))
            m.addAction('Seguir', lambda: self.j.seguir_url(d['feed']))
        m.exec_(self.viewport().mapToGlobal(pos))


class DelegadoCartao(QStyledItemDelegate):
    """Cartões de Início ▸ A Seguir: a cor da capa no fundo, capa, programa, episódio e o botão com o tempo."""
    L, A = 300, 176

    def __init__(self, janela):
        super().__init__()
        self.j = janela

    def sizeHint(self, op, i):
        return QSize(self.L + 16, self.A + 8)

    def paint(self, p, op, i):
        eid = i.data(Qt.UserRole)
        e = self.j.bib.episodio(eid)
        if not e:
            return
        b = self.j.bib
        prog = b.programa(e['programa']) or {}
        r = QRectF(op.rect.left() + 8, op.rect.top() + 4, self.L, self.A)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        base = self.j.capas.cor(b.capa_url(e), prog.get('titulo', ''))
        h, s, v, _ = base.getHsv()
        topo = QColor.fromHsv(max(0, h), min(255, int(s * 0.9)), max(60, min(150, v)))
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, topo.lighter(115))
        g.setColorAt(1, topo.darker(150))
        cam = QPainterPath()
        cam.addRoundedRect(r, 14, 14)
        p.fillPath(cam, g)
        if op.state & QStyle.State_MouseOver:
            p.fillPath(cam, QColor(255, 255, 255, 18))
        p.drawPixmap(int(r.left() + 16), int(r.top() + 16), self.j.capas.pixmap(b.capa_url(e), 72, prog.get('titulo', ''), 8))
        branco = QColor(255, 255, 255)
        tx = r.left() + 100
        larg = r.right() - 16 - tx
        if self.j.ctl.atual and self.j.ctl.atual['id'] == eid:
            rotulo = 'TOCANDO'
        elif b.posicao(eid) > 0:
            rotulo = 'CONTINUAR'
        elif eid in b.fila:
            rotulo = 'A SEGUIR'
        else:
            rotulo = 'NOVO EPISÓDIO' if b.novo(eid) else D.data_txt(e['data'])
        f = fonte(10, QFont.Bold)
        p.setFont(f)
        p.setPen(QColor(255, 255, 255, 190))
        p.drawText(QRectF(tx, r.top() + 18, larg, 14), Qt.AlignLeft | Qt.AlignVCenter, rotulo)
        f = fonte(12, QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(255, 255, 255, 200))
        p.drawText(QRectF(tx, r.top() + 34, larg, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(prog.get('titulo', ''), Qt.ElideRight, int(larg)))
        f = fonte(15, QFont.Bold)
        p.setFont(f)
        p.setPen(branco)
        tr = QRectF(r.left() + 16, r.top() + 98, r.width() - 32, 40)
        fm = QFontMetrics(f)
        t = e['titulo']
        corte = len(t)
        while corte > 0 and fm.horizontalAdvance(t[:corte]) > tr.width():
            corte = t.rfind(' ', 0, corte)
        l1 = t[:corte] if corte > 0 else fm.elidedText(t, Qt.ElideRight, int(tr.width()))
        l2 = fm.elidedText(t[len(l1):].strip(), Qt.ElideRight, int(tr.width()))
        p.drawText(QRectF(tr.left(), tr.top(), tr.width(), 20), Qt.AlignLeft | Qt.AlignVCenter, l1)
        if l2:
            p.drawText(QRectF(tr.left(), tr.top() + 20, tr.width(), 20), Qt.AlignLeft | Qt.AlignVCenter, l2)
        # botão com o tempo
        tocando = self.j.ctl.atual and self.j.ctl.atual['id'] == eid
        if tocando:
            rest = max(0, self.j.ctl.total - self.j.ctl.ms) / 1000
            txt = f'{D.tempo_txt(rest)} restantes'
        elif b.posicao(eid) > 0:
            txt = f'{D.tempo_txt(b.restante(eid))} restantes'
        else:
            txt = D.tempo_txt(b.duracao(eid)) if b.duracao(eid) else 'Reproduzir'
        f = fonte(12, QFont.DemiBold)
        w = QFontMetrics(f).horizontalAdvance(txt) + 44
        pr = QRectF(r.right() - 16 - w, r.bottom() - 16 - 28, w, 28)
        pc = QPainterPath()
        pc.addRoundedRect(pr, 14, 14)
        p.fillPath(pc, QColor(255, 255, 255, 235))
        frac = (self.j.ctl.ms / self.j.ctl.total if tocando and self.j.ctl.total else b.progresso(eid))
        centro = QPointF(pr.left() + 15, pr.center().y() + 0.5)
        escuro = topo.darker(130)
        anel(p, centro, 9, frac, escuro, QColor(escuro.red(), escuro.green(), escuro.blue(), 60), 1.8)
        ic = 'pausa' if tocando and self.j.ctl.esta_tocando else 'play'
        p.drawPixmap(int(centro.x() - 4.5 + (0.6 if ic == 'play' else 0)), int(centro.y() - 4.5), simbolo(ic, escuro, 9))
        p.setFont(f)
        p.setPen(escuro)
        p.drawText(QRectF(pr.left() + 30, pr.top(), pr.width() - 36, pr.height()), Qt.AlignLeft | Qt.AlignVCenter, txt)
        if e.get('data'):
            p.setFont(fonte(11, QFont.DemiBold))
            p.setPen(QColor(255, 255, 255, 170))
            p.drawText(QRectF(r.left() + 16, pr.top(), pr.left() - r.left() - 24, pr.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, D.data_txt(e['data']).capitalize())
        p.restore()


class LinhaCartoes(QListWidget):
    def __init__(self, janela):
        super().__init__()
        self.j = janela
        self.setViewMode(QListWidget.IconMode)
        self.setFlow(QListWidget.LeftToRight)
        self.setWrapping(False)
        self.setMovement(QListWidget.Static)
        self.setUniformItemSizes(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setItemDelegate(DelegadoCartao(janela))
        self.setGridSize(QSize(DelegadoCartao.L + 16, DelegadoCartao.A + 10))
        self.setFixedHeight(DelegadoCartao.A + 28)
        self.setMouseTracking(True)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.itemClicked.connect(lambda it: self.j.tocar_ou_pausar(it.data(Qt.UserRole)))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(
            lambda pos: self.itemAt(pos) and self.j.menu_episodio(self.itemAt(pos).data(Qt.UserRole),
                                                                  self.viewport().mapToGlobal(pos)))

    def definir(self, eps):
        self.clear()
        for e in eps:
            it = QListWidgetItem()
            it.setData(Qt.UserRole, e['id'])
            self.addItem(it)

    def wheelEvent(self, e):
        if not e.angleDelta().x():
            e.ignore()
        else:
            super().wheelEvent(e)


# ---------------------------------------------------------------- página do programa
class Cabecalho(QWidget):
    """Topo da página do programa: fundo na cor da capa, capa grande, título, autor, descrição e botões."""

    def __init__(self, janela):
        super().__init__()
        self.j = janela
        self.pid = None
        self.setFixedHeight(300)
        self.b_tocar = QPushButton(self)
        self.b_tocar.setObjectName('tocarPrograma')
        self.b_tocar.clicked.connect(self._tocar)
        self.b_seguir = QPushButton(self)
        self.b_seguir.setObjectName('seguir')
        self.b_seguir.clicked.connect(self._seguir)
        self.b_mais = QPushButton(self)
        self.b_mais.setObjectName('maisPrograma')
        self.b_mais.setFixedSize(34, 34)
        self.b_mais.clicked.connect(lambda: self.j.menu_programa(self.pid, self.b_mais.mapToGlobal(
            QPoint(0, self.b_mais.height()))))
        for b in (self.b_tocar, self.b_seguir, self.b_mais):
            b.setCursor(Qt.PointingHandCursor)

    def definir(self, pid):
        self.pid = pid
        self.atualizar()

    def prog(self):
        return self.j.bib.programa(self.pid) or {}

    def atualizar(self):
        p = self.prog()
        if not p:
            return
        es = p.get('episodios', [])
        alvo = self._alvo()
        if alvo and self.j.bib.posicao(alvo['id']) > 0:
            self.b_tocar.setText('  Retomar')
        elif alvo and es and alvo['id'] == es[0]['id']:
            self.b_tocar.setText('  Último Episódio')
        else:
            self.b_tocar.setText('  Reproduzir')
        self.b_tocar.setEnabled(bool(alvo))
        seg = p.get('seguindo', False)
        self.b_seguir.setText('Seguindo' if seg else 'Seguir')
        self.b_seguir.setProperty('ligado', seg)
        self._icones()
        self.update()

    def _icones(self):
        claro = self._texto_claro()
        cor_b = QColor(0, 0, 0) if claro else QColor(255, 255, 255)
        self.b_tocar.setIcon(QIcon(simbolo('play', cor_b, 14)))
        self.b_tocar.setIconSize(QSize(12, 12))
        p = self.prog()
        self.b_seguir.setIcon(QIcon(simbolo('check' if p.get('seguindo') else 'mais_sinal',
                                            QColor(255, 255, 255) if claro else QColor(0, 0, 0), 16)))
        self.b_seguir.setIconSize(QSize(14, 14))
        self.b_mais.setIcon(QIcon(simbolo('mais', QColor(255, 255, 255) if claro else QColor(0, 0, 0), 18)))
        branco = 'rgba(255,255,255,0.95)' if claro else 'rgba(0,0,0,0.88)'
        vidro = 'rgba(255,255,255,0.22)' if claro else 'rgba(0,0,0,0.10)'
        txt_b = '#111' if claro else '#fff'
        txt_v = '#fff' if claro else '#111'
        self.setStyleSheet(f"""
            QPushButton#tocarPrograma {{ background: {branco}; color: {txt_b}; border: none; border-radius: 16px;
                padding: 0 18px; font-size: 13px; font-weight: 600; min-height: 32px; }}
            QPushButton#seguir, QPushButton#maisPrograma {{ background: {vidro}; color: {txt_v}; border: none;
                border-radius: 16px; padding: 0 16px; font-size: 13px; font-weight: 600; min-height: 32px; }}
            QPushButton#maisPrograma {{ padding: 0; border-radius: 17px; }}
            QPushButton:hover {{ background: {'rgba(255,255,255,0.32)' if claro else 'rgba(0,0,0,0.16)'}; }}
            QPushButton#tocarPrograma:hover {{ background: {branco}; }}
            QPushButton:disabled {{ color: rgba(128,128,128,0.8); }}
        """)

    def _alvo(self):
        """O episódio do botão grande: o começado mais recente, senão o mais novo não ouvido, senão o mais novo."""
        es = self.prog().get('episodios', [])
        b = self.j.bib
        for e in es:
            if b.posicao(e['id']) > 0 and not b.tocado(e['id']):
                return e
        for e in es[:1]:
            return e
        return None

    def _tocar(self):
        a = self._alvo()
        if a:
            self.j.tocar(a['id'])

    def _seguir(self):
        p = self.prog()
        if p.get('seguindo'):
            self.j.deixar_de_seguir(self.pid)
        else:
            self.j.seguir_programa(self.pid)

    def cor_fundo(self):
        p = self.prog()
        base = self.j.capas.cor(p.get('capa', ''), p.get('titulo', ''))
        h, s, v, _ = base.getHsv()
        return QColor.fromHsv(max(0, h), min(255, int(s * 0.85)), max(40, min(175, v)))

    def _texto_claro(self):
        return self.cor_fundo().lightness() < 150

    def resizeEvent(self, e):
        self._posicionar()

    def _posicionar(self):
        x = 24 + 236 + 28
        y = self.height() - 28 - 34
        self.b_tocar.adjustSize()
        self.b_tocar.setGeometry(x, y, max(150, self.b_tocar.sizeHint().width() + 10), 34)
        self.b_seguir.adjustSize()
        w = max(112, self.b_seguir.sizeHint().width() + 10)
        self.b_seguir.setGeometry(self.b_tocar.geometry().right() + 10, y, w, 34)
        self.b_mais.move(self.b_seguir.geometry().right() + 10, y)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        prog = self.prog()
        if not prog:
            return
        base = self.cor_fundo()
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, base.lighter(112))
        g.setColorAt(1, base.darker(135))
        p.fillRect(self.rect(), g)
        claro = self._texto_claro()
        cor_t = QColor(255, 255, 255) if claro else QColor(20, 20, 22)
        cor_s = QColor(255, 255, 255, 185) if claro else QColor(0, 0, 0, 160)
        t = 236
        sombra = QPainterPath()
        sombra.addRoundedRect(QRectF(24 + 2, 32 + 6, t, t), 12, 12)
        p.fillPath(sombra, QColor(0, 0, 0, 50))
        p.drawPixmap(24, 32, self.j.capas.pixmap(prog.get('capa', ''), t, prog.get('titulo', ''), 12))
        x = 24 + t + 28
        larg = self.width() - x - 32
        y = 44
        if prog.get('categoria'):
            p.setFont(fonte(11, QFont.Bold))
            p.setPen(cor_s)
            p.drawText(QRectF(x, y, larg, 16), Qt.AlignLeft | Qt.AlignVCenter, prog['categoria'].upper())
            y += 20
        f = fonte(28, QFont.Bold)
        p.setFont(f)
        p.setPen(cor_t)
        p.drawText(QRectF(x, y, larg, 36), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(prog.get('titulo', ''), Qt.ElideRight, int(larg)))
        y += 38
        f = fonte(15, QFont.DemiBold)
        p.setFont(f)
        p.setPen(cor_s)
        p.drawText(QRectF(x, y, larg, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(prog.get('autor', ''), Qt.ElideRight, int(larg)))
        y += 30
        f = fonte(13)
        p.setFont(f)
        p.setPen(cor_s)
        desc = ' '.join((prog.get('descricao') or '').split())
        espaco = self.height() - 28 - 34 - 14 - y
        linhas = max(1, min(4, int(espaco // 19)))
        p.drawText(QRectF(x, y, larg, linhas * 19), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                   self._cortar(desc, f, larg, linhas))
        es = prog.get('episodios', [])
        info = f'{len(es)} episódio' + ('s' if len(es) != 1 else '')
        if p and prog.get('manter'):
            info += f' · mantém {prog["manter"]} baixado' + ('s' if prog['manter'] > 1 else '')
        p.setFont(fonte(12))
        p.setPen(cor_s)
        p.drawText(QRectF(self.b_mais.geometry().right() + 16, self.height() - 28 - 34, 400, 34),
                   Qt.AlignLeft | Qt.AlignVCenter, info)

    @staticmethod
    def _cortar(texto, f, larg, linhas):
        fm = QFontMetrics(f)
        saida, resto = [], texto
        for k in range(linhas):
            if not resto:
                break
            if k == linhas - 1:
                saida.append(fm.elidedText(resto, Qt.ElideRight, int(larg)))
                break
            corte = len(resto)
            while corte > 0 and fm.horizontalAdvance(resto[:corte]) > larg:
                corte = resto.rfind(' ', 0, corte)
            if corte <= 0:
                corte = len(fm.elidedText(resto, Qt.ElideNone, int(larg))) or len(resto)
            saida.append(resto[:corte])
            resto = resto[corte:].strip()
        return '\n'.join(saida)


# ---------------------------------------------------------------- painel da direita (A Seguir e Capítulos)
class Painel(QWidget):
    def __init__(self, janela):
        super().__init__()
        self.j = janela
        self.modo = 'fila'
        self.setObjectName('painel')
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(320)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 16, 12, 12)
        v.setSpacing(8)
        topo = QHBoxLayout()
        self.titulo = QLabel()
        self.titulo.setObjectName('tituloPainel')
        topo.addWidget(self.titulo, 1)
        self.b_limpar = QPushButton('Limpar')
        self.b_limpar.setObjectName('link')
        self.b_limpar.setCursor(Qt.PointingHandCursor)
        self.b_limpar.clicked.connect(self.j.limpar_fila)
        topo.addWidget(self.b_limpar)
        v.addLayout(topo)
        self.atual = QLabel()
        self.atual.setObjectName('subPainel')
        self.atual.setWordWrap(True)
        v.addWidget(self.atual)
        self.lista = QListWidget()
        self.lista.setObjectName('listaPainel')
        self.lista.setFrameShape(QFrame.NoFrame)
        self.lista.setIconSize(QSize(44, 44))
        self.lista.setWordWrap(True)
        self.lista.setDragDropMode(QAbstractItemView.InternalMove)
        self.lista.model().rowsMoved.connect(self._moveu)
        self.lista.itemActivated.connect(self._ativar)
        self.lista.itemClicked.connect(self._clicar)
        self.lista.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista.customContextMenuRequested.connect(self._menu)
        v.addWidget(self.lista, 1)
        self.vazio = QLabel()
        self.vazio.setObjectName('subPainel')
        self.vazio.setAlignment(Qt.AlignCenter)
        self.vazio.setWordWrap(True)
        v.addWidget(self.vazio, 1)

    def mostrar(self, modo):
        self.modo = modo
        self.atualizar()

    def atualizar(self):
        b, ctl = self.j.bib, self.j.ctl
        self.lista.blockSignals(True)
        self.lista.clear()
        if self.modo == 'fila':
            self.titulo.setText('A Seguir')
            self.b_limpar.setVisible(bool(b.fila))
            self.lista.setDragDropMode(QAbstractItemView.InternalMove)
            if ctl.atual:
                pr = b.programa(ctl.atual['programa']) or {}
                self.atual.setText(f'<b>Tocando Agora</b><br>{ctl.atual["titulo"]}<br>'
                                   f'<span style="color:gray">{pr.get("titulo", "")}</span>')
            else:
                self.atual.setText('<b>Nada tocando</b>')
            for eid in b.fila:
                e = b.episodio(eid)
                if not e:
                    continue
                pr = b.programa(e['programa']) or {}
                it = QListWidgetItem(QIcon(self.j.capas.pixmap(b.capa_url(e), 44, pr.get('titulo', ''), 5)),
                                     f'{e["titulo"]}\n{pr.get("titulo", "")} · {D.tempo_txt(b.duracao(eid))}')
                it.setData(Qt.UserRole, eid)
                it.setSizeHint(QSize(260, 56))
                self.lista.addItem(it)
            vazio = not b.fila
            self.vazio.setText('Os episódios que você adicionar\naparecem aqui.\n\nUse “Reproduzir em Seguida”\n'
                               'ou “Reproduzir Depois”\nno menu de um episódio.')
        else:
            self.titulo.setText('Capítulos')
            self.b_limpar.setVisible(False)
            self.lista.setDragDropMode(QAbstractItemView.NoDragDrop)
            self.atual.setText(f'<b>{ctl.atual["titulo"]}</b>' if ctl.atual else '')
            cs = ctl.capitulos()
            i = ctl.capitulo()
            for k, cap in enumerate(cs):
                it = QListWidgetItem(f'{D.relogio(cap["inicio"])}    {cap["titulo"] or f"Capítulo {k + 1}"}')
                it.setData(Qt.UserRole, k)
                it.setSizeHint(QSize(260, 34))
                if k == i:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                    it.setForeground(COR)
                self.lista.addItem(it)
            vazio = not cs
            self.vazio.setText('Este episódio não tem capítulos.' if ctl.atual else 'Nada tocando.')
        self.lista.setVisible(not vazio)
        self.vazio.setVisible(vazio)
        self.lista.blockSignals(False)

    def _moveu(self, *_):
        ids = [self.lista.item(k).data(Qt.UserRole) for k in range(self.lista.count())]
        self.j.bib.fila = [e for e in ids if e]
        self.j.ctl.guardar()

    def _ativar(self, it):
        if self.modo == 'fila':
            self.j.tocar(it.data(Qt.UserRole))
        else:
            self._clicar(it)

    def _clicar(self, it):
        if self.modo == 'capitulos':
            cs = self.j.ctl.capitulos()
            k = it.data(Qt.UserRole)
            if 0 <= k < len(cs):
                self.j.ctl.buscar(int(cs[k]['inicio'] * 1000))
                if not self.j.ctl.esta_tocando:
                    self.j.ctl.alternar()

    def _menu(self, pos):
        it = self.lista.itemAt(pos)
        if not it or self.modo != 'fila':
            return
        eid = it.data(Qt.UserRole)
        m = QMenu(self)
        m.addAction('Reproduzir', lambda: self.j.tocar(eid))
        m.addAction('Tirar de A Seguir', lambda: (self.j.bib.tirar_da_fila(eid), self.j.fila_mudou()))
        m.addAction('Ir para o Programa', lambda: self.j.abrir_programa(self.j.bib.episodio(eid)['programa']))
        m.exec_(self.lista.viewport().mapToGlobal(pos))


# ---------------------------------------------------------------- janela
class Podcasts(QMainWindow):
    SECOES = [('inicio', 'Início', 'inicio'), ('novos', 'Novos', 'novos'), (None, 'Biblioteca', None),
              ('programas', 'Programas', 'programas'), ('salvos', 'Salvos', 'salvos'),
              ('baixados', 'Baixados', 'baixar'), ('ultimos', 'Últimos Episódios', 'ultimos')]

    def __init__(self, tocador=None, atualizar_ao_abrir=True):
        super().__init__()
        self.setWindowTitle(nome_app())
        self.setObjectName('janela')
        self.resize(1200, 780)
        self.setMinimumSize(900, 560)
        self.bib = D.Biblioteca()
        self.trabalho = Trabalho()
        self.capas = Capas(self.trabalho)
        self.capas.chegou.connect(self._capa_chegou)
        self.ctl = Controle(tocador or Tocador(self), self.bib)
        self.downloads = {}               # eid → fração
        self._cancelar = set()
        self.atualizando = set()
        self.secao = 'inicio'
        self.pid_aberto = None
        self.historico = []
        self.mpris = None
        self.rede_ok = True
        self.ultima_busca = None
        cfg = self._ler_cfg()
        self.ctl.set_volume(cfg.get('volume', 80))
        self._montar()
        self._menus()
        self._estilo()
        self.ctl.mudou_ep.connect(self._ep_mudou)
        self.ctl.mudou_estado.connect(lambda _: self.atualizar_barra())
        self.ctl.progresso.connect(self._progresso)
        self.ctl.marcou.connect(lambda _: self.redesenhar())
        self.ctl.mudou_fila.connect(self.fila_mudou)
        self.ctl.sono_mudou.connect(self.atualizar_barra)
        self.ctl.t.erro.connect(self._erro_som)
        self.vigia = QFileSystemWatcher(self)
        if os.path.exists(APARENCIA):
            self.vigia.addPath(APARENCIA)
        self.vigia.fileChanged.connect(lambda *_: (QTimer.singleShot(150, self._estilo),
                                                    os.path.exists(APARENCIA) and self.vigia.addPath(APARENCIA)))
        self.periodico = QTimer(self, interval=INTERVALO * 1000)
        self.periodico.timeout.connect(lambda: self.atualizar())
        self.periodico.start()
        self.ctl.restaurar()
        self.mostrar('inicio')
        if atualizar_ao_abrir:
            QTimer.singleShot(800, lambda: self.atualizar())

    # ---------- config
    def _arq_cfg(self):
        return os.path.join(CFG_DIR, 'macbook-podcasts.json')

    def _ler_cfg(self):
        try:
            with open(self._arq_cfg()) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _gravar_cfg(self):
        try:
            os.makedirs(CFG_DIR, exist_ok=True)
            with open(self._arq_cfg() + '.tmp', 'w') as f:
                json.dump({'volume': self.ctl.volume}, f)
            os.replace(self._arq_cfg() + '.tmp', self._arq_cfg())
        except OSError:
            pass

    # ---------- montagem
    def _montar(self):
        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        barra = QWidget()
        barra.setObjectName('barra')
        barra.setAttribute(Qt.WA_StyledBackground, True)
        barra.setFixedHeight(64)
        h = QHBoxLayout(barra)
        h.setContentsMargins(16, 8, 14, 8)
        h.setSpacing(4)
        self.b_voltar = Botao('voltar', 22, 'Retroceder 15 segundos (⌘←)')
        self.b_tocar = Botao('play', 24, 'Reproduzir (Espaço)')
        self.b_avancar = Botao('avancar', 22, 'Avançar 30 segundos (⌘→)')
        self.b_voltar.clicado.connect(lambda: self.ctl.pular(-15))
        self.b_tocar.clicado.connect(self.reproduzir)
        self.b_avancar.clicado.connect(lambda: self.ctl.pular(30))
        for b in (self.b_voltar, self.b_tocar, self.b_avancar):
            h.addWidget(b)
        h.addSpacing(8)
        self.b_vel = Botao('', 14, 'Velocidade de reprodução', caixa=44)
        self.b_vel.setFixedSize(48, 34)
        self.b_vel.clicado.connect(self.menu_velocidade)
        h.addWidget(self.b_vel)
        h.addStretch(1)
        self.visor = Visor(self)
        self.visor.buscar.connect(self.ctl.buscar)
        self.visor.clicado.connect(self.ir_para_atual)
        h.addWidget(self.visor, 5)
        h.addStretch(1)
        self.b_sono = Botao('lua', 16, 'Timer de Sono')
        self.b_sono.clicado.connect(self.menu_sono)
        h.addWidget(self.b_sono)
        self.ic_vol = QLabel()
        h.addWidget(self.ic_vol)
        self.vol = Volume()
        self.vol.valor = self.ctl.volume
        self.vol.mudou.connect(self.mudar_volume)
        h.addWidget(self.vol)
        self.b_caps = Botao('capitulos', 17, 'Capítulos')
        self.b_caps.clicado.connect(lambda: self.alternar_painel('capitulos'))
        h.addWidget(self.b_caps)
        self.b_fila = Botao('fila', 17, 'A Seguir')
        self.b_fila.clicado.connect(lambda: self.alternar_painel('fila'))
        h.addWidget(self.b_fila)
        v.addWidget(barra)

        corpo = QHBoxLayout()
        corpo.setContentsMargins(0, 0, 0, 0)
        corpo.setSpacing(0)
        lado = QWidget()
        lado.setObjectName('lateral')
        lado.setAttribute(Qt.WA_StyledBackground, True)
        lado.setFixedWidth(220)
        lv = QVBoxLayout(lado)
        lv.setContentsMargins(10, 12, 10, 10)
        lv.setSpacing(8)
        self.busca = QLineEdit()
        self.busca.setObjectName('busca')
        self.busca.setPlaceholderText('Buscar')
        self.busca.setClearButtonEnabled(True)
        self.busca.returnPressed.connect(lambda: self.buscar(self.busca.text()))
        self.acao_lupa = self.busca.addAction(QIcon(), QLineEdit.LeadingPosition)
        lv.addWidget(self.busca)
        self.lado = QListWidget()
        self.lado.setObjectName('secoes')
        self.lado.setFrameShape(QFrame.NoFrame)
        self.lado.setIconSize(QSize(18, 18))
        self.lado.currentItemChanged.connect(self._secao_escolhida)
        lv.addWidget(self.lado, 1)
        self.estado_rede = QLabel()
        self.estado_rede.setObjectName('estado')
        self.estado_rede.setWordWrap(True)
        lv.addWidget(self.estado_rede)
        corpo.addWidget(lado)
        self.divisor = QFrame()
        self.divisor.setObjectName('divisor')
        self.divisor.setFixedWidth(1)
        corpo.addWidget(self.divisor)

        self.paginas = QStackedWidget()
        # Início
        self.p_inicio = QScrollArea()
        self.p_inicio.setWidgetResizable(True)
        self.p_inicio.setFrameShape(QFrame.NoFrame)
        ini = QWidget()
        ini.setObjectName('conteudo')
        iv = QVBoxLayout(ini)
        iv.setContentsMargins(0, 22, 0, 24)
        iv.setSpacing(6)
        self.t_inicio = self._titulo('Início')
        iv.addWidget(self.t_inicio)
        self.s_seguir = self._subtitulo('A Seguir')
        iv.addWidget(self.s_seguir)
        self.cartoes = LinhaCartoes(self)
        self.cartoes.setContentsMargins(16, 0, 0, 0)
        cw = QWidget()
        ch = QHBoxLayout(cw)
        ch.setContentsMargins(16, 0, 0, 0)
        ch.addWidget(self.cartoes)
        iv.addWidget(cw)
        self.s_recentes = self._subtitulo('Atualizados Recentemente')
        iv.addWidget(self.s_recentes)
        rw = QWidget()
        rh = QHBoxLayout(rw)
        rh.setContentsMargins(14, 0, 0, 0)
        self.recentes = GradeProgramas(self, 150, horizontal=True)
        self.recentes.aberto.connect(lambda d: self.abrir_programa(d['id']))
        rh.addWidget(self.recentes)
        iv.addWidget(rw)
        self.vazio_inicio = self._vazio()
        iv.addWidget(self.vazio_inicio)
        iv.addStretch(1)
        self.p_inicio.setWidget(ini)
        # grade (Programas) e busca/Novos
        self.p_grade = QWidget()
        gv = QVBoxLayout(self.p_grade)
        gv.setContentsMargins(0, 22, 0, 0)
        gv.setSpacing(6)
        self.t_grade = self._titulo('Programas')
        gv.addWidget(self.t_grade)
        self.chips = QWidget()
        chl = QHBoxLayout(self.chips)
        chl.setContentsMargins(24, 4, 24, 6)
        chl.setSpacing(6)
        self.b_chips = []
        for rot, termo in CATEGORIAS:
            b = QPushButton(rot)
            b.setObjectName('chip')
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=termo, bb=b: self._chip(t, bb))
            chl.addWidget(b)
            self.b_chips.append(b)
        chl.addStretch(1)
        gv.addWidget(self.chips)
        self.aviso = QLabel()
        self.aviso.setObjectName('aviso')
        self.aviso.setWordWrap(True)
        self.aviso.setAlignment(Qt.AlignCenter)
        self.aviso.setContentsMargins(40, 60, 40, 0)
        gv.addWidget(self.aviso)
        gw = QWidget()
        gh = QHBoxLayout(gw)
        gh.setContentsMargins(14, 0, 0, 0)
        self.grade = GradeProgramas(self, 172)
        self.grade.aberto.connect(self._grade_aberta)
        gh.addWidget(self.grade)
        gv.addWidget(gw, 1)
        self.vazio_grade = self._vazio()
        gv.addWidget(self.vazio_grade, 1)
        # listas de episódios
        self.p_lista = QWidget()
        lv2 = QVBoxLayout(self.p_lista)
        lv2.setContentsMargins(0, 22, 0, 0)
        lv2.setSpacing(4)
        self.t_lista = self._titulo('Salvos')
        lv2.addWidget(self.t_lista)
        self.lista = ListaEpisodios(self, com_capa=True)
        lv2.addWidget(self.lista, 1)
        self.vazio_lista = QLabel()
        self.vazio_lista.setObjectName('aviso')
        self.vazio_lista.setAlignment(Qt.AlignCenter)
        self.vazio_lista.setWordWrap(True)
        lv2.addWidget(self.vazio_lista, 1)
        # programa
        self.p_programa = QScrollArea()
        self.p_programa.setWidgetResizable(True)
        self.p_programa.setFrameShape(QFrame.NoFrame)
        pw = QWidget()
        pw.setObjectName('conteudo')
        pv = QVBoxLayout(pw)
        pv.setContentsMargins(0, 0, 0, 20)
        pv.setSpacing(0)
        self.cab = Cabecalho(self)
        pv.addWidget(self.cab)
        self.s_eps = self._subtitulo('Episódios')
        self.s_eps.setContentsMargins(24, 18, 0, 4)
        pv.addWidget(self.s_eps)
        self.eps_programa = ListaEpisodios(self, com_capa=False, fixa=True)
        pv.addWidget(self.eps_programa)
        pv.addStretch(1)
        self.p_programa.setWidget(pw)
        for w in (self.p_inicio, self.p_grade, self.p_lista, self.p_programa):
            self.paginas.addWidget(w)
        corpo.addWidget(self.paginas, 1)
        self.painel = Painel(self)
        self.painel.hide()
        corpo.addWidget(self.painel)
        v.addLayout(corpo, 1)
        self.setCentralWidget(central)

    def _titulo(self, t):
        l = QLabel(t)
        l.setObjectName('titulo')
        l.setContentsMargins(24, 0, 24, 6)
        return l

    def _subtitulo(self, t):
        l = QLabel(t)
        l.setObjectName('subtitulo')
        l.setContentsMargins(24, 12, 24, 4)
        return l

    def _vazio(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(40, 50, 40, 20)
        v.setSpacing(10)
        ic = QLabel()
        ic.setObjectName('iconeVazio')
        ic.setAlignment(Qt.AlignCenter)
        v.addWidget(ic)
        t = QLabel('Comece a ouvir')
        t.setObjectName('tituloVazio')
        t.setAlignment(Qt.AlignCenter)
        v.addWidget(t)
        s = QLabel('Busque programas para seguir, ou siga um pelo endereço do feed.\n'
                   'Os episódios novos aparecem aqui.')
        s.setObjectName('aviso')
        s.setAlignment(Qt.AlignCenter)
        s.setWordWrap(True)
        v.addWidget(s)
        bh = QHBoxLayout()
        bh.addStretch(1)
        b1 = QPushButton('Descobrir Programas')
        b1.setObjectName('primario')
        b1.clicked.connect(lambda: self.mostrar('novos'))
        b2 = QPushButton('Seguir por URL…')
        b2.setObjectName('secundario')
        b2.clicked.connect(self.pedir_url)
        for b in (b1, b2):
            b.setCursor(Qt.PointingHandCursor)
            bh.addWidget(b)
        bh.addStretch(1)
        v.addLayout(bh)
        v.addStretch(1)
        return w

    def _menus(self):
        def acao(menu, nome, atalho, f, grupo=None):
            a = QAction(nome, self)
            if atalho:
                a.setShortcuts([QKeySequence(x) for x in (atalho if isinstance(atalho, (list, tuple)) else [atalho])])
                a.setShortcutContext(Qt.WindowShortcut)
            a.triggered.connect(f)
            menu.addAction(a)
            self.addAction(a)
            return a
        mb = self.menuBar()
        m = mb.addMenu('Arquivo')
        acao(m, 'Seguir um Programa por URL…', 'Ctrl+Shift+N', self.pedir_url)
        m.addSeparator()
        acao(m, 'Importar Assinaturas (OPML)…', None, self.importar_opml)
        acao(m, 'Exportar Assinaturas (OPML)…', None, self.exportar_opml)
        m.addSeparator()
        acao(m, 'Atualizar Todos os Programas', 'Ctrl+R', lambda: self.atualizar())
        m.addSeparator()
        acao(m, 'Fechar Janela', 'Ctrl+W', self.close)
        acao(m, f'Sair do {nome_app()}', 'Ctrl+Q', self.close)
        m = mb.addMenu('Editar')
        acao(m, 'Buscar', 'Ctrl+F', self.focar_busca)
        m = mb.addMenu('Visualizar')
        acao(m, 'Início', 'Ctrl+1', lambda: self.mostrar('inicio'))
        acao(m, 'Novos', 'Ctrl+2', lambda: self.mostrar('novos'))
        acao(m, 'Programas', 'Ctrl+3', lambda: self.mostrar('programas'))
        acao(m, 'Salvos', 'Ctrl+4', lambda: self.mostrar('salvos'))
        acao(m, 'Baixados', 'Ctrl+5', lambda: self.mostrar('baixados'))
        acao(m, 'Últimos Episódios', 'Ctrl+6', lambda: self.mostrar('ultimos'))
        m.addSeparator()
        acao(m, 'Mostrar A Seguir', 'Ctrl+Alt+U', lambda: self.alternar_painel('fila'))
        acao(m, 'Mostrar Capítulos', 'Ctrl+Alt+C', lambda: self.alternar_painel('capitulos'))
        acao(m, 'Voltar', 'Ctrl+[', self.voltar)
        m = mb.addMenu('Controles')
        self.a_tocar = acao(m, 'Reproduzir', 'Space', self.reproduzir)
        acao(m, 'Avançar 30 Segundos', ['Ctrl+Right', 'End'], lambda: self.ctl.pular(30))
        acao(m, 'Retroceder 15 Segundos', ['Ctrl+Left', 'Home'], lambda: self.ctl.pular(-15))
        acao(m, 'Próximo Capítulo', ['Ctrl+Shift+Right', 'Shift+End'], lambda: self.ctl.ir_capitulo(1))
        acao(m, 'Capítulo Anterior', ['Ctrl+Shift+Left', 'Shift+Home'], lambda: self.ctl.ir_capitulo(-1))
        m.addSeparator()
        acao(m, 'Mais Rápido', 'Ctrl+Alt+Right', lambda: (self.ctl.mais_rapido(1), self.atualizar_barra()))
        acao(m, 'Mais Devagar', 'Ctrl+Alt+Left', lambda: (self.ctl.mais_rapido(-1), self.atualizar_barra()))
        acao(m, 'Velocidade Normal', 'Ctrl+Alt+0', lambda: (self.ctl.set_velocidade(1.0), self.atualizar_barra()))
        m.addSeparator()
        acao(m, 'Aumentar Volume', ['Ctrl+Up', 'Ctrl+Home'], lambda: self.mudar_volume(self.ctl.volume + 10))
        acao(m, 'Diminuir Volume', ['Ctrl+Down', 'Ctrl+End'], lambda: self.mudar_volume(self.ctl.volume - 10))
        m.addSeparator()
        ms = m.addMenu('Timer de Sono')
        g = QActionGroup(self)
        self.a_sono = {}
        for k, rot in SONO:
            a = QAction(rot, self, checkable=True)
            a.triggered.connect(lambda _=False, kk=k: self.ctl.dormir(kk))
            g.addAction(a)
            ms.addAction(a)
            self.a_sono[k] = a
        self.a_sono[0].setChecked(True)
        acao(m, 'Ir para o Episódio Atual', 'Ctrl+L', self.ir_para_atual)
        m = mb.addMenu('Janela')
        acao(m, 'Minimizar', 'Ctrl+M', self.showMinimized)

    def _estilo(self):
        c = cores()
        self.capas.mem.clear()
        self.setStyleSheet(f"""
            QMainWindow#janela, QStackedWidget, QWidget#conteudo, QScrollArea {{ background: {css(c['fundo'])}; }}
            QStackedWidget > QWidget {{ background: {css(c['fundo'])}; }}
            QWidget#barra {{ background: {css(c['barra'])}; border-bottom: 1px solid {css(c['linha'])}; }}
            QWidget#lateral {{ background: {css(c['lateral'])}; }}
            QFrame#divisor {{ background: {css(c['linha'])}; border: none; }}
            QWidget#painel {{ background: {css(c['lateral'])}; border-left: 1px solid {css(c['linha'])}; }}
            QListWidget#secoes {{ background: transparent; color: {css(c['texto'])}; font-size: 13px; outline: none; }}
            QListWidget#secoes::item {{ padding: 5px 6px; border-radius: 7px; }}
            QListWidget#secoes::item:selected {{ background: {css(c['sel'])}; color: {css(c['texto'])}; }}
            QLineEdit#busca {{ background: {css(c['sel'])}; border: none; border-radius: 7px; padding: 5px 6px;
                color: {css(c['texto'])}; font-size: 13px; }}
            QListWidget {{ background: transparent; color: {css(c['texto'])}; outline: none; }}
            QListWidget::item:selected {{ background: transparent; }}
            QListWidget#listaPainel::item {{ padding: 4px; border-radius: 8px; }}
            QListWidget#listaPainel::item:selected, QListWidget#listaPainel::item:hover {{ background: {css(c['sel'])};
                color: {css(c['texto'])}; }}
            QLabel {{ color: {css(c['texto'])}; }}
            QLabel#titulo {{ font-size: 28px; font-weight: 700; }}
            QLabel#subtitulo {{ font-size: 19px; font-weight: 700; }}
            QLabel#tituloPainel {{ font-size: 17px; font-weight: 700; }}
            QLabel#subPainel, QLabel#aviso, QLabel#estado {{ color: {css(c['sub'])}; font-size: 13px; }}
            QLabel#estado {{ font-size: 11px; }}
            QLabel#tituloVazio {{ font-size: 22px; font-weight: 700; }}
            QPushButton#primario {{ background: {css(COR)}; color: white; border: none; border-radius: 15px;
                padding: 6px 18px; font-size: 13px; font-weight: 600; }}
            QPushButton#secundario {{ background: {css(c['pilula'])}; color: {css(COR)}; border: none;
                border-radius: 15px; padding: 6px 18px; font-size: 13px; font-weight: 600; }}
            QPushButton#link {{ background: transparent; color: {css(COR)}; border: none; font-size: 13px; }}
            QPushButton#chip {{ background: {css(c['pilula'])}; color: {css(c['texto'])}; border: none;
                border-radius: 11px; padding: 0 12px; min-height: 24px; max-height: 24px; font-size: 12px;
                font-weight: 500; }}
            QPushButton#chip:checked {{ background: {css(COR)}; color: white; }}
            QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: {css(c['linha'])}; border-radius: 3px; min-height: 30px; }}
            QScrollBar::handle:vertical:hover {{ background: {css(c['sub'])}; }}
            QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
            QScrollBar::handle:horizontal {{ background: {css(c['linha'])}; border-radius: 3px; min-width: 30px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
            QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
        """)
        self.ic_vol.setPixmap(simbolo('som', c['sub'], 14))
        self.acao_lupa.setIcon(QIcon(simbolo('lupa', c['sub'], 14)))
        for w in self.findChildren(QLabel, 'iconeVazio'):
            w.setPixmap(icone_app(88))
        self._encher_lado()
        self.cab.atualizar()
        self.redesenhar()

    def changeEvent(self, e):
        if e.type() in (QEvent.PaletteChange, QEvent.ApplicationPaletteChange) and not getattr(self, '_estilando', 0):
            self._estilando = 1
            self._estilo()
            self._estilando = 0
        super().changeEvent(e)

    # ---------- lateral
    def _encher_lado(self):
        c = cores()
        atual = self.secao
        self.lado.blockSignals(True)
        self.lado.clear()
        for k, rot, ic in self.SECOES:
            if k is None:
                it = QListWidgetItem(rot)
                f = it.font()
                f.setPixelSize(11)
                f.setBold(True)
                it.setFont(f)
                it.setForeground(c['sub'])
                it.setFlags(Qt.NoItemFlags)
                it.setSizeHint(QSize(180, 30))
            else:
                it = QListWidgetItem(QIcon(simbolo(ic, COR, 18)), rot)
                it.setData(Qt.UserRole, k)
                it.setSizeHint(QSize(180, 30))
            self.lado.addItem(it)
        self.lado.blockSignals(False)
        self._marcar(atual)

    def _marcar(self, k):
        self.lado.blockSignals(True)
        self.lado.setCurrentRow(-1)
        for i in range(self.lado.count()):
            if self.lado.item(i).data(Qt.UserRole) == k:
                self.lado.setCurrentRow(i)
        self.lado.blockSignals(False)

    def _secao_escolhida(self, it, _ant):
        if it and it.data(Qt.UserRole):
            self.mostrar(it.data(Qt.UserRole))

    # ---------- páginas
    def mostrar(self, k, guardar=True):
        if guardar and (self.secao, self.pid_aberto) != (k, None):
            self.historico.append((self.secao, self.pid_aberto))
        self.secao = k
        self.pid_aberto = None
        self._marcar(k)
        b = self.bib
        if k == 'inicio':
            seg = b.a_seguir()
            self.cartoes.definir(seg)
            progs = b.seguidos()[:20]
            self.recentes.definir([self._item_prog(p) for p in progs])
            tem = bool(progs)
            for w in (self.s_seguir, self.cartoes.parentWidget(), self.s_recentes, self.recentes.parentWidget()):
                w.setVisible(tem)
            self.s_seguir.setVisible(tem and bool(seg))
            self.cartoes.parentWidget().setVisible(tem and bool(seg))
            self.vazio_inicio.setVisible(not tem)
            self.paginas.setCurrentWidget(self.p_inicio)
        elif k == 'programas':
            self.t_grade.setText('Programas')
            self.chips.hide()
            self.aviso.hide()
            progs = b.seguidos()
            self.grade.definir([self._item_prog(p) for p in progs])
            self.grade.parentWidget().setVisible(bool(progs))
            self.vazio_grade.setVisible(not progs)
            self.paginas.setCurrentWidget(self.p_grade)
        elif k in ('novos', 'busca'):
            self.t_grade.setText('Novos' if k == 'novos' else 'Resultados da Busca')
            self.chips.setVisible(k == 'novos')
            self.vazio_grade.hide()
            self.paginas.setCurrentWidget(self.p_grade)
            if k == 'novos' and self.ultima_busca is None:
                self._chip(CATEGORIAS[0][1], self.b_chips[0])
            elif k == 'novos':
                self.grade.parentWidget().setVisible(True)
        else:
            nomes = {'salvos': ('Salvos', b.salvos(), 'Os episódios que você salvar aparecem aqui.'),
                     'baixados': ('Baixados', b.baixados(), 'Os episódios baixados aparecem aqui e tocam sem internet.'),
                     'ultimos': ('Últimos Episódios', b.ultimos(), 'Siga programas para ver os episódios mais recentes.')}
            t, eps, vazio = nomes.get(k, nomes['ultimos'])
            self.t_lista.setText(t)
            self.lista.definir(eps)
            self.lista.setVisible(bool(eps))
            self.vazio_lista.setText(vazio)
            self.vazio_lista.setVisible(not eps)
            self.paginas.setCurrentWidget(self.p_lista)

    def _item_prog(self, p):
        n = len(self.bib.novos_do_programa(p['id']))
        quando = D.data_txt(self.bib.ultima_data(p['id']))
        return {'id': p['id'], 'titulo': p.get('titulo', ''), 'autor': p.get('autor', ''), 'capa': p.get('capa', ''),
                'novos': n, 'sub': (quando.capitalize() if quando else p.get('autor', ''))}

    def abrir_programa(self, pid, guardar=True):
        p = self.bib.programa(pid)
        if not p:
            return
        if guardar:
            self.historico.append((self.secao, self.pid_aberto))
        self.pid_aberto = pid
        self._marcar(None)
        self.cab.definir(pid)
        self.eps_programa.definir(p.get('episodios', []))
        self.s_eps.setText('Episódios' if p.get('episodios') else 'Nenhum episódio')
        self.paginas.setCurrentWidget(self.p_programa)
        self.p_programa.verticalScrollBar().setValue(0)
        QTimer.singleShot(4000, lambda: self._visto(pid))

    def _visto(self, pid):
        if self.pid_aberto == pid and self.bib.programa(pid) and self.bib.programa(pid).get('seguindo'):
            self.bib.ver_programa(pid)
            self.ctl.guardar()

    def voltar(self):
        if not self.historico:
            return
        s, pid = self.historico.pop()
        if pid and self.bib.programa(pid):
            self.abrir_programa(pid, guardar=False)
        else:
            self.mostrar(s or 'inicio', guardar=False)

    def redesenhar(self):
        for w in (self.cartoes, self.recentes, self.grade, self.lista, self.eps_programa):
            w.viewport().update()
        self.visor.update()
        self.cab.update()

    def recarregar_pagina(self):
        if self.paginas.currentWidget() is self.p_programa and self.pid_aberto:
            barra = self.p_programa.verticalScrollBar().value()
            self.abrir_programa(self.pid_aberto, guardar=False)
            self.p_programa.verticalScrollBar().setValue(barra)
        elif self.secao not in ('novos', 'busca'):
            self.mostrar(self.secao, guardar=False)

    def _capa_chegou(self, _url):
        self.redesenhar()
        self.cab.atualizar()

    # ---------- tocar
    def tocar(self, eid):
        if self.ctl.tocar_ep(eid):
            self.ctl.guardar()

    def tocar_ou_pausar(self, eid):
        if self.ctl.atual and self.ctl.atual['id'] == eid:
            self.ctl.alternar()
        else:
            self.tocar(eid)

    def reproduzir(self):
        if not self.ctl.alternar():
            seg = self.bib.a_seguir(1)
            if seg:
                self.tocar(seg[0]['id'])

    def ir_para_atual(self):
        if self.ctl.atual:
            self.abrir_programa(self.ctl.atual['programa'])

    def _ep_mudou(self, e):
        self.atualizar_barra()
        self.redesenhar()
        self.painel.atualizar()
        self.cab.atualizar()
        if self.mpris:
            self.mpris.avisar()

    def _progresso(self, ms, total):
        self.visor.prog(ms, total)
        if self.ctl.atual:
            # só a linha do episódio tocando muda; redesenha as listas visíveis (barato: delegates)
            pw = self.paginas.currentWidget()
            if pw is self.p_programa:
                self.eps_programa.viewport().update()
            elif pw is self.p_lista:
                self.lista.viewport().update()
            elif pw is self.p_inicio:
                self.cartoes.viewport().update()
            if self.painel.isVisible() and self.painel.modo == 'capitulos':
                i = self.ctl.capitulo()
                if i != getattr(self, '_cap_ant', None):
                    self._cap_ant = i
                    self.painel.atualizar()

    def atualizar_barra(self):
        c = self.ctl
        self.b_tocar.nome = 'pausa' if c.esta_tocando else 'play'
        self.b_tocar.setToolTip('Pausar (Espaço)' if c.esta_tocando else 'Reproduzir (Espaço)')
        self.a_tocar.setText('Pausar' if c.esta_tocando else 'Reproduzir')
        for b in (self.b_voltar, self.b_avancar, self.b_vel):
            b.setEnabled(c.atual is not None)
        v = c.velocidade
        self.b_vel.texto = (f'{v:g}×').replace('.', ',')
        self.b_vel.ativo = abs(v - 1.0) > 1e-6
        self.b_sono.ativo = c.sono_min != 0
        if c.sono_min > 0:
            r = c.sono_restante()
            self.b_sono.setToolTip(f'Timer de Sono: {r // 60}:{r % 60:02d}')
        elif c.sono_min < 0:
            self.b_sono.setToolTip('Timer de Sono: fim do episódio')
        else:
            self.b_sono.setToolTip('Timer de Sono')
        if c.sono_min in self.a_sono:
            self.a_sono[c.sono_min].setChecked(True)
        self.b_caps.setEnabled(bool(c.capitulos()))
        self.b_caps.ativo = self.painel.isVisible() and self.painel.modo == 'capitulos'
        self.b_fila.ativo = self.painel.isVisible() and self.painel.modo == 'fila'
        for b in (self.b_tocar, self.b_vel, self.b_sono, self.b_caps, self.b_fila, self.b_voltar, self.b_avancar):
            b.update()
        self.visor.update()
        self.eps_programa.viewport().update()
        self.lista.viewport().update()
        self.cartoes.viewport().update()
        if self.mpris:
            self.mpris.avisar()

    def menu_velocidade(self):
        m = QMenu(self)
        g = QActionGroup(m)
        for v in D.VELOCIDADES:
            a = m.addAction(f'{v:g}×'.replace('.', ','))
            a.setCheckable(True)
            a.setChecked(abs(v - self.ctl.velocidade) < 1e-6)
            g.addAction(a)
            a.triggered.connect(lambda _=False, vv=v: (self.ctl.set_velocidade(vv), self.atualizar_barra()))
        m.exec_(self.b_vel.mapToGlobal(QPoint(0, self.b_vel.height())))

    def menu_sono(self):
        m = QMenu(self)
        for k, rot in SONO:
            a = m.addAction(rot)
            a.setCheckable(True)
            a.setChecked(self.ctl.sono_min == k)
            a.triggered.connect(lambda _=False, kk=k: self.ctl.dormir(kk))
        m.exec_(self.b_sono.mapToGlobal(QPoint(0, self.b_sono.height())))

    def mudar_volume(self, v):
        self.ctl.set_volume(v)
        self.vol.valor = self.ctl.volume
        self.vol.update()

    def _erro_som(self, msg):
        self.estado_rede.setText(f'Não foi possível tocar: {msg}' if msg else 'Não foi possível tocar o episódio.')

    def alternar_painel(self, modo):
        if self.painel.isVisible() and self.painel.modo == modo:
            self.painel.hide()
        else:
            self.painel.mostrar(modo)
            self.painel.show()
        self.atualizar_barra()

    def fila_mudou(self):
        if self.painel.isVisible():
            self.painel.atualizar()
        if self.paginas.currentWidget() is self.p_inicio:
            self.cartoes.definir(self.bib.a_seguir())
        self.atualizar_barra()

    def limpar_fila(self):
        self.bib.fila.clear()
        self.ctl.guardar()
        self.fila_mudou()

    # ---------- menus de episódio e de programa
    def menu_episodio(self, eid, pos):
        b = self.bib
        e = b.episodio(eid)
        if not e:
            return
        m = QMenu(self)
        tocando = self.ctl.atual and self.ctl.atual['id'] == eid
        m.addAction('Pausar' if tocando and self.ctl.esta_tocando else 'Reproduzir', lambda: self.tocar_ou_pausar(eid))
        if not tocando:
            m.addAction('Reproduzir em Seguida', lambda: self.enfileirar(eid, True))
            m.addAction('Reproduzir Depois', lambda: self.enfileirar(eid, False))
        if eid in b.fila:
            m.addAction('Tirar de A Seguir', lambda: (b.tirar_da_fila(eid), self.fila_mudou()))
        m.addSeparator()
        m.addAction('Remover dos Salvos' if b.salvo(eid) else 'Salvar Episódio', lambda: self.salvar(eid, not b.salvo(eid)))
        if eid in self.downloads:
            m.addAction('Cancelar Download', lambda: self.alternar_download(eid))
        elif b.arquivo(eid):
            m.addAction('Remover Download', lambda: self.remover_download(eid))
        else:
            m.addAction('Baixar Episódio', lambda: self.baixar(eid))
        m.addAction('Marcar como Não Reproduzido' if b.tocado(eid) else 'Marcar como Reproduzido',
                    lambda: self.marcar_tocado(eid, not b.tocado(eid)))
        m.addSeparator()
        if self.pid_aberto != e['programa']:
            m.addAction('Ir para o Programa', lambda: self.abrir_programa(e['programa']))
        m.addAction('Copiar Link', lambda: QApplication.clipboard().setText(e.get('link') or e['url']))
        m.exec_(pos)

    def menu_programa(self, pid, pos):
        p = self.bib.programa(pid)
        if not p:
            return
        m = QMenu(self)
        if p.get('seguindo'):
            m.addAction('Atualizar', lambda: self.atualizar([pid]))
            m.addAction('Marcar Todos como Reproduzidos', lambda: self._todos_tocados(pid))
            m.addSeparator()
            mk = m.addMenu('Manter Episódios Baixados')
            for n, rot in ((0, 'Todos'), (1, 'O Mais Recente'), (3, 'Os 3 Mais Recentes'), (5, 'Os 5 Mais Recentes'),
                           (10, 'Os 10 Mais Recentes')):
                a = mk.addAction(rot, lambda nn=n: self.definir_manter(pid, nn))
                a.setCheckable(True)
                a.setChecked(int(p.get('manter') or 0) == n)
            a = m.addAction('Baixar Episódios Novos', lambda: self._baixar_novos(pid))
            a.setCheckable(True)
            a.setChecked(bool(p.get('baixar_novos')))
            m.addSeparator()
        m.addAction('Copiar Link do Feed', lambda: QApplication.clipboard().setText(p['url']))
        if p.get('link'):
            m.addAction('Abrir Site do Programa', lambda: subprocess.Popen(['xdg-open', p['link']],
                                                                            stdout=subprocess.DEVNULL,
                                                                            stderr=subprocess.DEVNULL))
        if p.get('seguindo'):
            m.addSeparator()
            m.addAction('Deixar de Seguir', lambda: self.deixar_de_seguir(pid))
        m.exec_(pos)

    def _todos_tocados(self, pid):
        for e in self.bib.episodios(pid):
            if not (self.ctl.atual and self.ctl.atual['id'] == e['id']):
                self.bib.marcar_tocado(e['id'], True)
        self.ctl.guardar()
        self.recarregar_pagina()

    def _baixar_novos(self, pid):
        p = self.bib.programa(pid)
        p['baixar_novos'] = not p.get('baixar_novos')
        self.ctl.guardar()

    def definir_manter(self, pid, n):
        self.bib.programa(pid)['manter'] = int(n)
        self.bib.limpar_excedentes(pid, self._protegidos())
        self.ctl.guardar()
        self.recarregar_pagina()

    def _protegidos(self):
        return {self.ctl.atual['id']} if self.ctl.atual else set()

    def enfileirar(self, eid, proximo):
        self.bib.enfileirar(eid, proximo)
        self.ctl.guardar()
        self.fila_mudou()

    def salvar(self, eid, v):
        self.bib.salvar(eid, v)
        self.ctl.guardar()
        if self.secao == 'salvos' and self.paginas.currentWidget() is self.p_lista:
            self.mostrar('salvos', guardar=False)
        self.redesenhar()

    def marcar_tocado(self, eid, v):
        self.bib.marcar_tocado(eid, v)
        self.ctl.guardar()
        self.redesenhar()
        self.fila_mudou()

    # ---------- downloads
    def alternar_download(self, eid):
        if eid in self.downloads:
            self._cancelar.add(eid)
        elif self.bib.arquivo(eid):
            self.menu_episodio(eid, self.cursor().pos())
        else:
            self.baixar(eid)

    def baixar(self, eid):
        e = self.bib.episodio(eid)
        if not e or eid in self.downloads or self.bib.arquivo(eid):
            return
        self.downloads[eid] = 0.0
        destino = self.bib.destino(eid)
        ultimo = [0.0]

        def prog(feito, total):
            if total:
                f = feito / total
                if f - ultimo[0] > 0.01:
                    ultimo[0] = f
                    self.downloads[eid] = f          # lido pela tela; redesenho pelo relógio abaixo

        def ok(caminho):
            self.downloads.pop(eid, None)
            self._cancelar.discard(eid)
            self.bib.registrar_download(eid, caminho)
            self.bib.limpar_excedentes(e['programa'], self._protegidos())
            self.ctl.guardar()
            self.redesenhar()

        def falha(err):
            self.downloads.pop(eid, None)
            self._cancelar.discard(eid)
            if not isinstance(err, InterruptedError):
                self.estado_rede.setText(f'Não foi possível baixar “{e["titulo"]}”.')
            self.redesenhar()
        self.trabalho.fazer(lambda: D.baixar_arquivo(e['url'], destino, prog, lambda: eid in self._cancelar), ok, falha)
        self._relogio_downloads()
        self.redesenhar()

    def _relogio_downloads(self):
        if not hasattr(self, '_rel_dl'):
            self._rel_dl = QTimer(self, interval=300)
            self._rel_dl.timeout.connect(lambda: (self.redesenhar(), (not self.downloads) and self._rel_dl.stop()))
        self._rel_dl.start()

    def remover_download(self, eid):
        if self.ctl.atual and self.ctl.atual['id'] == eid and self.ctl.esta_tocando:
            self.ctl.alternar()
        ok = self.bib.remover_download(eid)
        self.ctl.guardar()
        if not ok:
            self.estado_rede.setText('Não foi possível mandar o arquivo para a Lixeira.')
        if self.secao == 'baixados' and self.paginas.currentWidget() is self.p_lista:
            self.mostrar('baixados', guardar=False)
        self.redesenhar()

    # ---------- seguir, atualizar, busca
    def pedir_url(self):
        url, ok = QInputDialog.getText(self, 'Seguir um Programa por URL',
                                       'Digite o endereço (URL) do feed RSS do programa:', QLineEdit.Normal,
                                       QApplication.clipboard().text().strip() if
                                       QApplication.clipboard().text().strip().startswith('http') else 'https://')
        if ok and url.strip() and url.strip() != 'https://':
            self.seguir_url(url.strip())

    def seguir_url(self, url, abrir=True, pronto=None):
        url = url.strip()
        if url.startswith('feed://'):
            url = 'https://' + url[7:]
        elif url.startswith('podcast://') or url.startswith('pcast://'):
            url = 'https://' + url.split('://', 1)[1]
        elif '://' not in url:
            url = 'https://' + url
        self.estado_rede.setText('Buscando o programa…')

        def obter():
            r = D.baixar(url)
            return r, D.ler_feed(r.dados, r.url or url)

        def ok(res):
            r, feed = res
            pid = self.bib.seguir(url, feed)
            p = self.bib.programa(pid)
            p['etag'], p['modificado'] = r.etag, r.modificado
            self.bib.gravar()
            self.estado_rede.setText('')
            self._capitulos_json(pid)
            if abrir:
                self.abrir_programa(pid)
            elif self.paginas.currentWidget() is not self.p_programa:
                self.recarregar_pagina()
            if pronto:
                pronto(pid)

        def falha(err):
            self.estado_rede.setText('')
            if pronto:
                pronto(None)
            if isinstance(err, ValueError):
                self._alerta('Não foi possível seguir o programa', 'O endereço não parece ser um feed de podcast '
                             '(RSS ou Atom). Confira a URL e tente de novo.')
            else:
                self._alerta('Não foi possível seguir o programa', 'Não foi possível acessar o endereço. Verifique '
                             'a conexão com a internet e tente de novo.')
        self.trabalho.fazer(obter, ok, falha)

    def seguir_programa(self, pid):
        p = self.bib.programa(pid)
        if p:
            p['seguindo'] = True
            for e in p.get('episodios', [])[1:]:
                self.bib.estado.setdefault(e['id'], {})['visto'] = True
            self.bib.gravar()
            self.cab.atualizar()

    def deixar_de_seguir(self, pid):
        p = self.bib.programa(pid)
        if not p:
            return
        tem = [e for e in p.get('episodios', []) if self.bib.arquivo(e['id'])]
        if tem and not getattr(self, 'sem_confirmar', False):
            r = QMessageBox.question(self, 'Deixar de Seguir', f'Deixar de seguir “{p["titulo"]}”? '
                                     f'{len(tem)} episódio(s) baixado(s) vão para a Lixeira.',
                                     QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
            if r != QMessageBox.Yes:
                return
        if self.ctl.atual and self.ctl.atual['programa'] == pid:
            self.ctl.t.parar()
            self.ctl.atual = None
            self.bib.atual = None
            self.ctl.esta_tocando = False
        self.bib.deixar_de_seguir(pid)
        self.ctl.guardar()
        self.atualizar_barra()
        if self.pid_aberto == pid:
            self.mostrar('programas')
        else:
            self.recarregar_pagina()

    def atualizar(self, pids=None):
        """Atualiza os feeds (GET condicional: ETag/Last-Modified)."""
        pids = [p for p in (pids or [p['id'] for p in self.bib.seguidos()]) if p not in self.atualizando]
        if not pids:
            return
        self.atualizando.update(pids)
        self.estado_rede.setText('Atualizando…')
        resultado = {'novos': 0, 'erros': 0}

        for pid in pids:
            p = self.bib.programa(pid)
            url, etag, mod = p['url'], p.get('etag', ''), p.get('modificado', '')

            def obter(url=url, etag=etag, mod=mod):
                r = D.baixar(url, etag, mod)
                return r, (D.ler_feed(r.dados, r.url or url) if r.status != 304 else None)

            def ok(res, pid=pid):
                r, feed = res
                p = self.bib.programa(pid)
                if p is not None:
                    if r.status == 304:
                        p['atualizado'] = time.time()
                    else:
                        p['etag'], p['modificado'] = r.etag, r.modificado
                        if feed.get('nova_url') and feed['nova_url'] != p['url']:
                            p['url'] = feed['nova_url']
                        novos = self.bib.mesclar(pid, feed)
                        resultado['novos'] += len(novos)
                        for eid in self.bib.para_baixar(pid, novos):
                            self.baixar(eid)
                        self._capitulos_json(pid)
                    self.bib.limpar_excedentes(pid, self._protegidos())
                self._fim_atualizar(pid, resultado)

            def falha(err, pid=pid):
                resultado['erros'] += 1
                self._fim_atualizar(pid, resultado)
            self.trabalho.fazer(obter, ok, falha)

    def _fim_atualizar(self, pid, resultado):
        self.atualizando.discard(pid)
        if self.atualizando:
            return
        self.bib.gravar()
        self.rede_ok = resultado['erros'] < max(1, len(self.bib.seguidos()))
        if resultado['erros'] and not self.rede_ok:
            self.estado_rede.setText('Sem conexão. Mostrando os episódios já carregados.')
        else:
            self.estado_rede.setText('')
        self.recarregar_pagina()
        self.cab.atualizar()

    def _capitulos_json(self, pid):
        """Baixa os capítulos JSON (podcast:chapters) dos episódios mais recentes que ainda não os têm."""
        for e in self.bib.episodios(pid)[:5]:
            if e.get('capitulos_url') and not e.get('capitulos'):
                def ok(cs, e=e):
                    if cs:
                        e['capitulos'] = cs
                        if self.ctl.atual and self.ctl.atual['id'] == e['id']:
                            self.ctl.atual['capitulos'] = cs
                            self.atualizar_barra()
                            self.painel.atualizar()
                self.trabalho.fazer(lambda u=e['capitulos_url']: D.ler_capitulos_json(D.baixar(u).dados), ok)

    def focar_busca(self):
        self.busca.setFocus()
        self.busca.selectAll()

    def _chip(self, termo, botao):
        for b in self.b_chips:
            b.setChecked(b is botao)
        self.buscar(termo, pagina='novos')

    def buscar(self, termo, pagina='busca'):
        termo = (termo or '').strip()
        if not termo:
            return
        if termo.startswith(('http://', 'https://', 'feed://')):
            self.seguir_url(termo)
            return
        if pagina == 'busca' and self.secao != 'busca':
            self.historico.append((self.secao, self.pid_aberto))
            self.secao = 'busca'
            self.pid_aberto = None
            self._marcar(None)
        self.t_grade.setText('Novos' if pagina == 'novos' else f'Resultados para “{termo}”')
        self.chips.setVisible(pagina == 'novos')
        self.vazio_grade.hide()
        self.paginas.setCurrentWidget(self.p_grade)
        self.ultima_busca = termo
        locais = []
        if pagina == 'busca':
            t = D.texto_limpo(termo).lower()
            locais = [dict(self._item_prog(p), sub='Seguindo') for p in self.bib.seguidos()
                      if t in p.get('titulo', '').lower() or t in p.get('autor', '').lower()]
        self.grade.definir(locais)
        self.grade.parentWidget().setVisible(True)
        self.aviso.setText('Buscando…')
        self.aviso.setVisible(not locais)
        base = os.environ.get('POMAR_PODCASTS_BUSCA')
        url = D.busca_url(termo)
        if base:
            url = base + url.split('?', 1)[1] if '?' in base else base + '?' + url.split('?', 1)[1]

        def ok(r):
            if self.ultima_busca != termo:
                return
            rs = D.ler_busca(r.dados)
            seguidos = {p['url']: p for p in self.bib.seguidos()}
            ja = {d['id'] for d in locais}
            itens = list(locais)
            for x in rs:
                p = seguidos.get(x['feed'])
                if p is None:
                    itens.append(dict(x, sub=x['autor']))
                elif p['id'] not in ja:              # já seguido: abre a página dele, marcado "Seguindo"
                    ja.add(p['id'])
                    itens.append(dict(self._item_prog(p), sub='Seguindo'))
            self.grade.definir(itens)
            self.aviso.setText('Nenhum programa encontrado.' if not itens else '')
            self.aviso.setVisible(not itens)

        def falha(_err):
            if self.ultima_busca != termo:
                return
            self.aviso.setText('Sem conexão com a internet.\nOs programas que você segue continuam em '
                               'Biblioteca, e os episódios baixados tocam normalmente.')
            self.aviso.setVisible(True)
            self.grade.parentWidget().setVisible(bool(locais))
        self.trabalho.fazer(lambda: D.baixar(url, tempo=15), ok, falha)

    def _grade_aberta(self, d):
        if d.get('id') and self.bib.programa(d['id']):
            self.abrir_programa(d['id'])
        elif d.get('feed'):
            self.abrir_resultado(d)

    def abrir_resultado(self, d):
        """Resultado da busca: mostra a página do programa sem seguir (botão Seguir para seguir)."""
        self.estado_rede.setText('Abrindo o programa…')

        def obter():
            r = D.baixar(d['feed'])
            return r, D.ler_feed(r.dados, r.url or d['feed'])

        def ok(res):
            r, feed = res
            if not feed.get('capa'):
                feed['capa'] = d.get('capa', '')
            pid = self.bib.seguir(d['feed'], None, seguindo=False)
            self.bib.mesclar(pid, feed, primeira=True)
            p = self.bib.programa(pid)
            p['etag'], p['modificado'] = r.etag, r.modificado
            self.estado_rede.setText('')
            self.abrir_programa(pid)

        def falha(_e):
            self.estado_rede.setText('')
            self._alerta('Não foi possível abrir o programa', 'Verifique a conexão com a internet e tente de novo.')
        self.trabalho.fazer(obter, ok, falha)

    # ---------- OPML
    def importar_opml(self, caminho=None):
        if not caminho:
            caminho, _ = QFileDialog.getOpenFileName(self, 'Importar Assinaturas', os.path.expanduser('~'),
                                                     'OPML (*.opml *.xml);;Todos os arquivos (*)')
        if not caminho:
            return 0
        try:
            with open(caminho, 'rb') as f:
                lista = D.opml_ler(f.read())
        except (OSError, ValueError):
            self._alerta('Não foi possível importar', 'O arquivo não é um OPML válido.')
            return 0
        novos = [u for _t, u in lista if not self.bib.programa(D.Biblioteca.id_programa(u))]
        for u in novos:
            self.seguir_url(u, abrir=False)
        self.estado_rede.setText(f'Importando {len(novos)} programa(s)…' if novos else 'Nada novo para importar.')
        return len(novos)

    def exportar_opml(self, caminho=None):
        if not caminho:
            caminho, _ = QFileDialog.getSaveFileName(self, 'Exportar Assinaturas',
                                                     os.path.join(os.path.expanduser('~'), 'Podcasts.opml'),
                                                     'OPML (*.opml)')
        if not caminho:
            return False
        with open(caminho, 'w', encoding='utf-8') as f:
            f.write(D.opml_exportar(self.bib.seguidos(), f'Assinaturas — {nome_app()}'))
        return True

    def _alerta(self, titulo, texto):
        if os.environ.get('QT_QPA_PLATFORM') == 'offscreen':
            self.ultimo_alerta = (titulo, texto)
            return
        QMessageBox.warning(self, titulo, texto)

    # ---------- teclas e fechar
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.paginas.currentWidget() is self.p_programa:
            self.voltar()
            return
        super().keyPressEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.BackButton:
            self.voltar()
        super().mouseReleaseEvent(e)

    def closeEvent(self, e):
        self.ctl.guardar()
        self._gravar_cfg()
        self.ctl.t.parar()
        self._cancelar.update(self.downloads)
        self.trabalho.pool.shutdown(wait=False, cancel_futures=True)
        super().closeEvent(e)


# ---------------------------------------------------------------- ícone do app (desenho próprio)
def icone_app(tam):
    px = QPixmap(tam, tam)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(tam * 0.06, tam * 0.06, tam * 0.88, tam * 0.88)
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, QColor('#f6a04d'))
    g.setColorAt(1, QColor('#d9432f'))
    cam = QPainterPath()
    cam.addRoundedRect(r, tam * 0.2, tam * 0.2)
    p.fillPath(cam, g)
    s = int(tam * 0.56)
    p.drawPixmap(int((tam - s) / 2), int((tam - s) / 2 - tam * 0.02), simbolo('fones', QColor(255, 255, 255), s))
    p.end()
    return px


def main():
    if '--version' in sys.argv:
        print(f'{APP_ID} {__version__}')
        return
    for k, v in (('XDG_CURRENT_DESKTOP', 'KDE'), ('KDE_FULL_SESSION', 'true'), ('KDE_SESSION_VERSION', '5')):
        os.environ.setdefault(k, v)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    __import__('importlib.util').util.find_spec('macmenu') and __import__('macmenu').instalar(app)
    app.setApplicationName(nome_app())
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(QIcon.fromTheme(APP_ID, QIcon(icone_app(128))))
    urls = [a for a in sys.argv[1:] if not a.startswith('-')]
    global _LACO_DBUS
    try:
        from dbus.mainloop.pyqt5 import DBusQtMainLoop
        DBusQtMainLoop(set_as_default=True)
        _LACO_DBUS = True
        import dbus
        bus = dbus.SessionBus()
        if bus.name_has_owner(BARRAMENTO):       # uma janela só
            o = bus.get_object(BARRAMENTO, '/org/mpris/MediaPlayer2')
            for u in urls[:1]:
                o.OpenUri(u, dbus_interface='org.mpris.MediaPlayer2.Player')
            o.Raise(dbus_interface='org.mpris.MediaPlayer2')
            return
    except Exception:
        pass
    j = Podcasts()
    j.mpris = criar_mpris(j)
    j.show()
    abrir = os.environ.get('POMAR_PODCASTS_ABRIR', '')        # só para as capturas
    if abrir:
        def ir():
            alvo, _, arg = abrir.partition(':')
            if alvo == 'programa':
                ps = j.bib.seguidos()
                if ps:
                    j.abrir_programa(ps[min(int(arg or 0), len(ps) - 1)]['id'])
            elif alvo in ('fila', 'capitulos'):
                j.alternar_painel(alvo)
            else:
                j.mostrar(alvo)
        QTimer.singleShot(2500, ir)
    for u in urls[:1]:
        QTimer.singleShot(500, lambda u=u: j.seguir_url(u))
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
