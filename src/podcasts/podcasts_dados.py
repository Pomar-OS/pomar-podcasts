"""Podcasts do Pomar OS: dados sem tela (feeds, OPML, busca, biblioteca, downloads e Lixeira).

Só biblioteca padrão do Python: urllib (GET condicional com ETag/Last-Modified), xml.etree (RSS 2.0 com as tags
itunes/podcast/psc, Atom e OPML) e json. Os testes usam este módulo direto, com um servidor local.

Pastas: biblioteca e downloads em ~/.local/share/pomar/podcasts, capas em ~/.cache/pomar/podcasts/capas.
"""
import email.utils
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

__version__ = '1.0.0'
AGENTE = 'pomar-podcasts/1.0'
NS = {
    'itunes': 'http://www.itunes.com/dtds/podcast-1.0.dtd',
    'podcast': 'https://podcastindex.org/namespace/1.0',
    'psc': 'http://podlove.org/simple-chapters',
    'content': 'http://purl.org/rss/1.0/modules/content/',
    'atom': 'http://www.w3.org/2005/Atom',
    'media': 'http://search.yahoo.com/mrss/',
}
TOCADO = 0.95                     # marca como reproduzido a 95%
VELOCIDADES = [0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]
MAX_DESC = 4000                   # descrições guardadas (o resto do texto não aparece na lista)


# ---------------------------------------------------------------- pastas
def pasta_dados():
    base = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    p = os.path.join(base, 'pomar', 'podcasts')
    os.makedirs(p, exist_ok=True)
    return p


def pasta_cache():
    base = os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')
    p = os.path.join(base, 'pomar', 'podcasts')
    os.makedirs(os.path.join(p, 'capas'), exist_ok=True)
    return p


def chave(*partes):
    return hashlib.sha1('\n'.join(partes).encode('utf-8', 'replace')).hexdigest()[:16]


