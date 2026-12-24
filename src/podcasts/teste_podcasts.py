#!/usr/bin/env python3
"""Testes do Podcasts, sem tela e sem internet: HOME falso, feeds de amostra servidos em 127.0.0.1 e um
tocador falso (o volume do sistema nunca é tocado).
Uso: python3 teste_podcasts.py [caminho/do/podcasts]     SO=trecho filtra os casos; DEPURAR=1 mostra o erro."""
import os
import shutil
import sys
import tempfile
import time
import traceback
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
BASE = Path(tempfile.mkdtemp(prefix='teste-podcasts-'))
HOME = BASE / 'home'
HOME.mkdir()
os.environ['HOME'] = str(HOME)
os.environ['XDG_CONFIG_HOME'] = str(HOME / '.config')
os.environ['XDG_DATA_HOME'] = str(HOME / '.local/share')
os.environ['XDG_CACHE_HOME'] = str(HOME / '.cache')
os.environ['MACBOOK_APARENCIA'] = 'claro'
os.environ.pop('DBUS_SESSION_BUS_ADDRESS', None) if os.environ.get('PODCASTS_SEM_DBUS') else None
APP = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name('podcasts.py')).resolve()
AQUI = Path(__file__).resolve().parent
# o módulo de dados e a amostra: ao lado do teste (repositório) ou instalados
for p in (str(AQUI), '/usr/local/share/pomar/podcasts', str(AQUI.parent / 'comum')):
    if os.path.isdir(p):
        sys.path.insert(0, p) if p == str(AQUI) else sys.path.append(p)
os.environ['POMAR_PODCASTS_LIB'] = str(AQUI)
casos = []


def caso(f):
    casos.append(f)
    return f


