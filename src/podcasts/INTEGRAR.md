# Integrar: Podcasts

Tudo está em `scripts/remote/arquivos/podcasts/`. Fora desta pasta nada foi alterado.

**Marca** (proposta; não editei os pacotes): chave `podcasts`, lida com `marca.nome('podcasts', 'Podcasts')`
(título da janela, nome do app, menu "Sair do …", MPRIS `Identity`) e `X-Pomar-Nome=podcasts` no `.desktop`.
Em `marca/pomar/nomes` e `marca/apple/nomes`:

```
podcasts=Podcasts
podcasts.genero=m
palavras.podcasts=
```

(no pacote `apple`, `palavras.podcasts=apple podcasts;`). Se entrar em `comum/marca.py ▸ PADRAO`, acrescentar
`'podcasts': 'Podcasts', 'podcasts.genero': 'm'` e rodar `comum/teste_marca.py`.

## 1. Instalação (75-macos.sh)

Depois de instalar os apps do macOS (perto da Música, antes do bloco "7) Aplica agora na sessão aberta"):

```bash
# Podcasts (seguir programas por RSS/OPML/busca do iTunes, fila, capítulos, downloads → Lixeira)
bash "$ARQ/podcasts/instalar.sh" "$DESKTOP_USER" || aviso "Podcasts não instalado"
```

No bloco `--remover`:

```bash
  bash "$ARQ/podcasts/instalar.sh" --remover || true
```

Pacotes (o `instalar.sh` confere e instala se faltarem; já são os da Música): `python3-pyqt5.qtmultimedia`,
`gstreamer1.0-plugins-good`, `gstreamer1.0-plugins-bad`, `gstreamer1.0-libav`. Rede pelo `urllib` (nada novo).

## 2. Dock e Apps (Launchpad)

`macos/launchpad.py` já põe `macbook-podcasts.desktop` na pasta **Entretenimento**: nada a mudar. No Mac o
Podcasts fica na Dock; proposta (opcional, não feita): incluir `macbook-podcasts.desktop` na Dock depois da Música.
O `.desktop` registra `x-scheme-handler/podcast`, `pcast` e `feed` (um link `podcast://…` segue o programa).

## 3. Testes (85-testes.sh)

```bash
teste_app "Podcasts"             podcasts/teste_podcasts.py /usr/local/bin/macbook-podcasts
```

(23 casos; nunca usa a internet: os feeds são servidos em 127.0.0.1 pelo próprio teste; tocador falso, então o
volume do sistema nunca é tocado.)

Capturas: o app mostra a biblioteca do usuário (ou o convite "Comece a ouvir"). Para uma captura com conteúdo sem
depender da internet nem de dados pessoais, servir a amostra e abrir na página do programa:

```bash
  sess sh -c 'python3 /usr/local/share/pomar/podcasts/amostra.py /tmp/amostra-podcasts 8765 >/dev/null 2>&1 &'
  app 51-podcasts                env POMAR_PODCASTS_ABRIR=inicio macbook-podcasts
  app 51b-podcasts-programa      env POMAR_PODCASTS_ABRIR=programa:0 macbook-podcasts
```

(a amostra só aparece se o usuário seguir os feeds `http://127.0.0.1:8765/*.xml`; numa máquina com biblioteca
real, use só a primeira linha.) Capturas feitas na VM (claro e escuro):
`capturas/podcasts-inicio.png`, `podcasts-programa.png`, `podcasts-programa-claro.png`, `podcasts-novos.png`,
`podcasts-a-seguir.png` — copiar de onde o relatório indicar.

## 4. docs/DECISOES.md

| Data | Decisão | Motivo |
|---|---|---|
| 2026-12-24 | Podcasts próprio (`macbook-podcasts`, PyQt5) no lugar de gPodder/Kasts | Visual e uso do app do Mac (barra com visor, cartões A Seguir, página do programa na cor da capa), leve; Kasts é Kirigami e destoa |
| 2026-12-24 | Som pelo QtMultimedia/GStreamer, o mesmo motor da Música; velocidade 0,5–3× por `setPlaybackRate` | Sem dependência nova; medido na VM: rate 2.0 e busca em stream HTTP funcionando |
| 2026-12-24 | Feeds lidos só com a biblioteca padrão (urllib + ElementTree): RSS 2.0 com itunes, Atom, `podcast:chapters` (JSON) e `psc:chapters` | Sem pacote novo; testado também com feeds reais da busca do iTunes na VM |
| 2026-12-24 | Atualizar ao abrir e a cada hora, com GET condicional (ETag/Last-Modified) | Quase sempre a resposta é 304 (sem corpo): pouco tráfego e pouca CPU |
| 2026-12-24 | Busca pela API pública do iTunes (sem chave); Podcast Index descartado | O Podcast Index exige chave/conta. Sem rede, aviso amigável e a biblioteca continua |
| 2026-12-24 | Posição por episódio, reproduzido aos 95%, fila A Seguir; downloads em `~/.local/share/pomar/podcasts` com "manter os N mais recentes"; remoção sempre pela Lixeira (`gio trash`, reserva `kioclient5`) | Comportamento do Mac; regra do projeto: nada é apagado de vez |
| 2026-12-24 | Teclas de mídia ⏭/⏮ = +30 s/−15 s (MPRIS Next/Previous) | Como no app do Mac, onde não há "próxima faixa" |