# ---------------------------------------------------------------- textos
class _Texto(HTMLParser):
    BLOCO = {'p', 'br', 'div', 'li', 'ul', 'ol', 'h1', 'h2', 'h3', 'h4', 'tr', 'blockquote'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes = []

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCO:
            self.partes.append('\n')
        if tag == 'li':
            self.partes.append('• ')

    def handle_endtag(self, tag):
        if tag in self.BLOCO:
            self.partes.append('\n')

    def handle_data(self, d):
        self.partes.append(d)


def texto_limpo(t, limite=MAX_DESC):
    """HTML da descrição → texto simples com parágrafos."""
    if not t:
        return ''
    if '<' in t:
        p = _Texto()
        try:
            p.feed(t)
            p.close()
            t = ''.join(p.partes)
        except Exception:
            t = re.sub(r'<[^>]+>', ' ', t)
    else:
        t = html.unescape(t)
    t = re.sub(r'[ \t\r\f\v\u00a0]+', ' ', t)
    t = re.sub(r' *\n *', '\n', t)
    t = re.sub(r'\n{3,}', '\n\n', t).strip()
    return t[:limite]


def duracao_seg(v):
    """itunes:duration: '1:02:03', '62:03', '3723' ou '3723.5' → segundos."""
    if not v:
        return 0
    v = str(v).strip()
    try:
        if ':' in v:
            s = 0
            for parte in v.split(':'):
                s = s * 60 + float(parte or 0)
            return int(s)
        return int(float(v))
    except ValueError:
        return 0


def data_ts(v):
    """RFC 822 (RSS) ou ISO 8601 (Atom) → timestamp; 0 se não der."""
    if not v:
        return 0.0
    v = v.strip()
    try:
        d = email.utils.parsedate_to_datetime(v)
        if d is not None:
            return d.timestamp()
    except (TypeError, ValueError, IndexError):
        pass
    try:
        from datetime import datetime, timezone
        d = datetime.fromisoformat(v.replace('Z', '+00:00'))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.timestamp()
    except ValueError:
        return 0.0


def tempo_txt(seg):
    """Duração como no app do Mac: '45 min', '1 h 5 min', '40 s'."""
    seg = int(max(0, seg or 0))
    if seg < 60:
        return f'{seg} s'
    h, m = seg // 3600, (seg % 3600 + 30) // 60
    if m == 60:
        h, m = h + 1, 0
    if h:
        return f'{h} h {m} min' if m else f'{h} h'
    return f'{m} min'


def relogio(seg):
    seg = int(max(0, seg or 0))
    return f'{seg // 3600}:{seg // 60 % 60:02d}:{seg % 60:02d}' if seg >= 3600 else f'{seg // 60}:{seg % 60:02d}'


MESES = ['jan.', 'fev.', 'mar.', 'abr.', 'mai.', 'jun.', 'jul.', 'ago.', 'set.', 'out.', 'nov.', 'dez.']
DIAS = ['segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado', 'domingo']


def data_txt(ts, agora=None):
    """'HOJE', 'ONTEM', 'SEXTA-FEIRA', '12 DE DEZ.' ou '12 DE DEZ. DE 2023' (o app do Mac usa caixa alta)."""
    if not ts:
        return ''
    agora = agora or time.time()
    d, h = time.localtime(ts), time.localtime(agora)
    dias = (time.mktime(h[:3] + (0, 0, 0) + h[6:]) - time.mktime(d[:3] + (0, 0, 0) + d[6:])) / 86400
    if -1 < dias < 0.5:
        return 'HOJE'
    if 0.5 <= dias < 1.5:
        return 'ONTEM'
    if 1.5 <= dias < 6.5:
        return DIAS[d.tm_wday].upper()
    t = f'{d.tm_mday} DE {MESES[d.tm_mon - 1].upper()}'
    return t if d.tm_year == h.tm_year else f'{t} DE {d.tm_year}'


# ---------------------------------------------------------------- feeds
def _local(tag):
    return tag.rsplit('}', 1)[-1] if '}' in tag else tag


def _txt(el, caminho):
    if el is None:
        return ''
    x = el.find(caminho, NS)
    return (x.text or '').strip() if x is not None and x.text else ''


def _capitulos_psc(el):
    """Capítulos embutidos (Podlove Simple Chapters)."""
    cs = []
    for c in el.findall('psc:chapters/psc:chapter', NS):
        cs.append({'inicio': float(duracao_seg_frac(c.get('start', '0'))), 'titulo': (c.get('title') or '').strip(),
                   'url': c.get('href') or '', 'img': c.get('image') or ''})
    return sorted(cs, key=lambda c: c['inicio']) or None


def duracao_seg_frac(v):
    v = str(v or '0').strip()
    try:
        if ':' in v:
            s = 0.0
            for parte in v.split(':'):
                s = s * 60 + float(parte or 0)
            return s
        return float(v)
    except ValueError:
        return 0.0


def ler_feed(dados, url=''):
    """Bytes de um RSS 2.0 ou Atom → dict do programa com a lista de episódios (mais novos primeiro).
    Levanta ValueError se não for um feed."""
    try:
        raiz = ET.fromstring(dados)
    except ET.ParseError as e:
        raise ValueError(f'não é um feed: {e}') from None
    if _local(raiz.tag) == 'feed':
        prog = _ler_atom(raiz, url)
    else:
        canal = raiz.find('channel')
        if canal is None:
            raise ValueError('não é um feed RSS nem Atom')
        prog = _ler_rss(canal, url)
    prog['episodios'].sort(key=lambda e: e['data'], reverse=True)
    return prog


def _absoluta(base, u):
    return urllib.parse.urljoin(base, u.strip()) if u else ''


def _ler_rss(c, url):
    img = c.find('itunes:image', NS)
    capa = img.get('href', '') if img is not None else ''
    capa = capa or _txt(c, 'image/url')
    autor = _txt(c, 'itunes:author') or _txt(c, 'itunes:owner/itunes:name') or _txt(c, 'managingEditor')
    cats = [x.get('text', '') for x in c.findall('itunes:category', NS) if x.get('text')]
    prog = {'titulo': _txt(c, 'title') or url, 'autor': autor, 'link': _txt(c, 'link'),
            'descricao': texto_limpo(_txt(c, 'itunes:summary') or _txt(c, 'description')),
            'capa': _absoluta(url, capa), 'categoria': cats[0] if cats else '',
            'nova_url': _txt(c, 'itunes:new-feed-url'), 'episodios': []}
    vistos = set()
    for it in c.findall('item'):
        enc = it.find('enclosure')
        if enc is None or not enc.get('url'):
            mc = it.find('media:content', NS)
            if mc is None or not mc.get('url'):
                continue                         # sem áudio não é episódio
            enc = mc
        eurl = _absoluta(url, enc.get('url'))
        guid = _txt(it, 'guid') or eurl
        if guid in vistos:
            continue
        vistos.add(guid)
        img = it.find('itunes:image', NS)
        cap = it.find('podcast:chapters', NS)
        try:
            tamanho = int(enc.get('length') or enc.get('fileSize') or 0)
        except ValueError:
            tamanho = 0
        desc = _txt(it, 'content:encoded') or _txt(it, 'description') or _txt(it, 'itunes:summary')
        prog['episodios'].append({
            'guid': guid, 'titulo': _txt(it, 'title') or _txt(it, 'itunes:title') or 'Sem título',
            'data': data_ts(_txt(it, 'pubDate')), 'duracao': duracao_seg(_txt(it, 'itunes:duration')),
            'url': eurl, 'tipo': enc.get('type') or 'audio/mpeg', 'tamanho': tamanho,
            'descricao': texto_limpo(desc), 'link': _txt(it, 'link'),
            'capa': _absoluta(url, img.get('href', '')) if img is not None else '',
            'capitulos_url': _absoluta(url, cap.get('url', '')) if cap is not None else '',
            'capitulos': _capitulos_psc(it),
            'numero': _txt(it, 'itunes:episode'), 'temporada': _txt(it, 'itunes:season'),
            'tipo_ep': _txt(it, 'itunes:episodeType') or 'full'})
    return prog


def _ler_atom(f, url):
    A = '{http://www.w3.org/2005/Atom}'

    def t(el, nome):
        x = el.find(A + nome)
        return (x.text or '').strip() if x is not None and x.text else ''
    autor = f.find(A + 'author')
    img = f.find('itunes:image', NS)
    capa = (img.get('href', '') if img is not None else '') or t(f, 'logo') or t(f, 'icon')
    link = ''
    for ln in f.findall(A + 'link'):
        if ln.get('rel', 'alternate') == 'alternate':
            link = ln.get('href', '')
    prog = {'titulo': t(f, 'title') or url, 'autor': t(autor, 'name') if autor is not None else '',
            'link': link, 'descricao': texto_limpo(t(f, 'subtitle') or _txt(f, 'itunes:summary')),
            'capa': _absoluta(url, capa), 'categoria': '', 'nova_url': _txt(f, 'itunes:new-feed-url'),
            'episodios': []}
    for e in f.findall(A + 'entry'):
        enc = None
        for ln in e.findall(A + 'link'):
            if ln.get('rel') == 'enclosure' and ln.get('href'):
                enc = ln
                break
        if enc is None:
            continue
        eurl = _absoluta(url, enc.get('href'))
        cont = e.find(A + 'content')
        desc = t(e, 'summary') or ((cont.text or '') if cont is not None else '')
        alt = ''
        for ln in e.findall(A + 'link'):
            if ln.get('rel', 'alternate') == 'alternate':
                alt = ln.get('href', '')
        cap = e.find('podcast:chapters', NS)
        img = e.find('itunes:image', NS)
        try:
            tamanho = int(enc.get('length') or 0)
        except ValueError:
            tamanho = 0
        prog['episodios'].append({
            'guid': t(e, 'id') or eurl, 'titulo': t(e, 'title') or 'Sem título',
            'data': data_ts(t(e, 'published') or t(e, 'updated')),
            'duracao': duracao_seg(_txt(e, 'itunes:duration')), 'url': eurl,
            'tipo': enc.get('type') or 'audio/mpeg', 'tamanho': tamanho, 'descricao': texto_limpo(desc),
            'link': alt, 'capa': _absoluta(url, img.get('href', '')) if img is not None else '',
            'capitulos_url': _absoluta(url, cap.get('url', '')) if cap is not None else '',
            'capitulos': _capitulos_psc(e), 'numero': _txt(e, 'itunes:episode'),
            'temporada': _txt(e, 'itunes:season'), 'tipo_ep': 'full'})
    return prog


def ler_capitulos_json(dados):
    """Arquivo de capítulos JSON do namespace podcast (application/json+chapters)."""
    try:
        j = json.loads(dados)
    except (ValueError, TypeError):
        return []
    cs = []
    for c in j.get('chapters', []) if isinstance(j, dict) else []:
        if not isinstance(c, dict) or c.get('toc') is False:
            continue
        try:
            inicio = float(c.get('startTime', 0))
        except (TypeError, ValueError):
            continue
        cs.append({'inicio': inicio, 'titulo': str(c.get('title') or '').strip(), 'url': c.get('url') or '',
                   'img': c.get('img') or ''})
    return sorted(cs, key=lambda c: c['inicio'])


def capitulo_em(capitulos, seg):
    """Índice do capítulo que contém o segundo dado (ou -1)."""
    i = -1
    for k, c in enumerate(capitulos or []):
        if c['inicio'] <= seg + 0.25:
            i = k
        else:
            break
    return i


# ---------------------------------------------------------------- rede
class Resposta:
    def __init__(self, status, dados=b'', etag='', modificado='', url=''):
        self.status, self.dados, self.etag, self.modificado, self.url = status, dados, etag, modificado, url

    def __repr__(self):
        return f'<Resposta {self.status} {len(self.dados)} bytes>'


def baixar(url, etag='', modificado='', tempo=20):
    """GET (condicional se vier etag/modificado). 304 → Resposta(304). Erro de rede → OSError."""
    req = urllib.request.Request(url, headers={'User-Agent': AGENTE, 'Accept': '*/*'})
    if etag:
        req.add_header('If-None-Match', etag)
    if modificado:
        req.add_header('If-Modified-Since', modificado)
    try:
        with urllib.request.urlopen(req, timeout=tempo) as r:
            return Resposta(r.status, r.read(), r.headers.get('ETag', ''), r.headers.get('Last-Modified', ''),
                            r.geturl())
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return Resposta(304, b'', etag, modificado, url)
        raise OSError(f'HTTP {e.code}') from None
    except urllib.error.URLError as e:
        raise OSError(str(e.reason)) from None


def baixar_arquivo(url, destino, progresso=None, cancelado=None, tempo=30):
    """Baixa para destino.part e renomeia no fim. progresso(feito, total). Devolve o caminho."""
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    parcial = destino + '.part'
    req = urllib.request.Request(url, headers={'User-Agent': AGENTE})
    try:
        with urllib.request.urlopen(req, timeout=tempo) as r, open(parcial, 'wb') as f:
            total = int(r.headers.get('Content-Length') or 0)
            feito = 0
            while True:
                if cancelado and cancelado():
                    raise InterruptedError('cancelado')
                bloco = r.read(65536)
                if not bloco:
                    break
                f.write(bloco)
                feito += len(bloco)
                if progresso:
                    progresso(feito, total)
    except urllib.error.URLError as e:
        _sumir(parcial)
        raise OSError(str(getattr(e, 'reason', e))) from None
    except BaseException:
        _sumir(parcial)
        raise
    os.replace(parcial, destino)
    return destino


def _sumir(parcial):
    """Só o .part incompleto que este programa acabou de criar (nunca um arquivo do usuário)."""
    try:
        os.remove(parcial)
    except OSError:
        pass


def extensao(url, tipo=''):
    e = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()
    if e in ('.mp3', '.m4a', '.mp4', '.aac', '.ogg', '.oga', '.opus', '.wav', '.flac', '.m4v', '.mov'):
        return e
    return {'audio/mp4': '.m4a', 'audio/x-m4a': '.m4a', 'audio/ogg': '.ogg', 'audio/opus': '.opus',
            'video/mp4': '.mp4', 'audio/aac': '.aac'}.get(tipo, '.mp3')


def busca_url(termo, pais='BR', limite=40):
    """API pública de busca do iTunes (sem chave)."""
    q = urllib.parse.urlencode({'media': 'podcast', 'entity': 'podcast', 'term': termo, 'country': pais,
                                'limit': limite, 'lang': 'pt_br'})
    return 'https://itunes.apple.com/search?' + q


def ler_busca(dados):
    try:
        j = json.loads(dados)
    except (ValueError, TypeError):
        return []
    rs = []
    for r in j.get('results', []):
        if not r.get('feedUrl'):
            continue
        rs.append({'titulo': r.get('collectionName') or r.get('trackName') or '', 'autor': r.get('artistName', ''),
                   'feed': r['feedUrl'], 'capa': r.get('artworkUrl600') or r.get('artworkUrl100') or '',
                   'genero': r.get('primaryGenreName', ''), 'episodios': r.get('trackCount', 0)})
    return rs


# ---------------------------------------------------------------- OPML
def opml_exportar(programas, titulo='Assinaturas de Podcasts'):
    raiz = ET.Element('opml', version='2.0')
    cab = ET.SubElement(raiz, 'head')
    ET.SubElement(cab, 'title').text = titulo
    ET.SubElement(cab, 'dateCreated').text = email.utils.formatdate(usegmt=True)
    corpo = ET.SubElement(raiz, 'body')
    for p in programas:
        ET.SubElement(corpo, 'outline', type='rss', text=p.get('titulo', ''), title=p.get('titulo', ''),
                      xmlUrl=p['url'], htmlUrl=p.get('link', '') or '')
    ET.indent(raiz)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(raiz, encoding='unicode') + '\n'


def opml_ler(dados):
    """[(título, url)] de todos os outline com xmlUrl (inclusive dentro de pastas)."""
    try:
        raiz = ET.fromstring(dados)
    except ET.ParseError as e:
        raise ValueError(f'OPML inválido: {e}') from None
    vistos, rs = set(), []
    for o in raiz.iter('outline'):
        u = (o.get('xmlUrl') or o.get('xmlurl') or '').strip()
        if u and u not in vistos:
            vistos.add(u)
            rs.append((o.get('title') or o.get('text') or u, u))
    return rs


# ---------------------------------------------------------------- Lixeira
def mandar_para_lixeira(caminho):
    """Downloads removidos vão para a Lixeira (gio trash; reserva: kioclient5). Nunca apaga de vez."""
    if not os.path.exists(caminho):
        return True
    for cmd in (['gio', 'trash', '--', caminho], ['kioclient5', '--noninteractive', 'move', caminho, 'trash:/']):
        if shutil.which(cmd[0]):
            try:
                if subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30).returncode == 0 \
                        and not os.path.exists(caminho):
                    return True
            except (OSError, subprocess.TimeoutExpired):
                pass
    return False