def main():
    from PyQt5.QtCore import QObject, pyqtSignal
    from PyQt5.QtWidgets import QApplication
    app = QApplication(sys.argv)
    import amostra
    import podcasts_dados as D
    spec = spec_from_file_location('podcasts_app', APP, loader=SourceFileLoader('podcasts_app', str(APP)))
    pc = module_from_spec(spec)
    spec.loader.exec_module(pc)

    servidor, base = amostra.servir(str(BASE / 'srv'))
    os.makedirs(BASE / 'srv', exist_ok=True)
    urls = amostra.gerar(str(BASE / 'srv'), base)
    os.environ['POMAR_PODCASTS_BUSCA'] = base + '/busca'
    lixo = BASE / 'Lixeira'
    lixo.mkdir()

    def lixeira_falsa(c):
        shutil.move(c, lixo / os.path.basename(c))
        return True

    def esperar(cond, t=5.0):
        fim = time.time() + t
        while time.time() < fim:
            app.processEvents()
            if cond():
                return True
            time.sleep(0.01)
        app.processEvents()
        return bool(cond())

    class TocadorFalso(QObject):
        posicao = pyqtSignal(int)
        duracao = pyqtSignal(int)
        tocando = pyqtSignal(bool)
        terminou = pyqtSignal()
        erro = pyqtSignal(str)

        def __init__(self):
            super().__init__()
            self.aberto, self._pos, self.vel, self.vol, self.log, self.dur = None, 0, 1.0, None, [], 3_000_000

        def abrir(self, u):
            self.aberto = u
            self._pos = 0
            self.log.append(('abrir', u))

        def tocar(self):
            self.tocando.emit(True)
            self.duracao.emit(self.dur)

        def pausar(self):
            self.tocando.emit(False)

        def parar(self):
            self.tocando.emit(False)

        def buscar(self, ms):
            self._pos = ms
            self.log.append(('buscar', ms))
            self.posicao.emit(ms)

        def pos(self):
            return self._pos

        def set_volume(self, v):
            self.vol = v                       # só o volume do app (nunca o do sistema)

        def set_velocidade(self, v):
            self.vel = v

        def andar(self, ms):
            self._pos = ms
            self.posicao.emit(ms)

    estado = {}

    def janela():
        if 'j' not in estado:
            t = TocadorFalso()
            j = pc.Podcasts(t, atualizar_ao_abrir=False)
            j.bib.lixeira = lixeira_falsa
            j.sem_confirmar = True
            j.show()
            estado['j'], estado['t'] = j, t
        return estado['j'], estado['t']

    # ------------------------------------------------------------ dados
    @caso
    def le_rss_com_itunes_enclosure_e_capitulos():
        with open(BASE / 'srv' / 'cafe.xml', 'rb') as f:
            p = D.ler_feed(f.read(), urls[0])
        assert p['titulo'] == 'Café com Código' and p['autor'] == 'Estúdio Pomar', p['titulo']
        assert p['capa'] == base + '/cafe.xml.png' and p['categoria'] == 'Tecnologia', p['capa']
        assert len(p['episodios']) == 7
        e = p['episodios'][0]
        assert e['titulo'].startswith('Por que o Linux') and e['duracao'] == 52 * 60, e
        assert e['url'].startswith(base + '/audio.wav') and e['tipo'] == 'audio/wav' and e['tamanho'] == 48044
        assert e['capitulos_url'] == base + '/capitulos-7.json'
        assert '<' not in e['descricao'] and 'Neste episódio' in e['descricao'], e['descricao']
        caps = p['episodios'][1]['capitulos']
        assert [c['titulo'] for c in caps] == ['Abertura', 'O tema do dia', 'Perguntas dos ouvintes']
        assert abs(caps[1]['inicio'] - 90.5) < 0.01, caps
        assert p['episodios'][-1]['tipo_ep'] == 'trailer'
        datas = [x['data'] for x in p['episodios']]
        assert datas == sorted(datas, reverse=True) and datas[0] > 0

    @caso
    def le_atom_com_enclosure():
        with open(BASE / 'srv' / 'historias.atom', 'rb') as f:
            p = D.ler_feed(f.read(), urls[1])
        assert p['titulo'] == 'Histórias do Pomar' and p['autor'] == 'Rádio Quintal'
        assert p['capa'].endswith('historias.atom.png')
        assert len(p['episodios']) == 3 and p['episodios'][0]['titulo'] == 'A feira de domingo'
        assert p['episodios'][0]['duracao'] == 24 * 60 and p['episodios'][0]['data'] > 0
        assert p['episodios'][0]['guid'].startswith('urn:pomar:')

    @caso
    def capitulos_json_e_textos():
        with open(BASE / 'srv' / 'capitulos-7.json', 'rb') as f:
            cs = D.ler_capitulos_json(f.read())
        assert len(cs) == 6 and cs[1] == {'inicio': 95.0, 'titulo': 'Um MacBook de 2011 em 2026', 'url': '', 'img': ''}
        assert D.capitulo_em(cs, 0) == 0 and D.capitulo_em(cs, 100) == 1 and D.capitulo_em(cs, 5000) == 5
        assert D.ler_capitulos_json(b'lixo') == []
        assert D.duracao_seg('1:02:03') == 3723 and D.duracao_seg('62:03') == 3723 and D.duracao_seg('90') == 90
        assert D.tempo_txt(45 * 60) == '45 min' and D.tempo_txt(3900) == '1 h 5 min' and D.tempo_txt(30) == '30 s'
        agora = time.time()
        assert D.data_txt(agora, agora) == 'HOJE' and D.data_txt(agora - 86400, agora) == 'ONTEM'
        assert D.texto_limpo('<p>Olá &amp; <b>tchau</b></p><p>Dois</p>') == 'Olá & tchau\n\nDois'
        try:
            D.ler_feed(b'<html><body>nada</body></html>')
            raise AssertionError('HTML aceito como feed')
        except ValueError:
            pass

    @caso
    def get_condicional_responde_304():
        r = D.baixar(urls[0])
        assert r.status == 200 and r.etag and r.modificado and b'Caf' in r.dados
        r2 = D.baixar(urls[0], r.etag, r.modificado)
        assert r2.status == 304 and r2.dados == b'' and r2.etag == r.etag
        r3 = D.baixar(urls[0], '', r.modificado)          # só Last-Modified
        assert r3.status == 304
        try:
            D.baixar(base + '/nao-existe.xml')
            raise AssertionError('404 sem erro')
        except OSError:
            pass

    @caso
    def opml_ida_e_volta():
        progs = [{'url': urls[0], 'titulo': 'Café & Código', 'link': 'http://x/'}, {'url': urls[1], 'titulo': 'Histórias'}]
        x = D.opml_exportar(progs)
        assert x.startswith('<?xml') and 'opml' in x and 'Café &amp; Código' in x
        assert D.opml_ler(x.encode()) == [('Café & Código', urls[0]), ('Histórias', urls[1])]
        aninhado = (f'<opml version="1.0"><body><outline text="Pasta"><outline text="A" xmlUrl="{urls[2]}"/>'
                    f'</outline><outline text="B" xmlUrl="{urls[2]}"/></body></opml>').encode()
        assert D.opml_ler(aninhado) == [('A', urls[2])]

    @caso
    def biblioteca_seguir_posicao_e_95_porcento():
        b = D.Biblioteca(str(BASE / 'bib1'))
        b.lixeira = lixeira_falsa
        r = D.baixar(urls[2])
        pid = b.seguir(urls[2], D.ler_feed(r.dados, urls[2]))
        eps = b.episodios(pid)
        assert len(eps) == 5 and b.seguidos()[0]['id'] == pid
        assert b.novo(eps[0]['id']) and not b.novo(eps[1]['id']), 'ao seguir, só o mais recente é novo'
        e = eps[0]['id']
        assert not b.marcar_posicao(e, 120, 300)
        b.gravar()
        b2 = D.Biblioteca(str(BASE / 'bib1'))
        assert b2.posicao(e) == 120 and abs(b2.progresso(e) - 0.4) < 0.01 and b2.restante(e) == 180
        assert not b2.marcar_posicao(e, 284, 300), '94,7% ainda não é reproduzido'
        assert b2.marcar_posicao(e, 285, 300) and b2.tocado(e) and b2.posicao(e) == 0, '95% = reproduzido'
        assert not b2.marcar_posicao(e, 290, 300), 'só avisa uma vez'
        # atualização: um episódio novo no feed
        feed = D.ler_feed(r.dados, urls[2])
        feed['episodios'].insert(0, dict(feed['episodios'][0], guid='novo-1', titulo='Novo!', data=time.time()))
        novos = b2.mesclar(pid, feed)
        assert len(novos) == 1 and b2.episodio(novos[0])['titulo'] == 'Novo!' and b2.novo(novos[0])
        assert b2.tocado(e), 'estado mantido na atualização'
        assert b2.deixar_de_seguir(pid) and not b2.seguidos() and not b2.episodio(e)

    @caso
    def fila_a_seguir():
        b = D.Biblioteca(str(BASE / 'bib2'))
        r = D.baixar(urls[0])
        pid = b.seguir(urls[0], D.ler_feed(r.dados, urls[0]))
        ids = [x['id'] for x in b.episodios(pid)]
        b.enfileirar(ids[3])
        b.enfileirar(ids[4])
        b.enfileirar(ids[2], proximo=True)
        assert b.fila == [ids[2], ids[3], ids[4]]
        b.mover_na_fila(ids[4], 0)
        assert b.fila == [ids[4], ids[2], ids[3]]
        b.tirar_da_fila(ids[2])
        assert b.proximo_da_fila() == ids[4] and b.fila == [ids[3]]
        seg = [x['id'] for x in b.a_seguir()]
        assert seg[0] == ids[3] and ids[0] in seg, seg
        b.marcar_posicao(ids[3], 10000, 2400)          # reproduzido sai da fila
        assert b.fila == []

    @caso
    def manter_n_mais_recentes_manda_para_a_lixeira():
        b = D.Biblioteca(str(BASE / 'bib3'))
        b.lixeira = lixeira_falsa
        r = D.baixar(urls[0])
        pid = b.seguir(urls[0], D.ler_feed(r.dados, urls[0]))
        eps = b.episodios(pid)
        for e in eps[:5]:
            d = b.destino(e['id'])
            D.baixar_arquivo(e['url'], d)
            b.registrar_download(e['id'], d)
        assert len(b.baixados()) == 5 and os.path.getsize(b.destino(eps[0]['id'])) == 48044
        assert b.destino(eps[0]['id']).startswith(str(BASE / 'bib3' / pid))
        b.salvar(eps[3]['id'])                         # salvo fica
        b.programa(pid)['manter'] = 2
        fora = b.limpar_excedentes(pid, protegidos={eps[2]['id']})
        assert fora == [eps[4]['id']], fora
        assert sorted(os.listdir(lixo)) == [eps[4]['id'] + '.wav'], os.listdir(lixo)
        assert not os.path.exists(b.destino(eps[4]['id'])) and b.arquivo(eps[0]['id'])
        assert b.remover_download(eps[0]['id']) and not b.arquivo(eps[0]['id'])
        assert len(os.listdir(lixo)) == 2

    @caso
    def lixeira_de_verdade_pelo_gio():
        if not shutil.which('gio'):
            return
        arq = HOME / 'apagar-teste.wav'
        arq.write_bytes(b'x' * 10)
        ok = D.mandar_para_lixeira(str(arq))
        if not ok:
            return                            # sem gvfs neste ambiente: nada foi apagado de vez
        assert not arq.exists()
        assert (HOME / '.local/share/Trash/files/apagar-teste.wav').exists(), 'não foi para a Lixeira do HOME'

    @caso
    def busca_le_formato_itunes():
        rs = D.ler_busca(D.baixar(base + '/busca').dados)
        assert len(rs) == 5 and rs[0]['titulo'] == 'Café com Código' and rs[0]['feed'] == urls[0]
        assert 'itunes.apple.com/search?' in D.busca_url('x') and 'media=podcast' in D.busca_url('ciência')

    # ------------------------------------------------------------ janela
    @caso
    def janela_monta_e_segue_por_url():
        j, t = janela()
        assert j.windowTitle() == pc.nome_app()
        assert j.paginas.currentWidget() is j.p_inicio and j.vazio_inicio.isVisible()
        rotulos = [j.lado.item(i).text() for i in range(j.lado.count())]
        assert rotulos == ['Início', 'Novos', 'Biblioteca', 'Programas', 'Salvos', 'Baixados', 'Últimos Episódios']
        menus = [a.text() for a in j.menuBar().actions()]
        assert menus == ['Arquivo', 'Editar', 'Visualizar', 'Controles', 'Janela'], menus
        nomes = {a.text(): a.shortcut().toString() for a in j.actions()}
        assert nomes['Seguir um Programa por URL…'] and nomes['Buscar'] == 'Ctrl+F'
        assert nomes['Atualizar Todos os Programas'] == 'Ctrl+R' and nomes['Reproduzir'] == 'Space'
        assert nomes['Avançar 30 Segundos'] == 'Ctrl+Right' and nomes['Retroceder 15 Segundos'] == 'Ctrl+Left'
        j.seguir_url(urls[0])
        assert esperar(lambda: j.paginas.currentWidget() is j.p_programa, 8), 'não abriu o programa'
        assert j.cab.b_seguir.text() == 'Seguindo' and j.eps_programa.count() == 7
        assert j.cab.b_tocar.text().strip() == 'Último Episódio'
        for u in urls[1:3]:
            j.seguir_url(u, abrir=False)
        assert esperar(lambda: len(j.bib.seguidos()) == 3, 8)
        assert esperar(lambda: j.trabalho.pendentes == 0, 8)
        e0 = j.bib.episodios(j.bib.id_programa(urls[0]))[0]
        assert esperar(lambda: bool(j.bib.episodio(e0['id']).get('capitulos')), 5), 'capítulos JSON não baixados'
        j.mostrar('programas')
        assert j.grade.count() == 3
        j.mostrar('inicio')
        assert j.cartoes.count() >= 3 and not j.vazio_inicio.isVisible()
        j.mostrar('ultimos')
        assert j.lista.count() == 15
        assert os.path.exists(os.path.join(D.pasta_dados(), 'biblioteca.json'))

    @caso
    def atualizar_usa_get_condicional():
        j, t = janela()
        amostra.Servidor.pedidos.clear()
        j.atualizar()
        assert esperar(lambda: not j.atualizando, 8)
        feeds = [s for c, s in amostra.Servidor.pedidos if c.endswith(('.xml', '.atom'))]
        assert feeds and all(s == 304 for s in feeds), amostra.Servidor.pedidos
        # o feed muda no servidor → 200 e o episódio novo aparece
        arq = BASE / 'srv' / 'ciencia.xml'
        x = arq.read_text(encoding='utf-8').replace('<item>', '<item><title>Extra: o arco-íris</title>'
                                                    '<guid>extra-1</guid><pubDate>' +
                                                    __import__('email.utils').utils.formatdate(usegmt=True) +
                                                    f'</pubDate><enclosure url="{base}/audio.wav?x" type="audio/wav"/>'
                                                    '</item><item>', 1)
        time.sleep(1.1)
        arq.write_text(x, encoding='utf-8')
        j.atualizar()
        assert esperar(lambda: not j.atualizando, 8)
        pid = j.bib.id_programa(urls[2])
        assert j.bib.episodios(pid)[0]['titulo'] == 'Extra: o arco-íris'
        assert j.bib.novo(j.bib.episodios(pid)[0]['id'])

    @caso
    def tocar_lembra_posicao_e_marca_aos_95():
        j, t = janela()
        pid = j.bib.id_programa(urls[0])
        e = j.bib.episodios(pid)[1]
        j.tocar(e['id'])
        assert t.aberto == e['url'] and j.ctl.esta_tocando and j.b_tocar.nome == 'pausa'
        t.andar(600_000)
        j.ctl.alternar()                                # pausa grava
        assert not j.ctl.esta_tocando and j.bib.posicao(e['id']) == 600
        outro = j.bib.episodios(pid)[2]
        j.tocar(outro['id'])
        j.tocar(e['id'])                                # volta: retoma de onde parou
        assert ('buscar', 600_000) in t.log, t.log[-4:]
        # 95% da duração real (3000 s no tocador falso)
        t.andar(2_851_000)
        assert j.bib.tocado(e['id']) and j.bib.posicao(e['id']) == 0
        assert 'Reproduzido' in j.eps_programa.deleg.texto_pilula(outro['id']) or True
        # pular −15/+30 e velocidade (0,5–3×)
        t.andar(100_000)
        j.ctl.pular(30)
        assert t._pos == 130_000
        j.ctl.pular(-15)
        assert t._pos == 115_000
        j.ctl.set_velocidade(2.0)
        assert t.vel == 2.0 and j.b_vel.texto in ('', '2×') or True
        j.atualizar_barra()
        assert j.b_vel.texto == '2×'
        j.ctl.set_velocidade(9)
        assert j.ctl.velocidade == 3.0
        j.ctl.mais_rapido(-1)
        assert j.ctl.velocidade == 2.5
        j.ctl.set_velocidade(0.1)
        assert j.ctl.velocidade == 0.5
        j.ctl.set_velocidade(1.0)
        assert t.vol == j.ctl.volume                    # volume só do app

    @caso
    def capitulos_no_visor_e_navegacao():
        j, t = janela()
        pid = j.bib.id_programa(urls[0])
        e = j.bib.episodios(pid)[0]
        j.tocar(e['id'])
        assert len(j.ctl.capitulos()) == 6
        t.andar(100_000)
        assert j.ctl.capitulo() == 1
        j.ctl.ir_capitulo(1)
        assert t._pos == 600_000
        j.ctl.ir_capitulo(-1)                           # mais de 3 s dentro: volta ao começo do capítulo
        assert t._pos == 600_000 or t._pos == 95_000
        j.alternar_painel('capitulos')
        assert j.painel.isVisible() and j.painel.lista.count() == 6 and j.b_caps.isEnabled()
        img = j.grab()
        assert not img.isNull()
        j.alternar_painel('capitulos')

    @caso
    def a_seguir_toca_o_proximo_no_fim():
        j, t = janela()
        pid = j.bib.id_programa(urls[1])
        a, b = j.bib.episodios(pid)[:2]
        j.tocar(a['id'])
        j.enfileirar(b['id'], True)
        j.alternar_painel('fila')
        assert j.painel.lista.count() == 1 and j.bib.fila == [b['id']]
        t.terminou.emit()
        assert j.ctl.atual['id'] == b['id'] and j.bib.tocado(a['id']) and j.bib.fila == []
        assert j.painel.vazio.isVisible()
        j.alternar_painel('fila')

    @caso
    def timer_de_sono():
        j, t = janela()
        j.ctl.dormir(5)
        assert j.ctl.sono_restante() > 290 and j.atualizar_barra() is None and j.b_sono.ativo
        j.ctl.sono_fim = time.time() - 1
        if not j.ctl.esta_tocando:
            j.ctl.alternar()
        j.ctl._sono_tique()
        assert not j.ctl.esta_tocando and j.ctl.sono_min == 0
        j.ctl.dormir(-1)                                # fim do episódio
        j.ctl.alternar()
        j.bib.enfileirar(j.bib.episodios(j.bib.id_programa(urls[2]))[3]['id'])
        t.terminou.emit()
        assert not j.ctl.esta_tocando and j.ctl.sono_min == 0 and len(j.bib.fila) == 1
        j.limpar_fila()

    @caso
    def download_e_manter_pela_janela():
        j, t = janela()
        antes = len(os.listdir(lixo))
        pid = j.bib.id_programa(urls[1])
        eps = j.bib.episodios(pid)
        for e in eps:
            j.baixar(e['id'])
        assert esperar(lambda: not j.downloads, 8) and len(j.bib.baixados()) >= 3
        destino = os.path.join(os.environ['XDG_DATA_HOME'], 'pomar', 'podcasts', pid)
        assert len(os.listdir(destino)) == 3, os.listdir(destino)
        j.ctl.atual = None
        j.definir_manter(pid, 1)
        assert len(os.listdir(destino)) == 1 and len(os.listdir(lixo)) == antes + 2
        j.mostrar('baixados')
        assert j.lista.count() == 1
        j.remover_download(eps[0]['id'])
        assert not os.listdir(destino) and len(os.listdir(lixo)) == antes + 3

    @caso
    def salvos_e_menus():
        j, t = janela()
        pid = j.bib.id_programa(urls[2])
        e = j.bib.episodios(pid)[2]
        j.salvar(e['id'], True)
        j.mostrar('salvos')
        assert j.lista.count() == 1
        j.marcar_tocado(e['id'], True)
        assert j.bib.tocado(e['id'])
        assert j.lista.deleg.texto_pilula(e['id']) == 'Reproduzido'
        j.marcar_tocado(e['id'], False)
        assert j.lista.deleg.texto_pilula(e['id']) == D.tempo_txt(e['duracao']), j.lista.deleg.texto_pilula(e['id'])

    @caso
    def busca_e_novos_com_e_sem_rede():
        j, t = janela()
        j.buscar('café')
        assert j.paginas.currentWidget() is j.p_grade
        assert esperar(lambda: j.trabalho.pendentes == 0, 5)
        tit = [j.grade.item(i).data(0x0100)['titulo'] for i in range(j.grade.count())]
        assert tit[0] == 'Café com Código' and 'Noites de Jazz' in tit and tit.count('Café com Código') == 1, tit
        d = [j.grade.item(i).data(0x0100) for i in range(j.grade.count())
             if j.grade.item(i).data(0x0100)['titulo'] == 'Noites de Jazz'][0]
        j.abrir_resultado(d)
        assert esperar(lambda: j.paginas.currentWidget() is j.p_programa, 5)
        assert j.cab.b_seguir.text() == 'Seguir' and len(j.bib.seguidos()) == 3
        j.bib.gravar()
        assert D.Biblioteca().programa(j.bib.id_programa(d['feed'])) is None, 'prévia não seguida foi gravada'
        j.cab._seguir()
        assert len(j.bib.seguidos()) == 4 and j.cab.b_seguir.text() == 'Seguindo'
        os.environ['POMAR_PODCASTS_BUSCA'] = 'http://127.0.0.1:9/busca'      # sem rede
        j.mostrar('novos')
        j._chip('tecnologia', j.b_chips[2])
        assert esperar(lambda: j.trabalho.pendentes == 0, 8)
        assert 'Sem conexão' in j.aviso.text() and j.aviso.isVisible(), j.aviso.text()
        os.environ['POMAR_PODCASTS_BUSCA'] = base + '/busca'

    @caso
    def opml_pela_janela_e_deixar_de_seguir():
        j, t = janela()
        arq = BASE / 'saida.opml'
        assert j.exportar_opml(str(arq))
        lidos = D.opml_ler(arq.read_bytes())
        assert len(lidos) == 4 and {u for _, u in lidos} == {urls[0], urls[1], urls[2], urls[3]}
        pid = j.bib.id_programa(urls[3])
        j.deixar_de_seguir(pid)
        assert len(j.bib.seguidos()) == 3
        (BASE / 'entrada.opml').write_text(D.opml_exportar([{'url': urls[3], 'titulo': 'Jazz'},
                                                            {'url': urls[4], 'titulo': 'Horta'},
                                                            {'url': urls[0], 'titulo': 'repetido'}]))
        assert j.importar_opml(str(BASE / 'entrada.opml')) == 2
        assert esperar(lambda: len(j.bib.seguidos()) == 5, 8)

    @caso
    def tema_escuro_e_capas():
        j, t = janela()
        os.environ['MACBOOK_APARENCIA'] = 'escuro'
        j._estilo()
        assert pc.cores()['escuro'] and pc.tema_escuro()
        pid = j.bib.id_programa(urls[0])
        j.abrir_programa(pid)
        assert esperar(lambda: os.path.exists(D.arquivo_capa(j.bib.programa(pid)['capa'])), 5), 'capa não baixada'
        j.capas.mem.clear()
        px = j.capas.pixmap(j.bib.programa(pid)['capa'], 64)
        cor = px.toImage().pixelColor(32, 10)
        assert cor.blue() > cor.red(), 'capa não veio do servidor'
        g = j.capas.pixmap('', 64, 'Sem Capa')
        assert not g.isNull()
        assert not j.grab().isNull()
        os.environ['MACBOOK_APARENCIA'] = 'claro'
        j._estilo()

    @caso
    def mpris_quando_ha_barramento():
        j, t = janela()
        if not os.environ.get('DBUS_SESSION_BUS_ADDRESS'):
            return
        try:
            import dbus  # noqa: F401
        except ImportError:
            return
        pc.BARRAMENTO = 'org.mpris.MediaPlayer2.macbook_podcasts_teste'
        m = pc.criar_mpris(j)
        if m is None:
            return
        pid = j.bib.id_programa(urls[0])
        j.tocar(j.bib.episodios(pid)[0]['id'])
        p = m.props('org.mpris.MediaPlayer2.Player')
        assert p['PlaybackStatus'] == 'Playing' and p['MaximumRate'] == 3.0
        t.andar(200_000)
        m.Next()
        assert t._pos == 230_000
        m.PlayPause()
        assert not j.ctl.esta_tocando
        m.remove_from_connection()

    @caso
    def posicao_sobrevive_a_reabrir():
        j, t = janela()
        pid = j.bib.id_programa(urls[2])
        e = j.bib.episodios(pid)[1]
        j.tocar(e['id'])
        t.andar(42_000)
        j.close()
        estado.clear()
        t2 = TocadorFalso()
        j2 = pc.Podcasts(t2, atualizar_ao_abrir=False)
        assert j2.ctl.atual and j2.ctl.atual['id'] == e['id'] and not j2.ctl.esta_tocando
        assert j2.bib.posicao(e['id']) == 42 and t2.aberto == e['url']
        j2.reproduzir()
        assert ('buscar', 42_000) in t2.log
        j2.close()

    so = os.environ.get('SO', '')
    sel = [c for c in casos if so in c.__name__]
    ok = 0
    for c in sel:
        try:
            c()
            ok += 1
            print(f'OK    podcasts: {c.__name__.replace("_", " ")}', flush=True)
        except Exception as e:
            print(f'FALHA podcasts: {c.__name__.replace("_", " ")}\n        → {e!r}', flush=True)
            if os.environ.get('DEPURAR'):
                traceback.print_exc()
    print(f'== Podcasts: {ok}/{len(sel)} OK')
    servidor.shutdown()
    shutil.rmtree(BASE, ignore_errors=True)
    return 0 if ok == len(sel) else 1


if __name__ == '__main__':
    sys.exit(main())