## 5. scripts/publicar/apps.py

```python
    dict(repo='pomar-podcasts', nome='Podcasts', en='Podcasts', pagina='podcasts',
         papel='Podcasts', papel_en='Podcasts',
         fontes=['podcasts'], bin='macbook-podcasts',
         imagens=['podcasts-inicio', 'podcasts-programa', 'podcasts-novos'],
         resumo='Siga programas e ouça episódios no jeito do Mac: A Seguir, capítulos, velocidade, timer de sono e downloads.',
         resumo_en='Follow shows and listen to episodes the Mac way: Up Next, chapters, speed, sleep timer and downloads.',
         itens=['Início com os cartões A Seguir na cor da capa; Novos para descobrir por categoria; Programas, Salvos, Baixados e Últimos Episódios',
                'Página do programa com capa, descrição, Seguir e a lista de episódios com data, duração, anel de progresso e botão de baixar',
                'Barra com −15 s/+30 s, velocidade de 0,5× a 3×, timer de sono, capítulos e a fila A Seguir',
                'Seguir por URL (RSS ou Atom), busca pública do iTunes sem conta, importar e exportar OPML',
                'Atualiza ao abrir e a cada hora com GET condicional; lembra a posição de cada episódio e marca como reproduzido aos 95%',
                'Downloads com "manter os N mais recentes"; o que sai vai para a Lixeira. Teclas de mídia e Central de Controle'],
         itens_en=['Home with Up Next cards in the artwork colour; New to discover by category; Shows, Saved, Downloaded and Latest Episodes',
                   'Show page with artwork, description, Follow and the episode list with date, duration, progress ring and download button',
                   'Player bar with −15 s/+30 s, speed from 0.5× to 3×, sleep timer, chapters and the Up Next queue',
                   'Follow by URL (RSS or Atom), public iTunes search with no account, OPML import and export',
                   'Refreshes on open and every hour with conditional GET; remembers each episode\'s position and marks it played at 95%',
                   'Downloads with "keep the latest N"; removed files go to the Trash. Media keys and Control Center'],
         atalhos=[('Espaço', 'reproduzir ou pausar', 'play or pause'),
                  ('⌘→ / ⌘←', 'avançar 30 s / voltar 15 s', 'skip forward 30 s / back 15 s'),
                  ('⇧⌘→ / ⇧⌘←', 'próximo / capítulo anterior', 'next / previous chapter'),
                  ('⌥⌘→ / ⌥⌘←', 'mais rápido / mais devagar', 'faster / slower'),
                  ('⌘R', 'atualizar os programas', 'refresh shows'), ('⌘F', 'buscar', 'search'),
                  ('⇧⌘N', 'seguir um programa por URL', 'follow a show by URL'),
                  ('⌘L', 'ir para o episódio atual', 'go to the current episode')]),
```

EQUIVALENCIAS (macOS → Pomar):

| pt | en |
|---|---|
| Podcasts → Podcasts (`macbook-podcasts`) | Podcasts → Podcasts (`macbook-podcasts`) |
| Podcasts ▸ Arquivo ▸ Seguir um Programa por URL… → igual (RSS ou Atom) | Podcasts ▸ File ▸ Follow a Show by URL… → same (RSS or Atom) |
| Podcasts ▸ Importar/Exportar assinaturas (OPML) → Arquivo ▸ Importar/Exportar Assinaturas (OPML)… | Podcasts ▸ OPML import/export → File ▸ Import/Export Subscriptions (OPML)… |
| Podcasts ▸ Buscar e Novos (Apple Podcasts) → busca pública do iTunes, sem conta | Podcasts ▸ Search and New (Apple Podcasts) → public iTunes search, no account |
| Podcasts ▸ Top Podcasts, assinaturas pagas e sincronização com o iCloud → não há | Podcasts ▸ Top Charts, paid subscriptions and iCloud sync → none |
| Podcasts ▸ transcrições → não há | Podcasts ▸ transcripts → none |