# ---------------------------------------------------------------- biblioteca
class Biblioteca:
    """Programas seguidos, episódios, estado de cada episódio (posição, reproduzido, salvo, baixado) e a fila.

    biblioteca.json (gravado de forma atômica):
      programas: {pid: {url, titulo, autor, descricao, capa, link, categoria, etag, modificado, atualizado,
                        manter (0 = todos), baixar_novos, seguindo, episodios: [ep, ...]}}
      estado:    {eid: {pos, tocado, salvo, arquivo, visto}}
      fila:      [eid, ...]      (A Seguir, na ordem)
      atual:     eid | None
    """
    VERSAO = 1

    def __init__(self, pasta=None):
        self.pasta = pasta or pasta_dados()
        os.makedirs(self.pasta, exist_ok=True)
        self.arq = os.path.join(self.pasta, 'biblioteca.json')
        self.lixeira = mandar_para_lixeira          # os testes trocam por uma falsa
        self.programas, self.estado, self.fila, self.atual = {}, {}, [], None
        self.velocidade = 1.0
        self._eps = {}
        self.carregar()

    # ---------- disco
    def carregar(self):
        try:
            with open(self.arq, encoding='utf-8') as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        self.programas = d.get('programas', {})
        self.estado = d.get('estado', {})
        self.fila = [e for e in d.get('fila', [])]
        self.atual = d.get('atual')
        self.velocidade = float(d.get('velocidade', 1.0) or 1.0)
        self._indexar()

    def gravar(self):
        # programas abertos pela busca e não seguidos não vão para o disco (a não ser que algo deles esteja em uso)
        usados = set(self.fila) | {self.atual}
        progs = {pid: p for pid, p in self.programas.items()
                 if p.get('seguindo', True) or any(e['id'] in usados or set(self.estado.get(e['id'], {})) - {'visto'}
                                                   for e in p.get('episodios', []))}
        d = {'versao': self.VERSAO, 'programas': progs, 'estado': self.estado, 'fila': self.fila,
             'atual': self.atual, 'velocidade': self.velocidade}
        tmp = self.arq + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, self.arq)

    def _indexar(self):
        self._eps = {}
        for pid, p in self.programas.items():
            for e in p.get('episodios', []):
                e['programa'] = pid
                self._eps[e['id']] = e
        self.fila = [e for e in self.fila if e in self._eps]

    # ---------- programas
    @staticmethod
    def id_programa(url):
        return chave(url.strip())

    def seguidos(self):
        ps = [p for p in self.programas.values() if p.get('seguindo', True)]
        return sorted(ps, key=lambda p: -self.ultima_data(p['id']))

    def ultima_data(self, pid):
        es = self.programas.get(pid, {}).get('episodios', [])
        return es[0]['data'] if es else 0

    def programa(self, pid):
        return self.programas.get(pid)

    def seguir(self, url, feed=None, seguindo=True):
        """Acrescenta (ou atualiza) um programa; devolve o id."""
        pid = self.id_programa(url)
        p = self.programas.setdefault(pid, {'id': pid, 'url': url, 'titulo': url, 'autor': '', 'descricao': '',
                                            'capa': '', 'link': '', 'categoria': '', 'etag': '', 'modificado': '',
                                            'atualizado': 0, 'manter': 0, 'baixar_novos': False,
                                            'seguindo': seguindo, 'episodios': []})
        if seguindo:
            p['seguindo'] = True
        if feed is not None:
            self.mesclar(pid, feed, primeira=True)
        return pid

    def deixar_de_seguir(self, pid):
        """Tira o programa: downloads vão para a Lixeira, episódios saem da fila; o estado vai junto."""
        p = self.programas.pop(pid, None)
        if not p:
            return False
        for e in p.get('episodios', []):
            st = self.estado.pop(e['id'], None)
            if st and st.get('arquivo'):
                self.lixeira(st['arquivo'])
        self._indexar()
        if self.atual and self.atual not in self._eps:
            self.atual = None
        return True

    def mesclar(self, pid, feed, primeira=False):
        """Junta um feed lido ao programa; devolve os ids dos episódios novos."""
        p = self.programas[pid]
        for k in ('titulo', 'autor', 'descricao', 'capa', 'link', 'categoria'):
            if feed.get(k):
                p[k] = feed[k]
        antigos = {e['id']: e for e in p.get('episodios', [])}
        novos, lista = [], []
        for e in feed.get('episodios', []):
            eid = chave(pid, e['guid'])
            ep = dict(e, id=eid, programa=pid)
            if eid in antigos:
                if not ep.get('capitulos') and antigos[eid].get('capitulos'):
                    ep['capitulos'] = antigos[eid]['capitulos']        # capítulos JSON já baixados
            else:
                novos.append(eid)
            lista.append(ep)
        p['episodios'] = lista
        p['atualizado'] = time.time()
        if primeira:
            # ao seguir, só o mais recente conta como "novo" (como no Mac)
            for eid in novos[1:]:
                self.estado.setdefault(eid, {})['visto'] = True
        self._indexar()
        return novos

    # ---------- episódios e estado
    def episodio(self, eid):
        return self._eps.get(eid)

    def st(self, eid):
        return self.estado.get(eid, {})

    def _st(self, eid):
        return self.estado.setdefault(eid, {})

    def episodios(self, pid):
        return list(self.programas.get(pid, {}).get('episodios', []))

    def posicao(self, eid):
        return float(self.st(eid).get('pos', 0))

    def tocado(self, eid):
        return bool(self.st(eid).get('tocado'))

    def salvo(self, eid):
        return bool(self.st(eid).get('salvo'))

    def arquivo(self, eid):
        a = self.st(eid).get('arquivo')
        return a if a and os.path.exists(a) else ''

    def duracao(self, eid):
        e = self._eps.get(eid) or {}
        return float(self.st(eid).get('dur') or e.get('duracao') or 0)

    def restante(self, eid):
        d = self.duracao(eid)
        return max(0, d - self.posicao(eid)) if d else 0

    def progresso(self, eid):
        d = self.duracao(eid)
        return min(1.0, self.posicao(eid) / d) if d else 0.0

    def marcar_posicao(self, eid, seg, dur=0):
        """Guarda a posição; a partir de 95% marca como reproduzido (e a posição volta a zero).
        Devolve True se o episódio acabou de ser marcado como reproduzido."""
        s = self._st(eid)
        if dur:
            s['dur'] = float(dur)
        d = float(dur or self.duracao(eid))
        if d and seg >= d * TOCADO:
            ja = s.get('tocado')
            s.update(tocado=True, pos=0, visto=True)
            if eid in self.fila:
                self.fila.remove(eid)
            return not ja
        s['pos'] = round(float(max(0, seg)), 1)
        if seg > 1:
            s['visto'] = True
        return False

    def marcar_tocado(self, eid, v=True):
        s = self._st(eid)
        s['tocado'] = bool(v)
        s['pos'] = 0
        s['visto'] = True
        if v and eid in self.fila:
            self.fila.remove(eid)

    def salvar(self, eid, v=True):
        self._st(eid)['salvo'] = bool(v)

    def novo(self, eid):
        s = self.st(eid)
        return not s.get('visto') and not s.get('tocado')

    def novos_do_programa(self, pid):
        return [e for e in self.episodios(pid) if self.novo(e['id'])]

    def ver_programa(self, pid):
        for e in self.episodios(pid):
            self._st(e['id'])['visto'] = True

    # ---------- listas da lateral
    def todos(self):
        return [e for p in self.seguidos() for e in p.get('episodios', [])]

    def ultimos(self, limite=200):
        return sorted(self.todos(), key=lambda e: -e['data'])[:limite]

    def salvos(self):
        return sorted([e for e in self._eps.values() if self.salvo(e['id'])], key=lambda e: -e['data'])

    def baixados(self):
        return sorted([e for e in self._eps.values() if self.arquivo(e['id'])], key=lambda e: -e['data'])

    def a_seguir(self, limite=30):
        """Início ▸ A Seguir: a fila, depois os começados e o mais recente não ouvido de cada programa."""
        vistos, rs = set(), []
        for eid in ([self.atual] if self.atual else []) + self.fila:
            e = self._eps.get(eid)
            if e and eid not in vistos and not self.tocado(eid):
                vistos.add(eid)
                rs.append(e)
        comecados = sorted([e for e in self.todos() if self.posicao(e['id']) > 0 and not self.tocado(e['id'])],
                           key=lambda e: -e['data'])
        for e in comecados:
            if e['id'] not in vistos:
                vistos.add(e['id'])
                rs.append(e)
        for p in self.seguidos():
            for e in p.get('episodios', [])[:1]:
                if e['id'] not in vistos and not self.tocado(e['id']):
                    vistos.add(e['id'])
                    rs.append(e)
        return rs[:limite]

    # ---------- fila (A Seguir)
    def enfileirar(self, eid, proximo=False):
        if eid in self.fila:
            self.fila.remove(eid)
        if proximo:
            self.fila.insert(0, eid)
        else:
            self.fila.append(eid)

    def tirar_da_fila(self, eid):
        if eid in self.fila:
            self.fila.remove(eid)

    def mover_na_fila(self, eid, pos):
        if eid in self.fila:
            self.fila.remove(eid)
            self.fila.insert(max(0, min(pos, len(self.fila))), eid)

    def proximo_da_fila(self):
        """Tira e devolve o próximo da fila (ou None)."""
        while self.fila:
            eid = self.fila.pop(0)
            if eid in self._eps and eid != self.atual:
                return eid
        return None

    # ---------- downloads
    def destino(self, eid):
        e = self._eps[eid]
        return os.path.join(self.pasta, e['programa'], eid + extensao(e['url'], e.get('tipo', '')))

    def registrar_download(self, eid, caminho):
        self._st(eid)['arquivo'] = caminho

    def remover_download(self, eid):
        s = self._st(eid)
        a = s.pop('arquivo', None)
        if a and os.path.exists(a):
            if not self.lixeira(a):
                s['arquivo'] = a
                return False
        return True

    def para_baixar(self, pid, novos):
        """Episódios novos que o programa baixa sozinho (opção Baixar Episódios Novos)."""
        p = self.programas.get(pid, {})
        if not p.get('baixar_novos'):
            return []
        n = p.get('manter') or len(novos)
        return [e for e in novos if not self.arquivo(e)][:n]

    def limpar_excedentes(self, pid, protegidos=()):
        """Manter os N mais recentes: downloads mais antigos vão para a Lixeira. Devolve os ids removidos."""
        p = self.programas.get(pid, {})
        n = int(p.get('manter') or 0)
        if n <= 0:
            return []
        baixados = [e for e in p.get('episodios', []) if self.arquivo(e['id'])]
        baixados.sort(key=lambda e: -e['data'])
        fora = []
        for e in baixados[n:]:
            if e['id'] in protegidos or self.salvo(e['id']):
                continue                       # tocando agora ou salvo: fica
            if self.remover_download(e['id']):
                fora.append(e['id'])
        return fora

    # ---------- capa
    def capa_url(self, e_ou_p):
        if 'programa' in e_ou_p and e_ou_p.get('capa'):
            return e_ou_p['capa']
        p = self.programas.get(e_ou_p.get('programa', e_ou_p.get('id')), {})
        return e_ou_p.get('capa') or p.get('capa', '')


def arquivo_capa(url):
    return os.path.join(pasta_cache(), 'capas', chave(url) + '.img') if url else ''
