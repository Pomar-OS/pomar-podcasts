# Podcasts

O app de podcasts do Pomar OS (PyQt5), no jeito do app de podcasts do macOS, com desenho próprio (ícone,
símbolos e cor). Binário: `macbook-podcasts`. O nome visível vem da marca (`marca.nome('podcasts')`).

## O que tem
- **Barra de cima**: −15 s, reproduzir/pausar, +30 s, velocidade (0,5× a 3×), o visor no centro (capa, episódio,
  programa — capítulo atual, progresso clicável com as marcas dos capítulos e o tempo restante na velocidade
  escolhida), timer de sono (5 a 60 min ou fim do episódio), volume do app (o do sistema não é tocado),
  Capítulos e A Seguir (painel à direita).
- **Lateral**: Buscar; Início (cartões A Seguir na cor da capa e Atualizados Recentemente), Novos (descobrir por
  categoria); Biblioteca: Programas (grade com o número de episódios novos), Salvos, Baixados, Últimos Episódios.
- **Página do programa**: cabeçalho na cor da capa, capa grande, categoria, autor, descrição, botões
  Último Episódio/Retomar, Seguir/Seguindo e “…” (atualizar, marcar todos como reproduzidos, manter os 1/3/5/10
  baixados mais recentes, baixar episódios novos, copiar o link do feed, deixar de seguir).
- **Episódios**: data (HOJE, ONTEM, dia da semana, 12 DE DEZ.), ponto de novo, título, duas linhas da descrição,
  botão com anel de progresso e “45 min” / “23 min restantes” / “Reproduzido”, botão de baixar (anel durante o
  download, toque para cancelar) e menu: Reproduzir em Seguida, Reproduzir Depois, Salvar, Baixar/Remover Download,
  Marcar como (Não) Reproduzido, Ir para o Programa, Copiar Link.
- **Seguir**: Arquivo ▸ Seguir um Programa por URL… (RSS 2.0 ou Atom; aceita `feed://` e `podcast://`), busca na
  API pública do iTunes (sem chave), importar e exportar OPML. Sem rede: aviso amigável; o que já foi carregado e
  os episódios baixados continuam.
- **Atualização**: ao abrir e a cada hora com o app aberto (⌘R força), com GET condicional (ETag/Last-Modified →
  304); segue `itunes:new-feed-url`. Capítulos: `podcast:chapters` (JSON) e `psc:chapters` (Podlove).
- **Posição** guardada por episódio; aos 95% vira reproduzido (e sai de A Seguir). No fim, toca o próximo de A Seguir.
- **Downloads** em `~/.local/share/pomar/podcasts/<programa>/`; remover, “manter os N mais recentes” e deixar de
  seguir mandam os arquivos para a **Lixeira** (`gio trash`, reserva `kioclient5`); nunca apaga de vez.
- MPRIS (`org.mpris.MediaPlayer2.macbook_podcasts`): Central de Controle e teclas de mídia (⏭ +30 s, ⏮ −15 s,
  velocidade pelo `Rate`). Uma janela só.
- Claro/escuro seguindo `~/.config/macbook-aparencia` (vigiado), textos em pt-BR.

## Atalhos
Espaço reproduzir/pausar · ⌘→ / ⌘← avançar 30 s / voltar 15 s · ⇧⌘→ / ⇧⌘← próximo / capítulo anterior ·
⌥⌘→ / ⌥⌘← mais rápido / mais devagar · ⌥⌘0 velocidade normal · ⌘↑ / ⌘↓ volume do app · ⌘R atualizar ·
⌘F buscar · ⇧⌘N seguir por URL · ⌘L episódio atual · ⌘1…⌘6 seções · ⌥⌘U A Seguir · ⌥⌘C Capítulos · ⌘[ / Esc voltar.

## Dados
`~/.local/share/pomar/podcasts/biblioteca.json` (programas, episódios, estado, fila; gravado de forma atômica),
downloads na mesma pasta, capas em `~/.cache/pomar/podcasts/capas/`, volume em `~/.config/macbook-podcasts.json`.

## Arquivos
- `podcasts.py` → `/usr/local/bin/macbook-podcasts` (janela, tocador, MPRIS, desenho)
- `podcasts_dados.py` → `/usr/local/share/pomar/podcasts/` (feeds, OPML, busca, biblioteca, downloads, Lixeira;
  só biblioteca padrão)
- `amostra.py`: programas de amostra (feeds RSS/Atom, capas desenhadas, WAV, capítulos) servidos em 127.0.0.1 com
  ETag/Last-Modified/Range; `python3 amostra.py PASTA [PORTA]` para as capturas
- `teste_podcasts.py`: `python3 teste_podcasts.py [/usr/local/bin/macbook-podcasts]` (offscreen, HOME falso,
  sem internet, tocador falso)
- `macbook-podcasts.desktop`, `macbook-podcasts.svg`, `instalar.sh` (root: `instalar.sh [usuário]`, `--remover`)

Variáveis: `POMAR_PODCASTS_BUSCA` (outra URL de busca, para testes), `POMAR_PODCASTS_INTERVALO` (segundos entre
atualizações), `POMAR_PODCASTS_ABRIR=inicio|novos|programas|salvos|baixados|ultimos|programa:N|fila|capitulos`
(só para capturas), `MACBOOK_APARENCIA=claro|escuro`.
