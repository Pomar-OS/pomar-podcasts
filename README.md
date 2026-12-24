🇧🇷 Português · [🇺🇸 English](README.en.md)

# Pomar Podcasts

Siga programas e ouça episódios no jeito do Mac: A Seguir, capítulos, velocidade, timer de sono e downloads.

Faz parte do **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, que dá o jeito do Mac a qualquer computador com Ubuntu 24.04, principalmente aos Macs antigos. O desenvolvimento acontece no `pomar-os`; este repositório é uma cópia sincronizada a cada versão, para quem quer estudar ou reaproveitar só este programa.

![Podcasts](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/podcasts-inicio.webp)

## O que faz

- Início com os cartões A Seguir na cor da capa; Novos para descobrir por categoria; Programas, Salvos, Baixados e Últimos Episódios
- Página do programa com capa, descrição, Seguir e a lista de episódios com data, duração, anel de progresso e botão de baixar
- Barra com −15 s/+30 s, velocidade de 0,5× a 3×, timer de sono, capítulos e a fila A Seguir
- Seguir por URL (RSS ou Atom), busca pública do iTunes sem conta, importar e exportar OPML
- Atualiza ao abrir e a cada hora com GET condicional; lembra a posição de cada episódio e marca como reproduzido aos 95%
- Downloads com "manter os N mais recentes"; o que sai vai para a Lixeira. Teclas de mídia e Central de Controle

## Atalhos

| Atalho | O que faz |
|---|---|
| Espaço | reproduzir ou pausar |
| ⌘→ / ⌘← | avançar 30 s / voltar 15 s |
| ⇧⌘→ / ⇧⌘← | próximo / capítulo anterior |
| ⌥⌘→ / ⌥⌘← | mais rápido / mais devagar |
| ⌘R | atualizar os programas |
| ⌘F | buscar |
| ⇧⌘N | seguir um programa por URL |
| ⌘L | ir para o episódio atual |

## Usar

O jeito mais simples é instalar o Pomar OS inteiro: veja o [guia de instalação](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALAR.md).

Para estudar ou rodar só este programa num Ubuntu 24.04 com KDE Plasma 5, o código está em `src/` (com `src/comum/`, a biblioteca comum dos apps). As dependências de cada app estão na etapa `75-macos.sh` do pomar-os.

Os nomes que aparecem na tela vêm do pacote de marca (`src/comum/marca.py`).

## Testes

Os arquivos `teste_*.py` rodam sem tela (`QT_QPA_PLATFORM=offscreen`), com dados e serviços falsos.

## Licença e autores

GPL-3.0. Criado por **Alan Grossi** e **Claude** (Anthropic), 2026.

