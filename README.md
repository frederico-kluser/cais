# Cais

[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-24735b)](LICENSE)
[![Python 3.11 ou superior](https://img.shields.io/badge/Python-3.11%2B-306998)](https://www.python.org/downloads/)
[![Testes no GitHub Actions](https://github.com/frederico-kluser/cais/actions/workflows/ci.yml/badge.svg)](https://github.com/frederico-kluser/cais/actions)

Uma interface em português para baixar vídeos e playlists do YouTube no seu computador. Escolha **Vídeo + áudio (MP4)** ou **Só áudio (MP3)**, defina a qualidade e confira os itens antes de iniciar. Toda a playlist disponível já vem marcada.

![Ilustração do Cais](web/farol.webp)

## Comece no CachyOS ou Arch Linux

Dentro da pasta extraída, execute os comandos abaixo. Se você já tem Python 3.11+, FFmpeg e Node.js 22+ ou Deno 2.3+, pode pular a instalação dos pacotes de sistema.

```bash
sudo pacman -S --needed python python-pip ffmpeg nodejs
python3 iniciar.py
```

Na primeira execução, o inicializador cria um ambiente isolado `.venv`, instala o yt-dlp com as dependências padrão e abre [localhost:8765](http://localhost:8765). Nas demais, basta executar `python3 iniciar.py`. O servidor precisa continuar rodando. Feche com **Ctrl+C** quando a fila terminar.

No Linux, o Cais usa a pasta de vídeos configurada no sistema. Cada playlist ganha uma subpasta com seu nome. Por exemplo, ao baixar a playlist **Aulas de desenho**, você terá arquivos como estes.

```text
~/Vídeos/
└── Aulas de desenho/
    ├── 01 - Introdução.mp4
    └── 02 - Luz e sombra.mp4
```

O campo **Salvar em** mostra o destino depois da análise. Clique nele para abrir a pasta base. A engrenagem exibe o caminho completo para copiar. Vídeos avulsos ficam diretamente na pasta base. O Cais ajusta nomes incompatíveis com o sistema de arquivos e mantém a posição de cada item, inclusive quando você pula vídeos.

Use `xdg-user-dir VIDEOS` para conferir o destino no Linux. Se a consulta falhar ou o diretório estiver desativado, o Cais procura `~/Vídeos` e usa `~/Videos` se a primeira pasta não existir. No macOS e no Windows, a pasta base continua sendo `~/Downloads/Cais`. A opção `--dir` tem prioridade sobre a variável `CAIS_DIR` e sobre o padrão do sistema. Para consultar um histórico anterior, abra o Cais com `--dir` apontando para a pasta original.

## Outros sistemas

| Ambiente | Dependências | Iniciar |
| --- | --- | --- |
| macOS com Homebrew | `brew install python ffmpeg deno` | `python3 iniciar.py` |
| Ubuntu ou Debian | `sudo apt install python3 python3-venv ffmpeg` e [Deno 2.3+](https://docs.deno.com/runtime/getting_started/installation/) ou [Node.js 22+](https://nodejs.org/en/download) | `python3 iniciar.py` |
| Windows | [Python 3.11+](https://www.python.org/downloads/), [FFmpeg e ffprobe](https://ffmpeg.org/download.html) e [Node.js 22+](https://nodejs.org/en/download), disponíveis no PATH | `py iniciar.py` |

Confirme as versões com `python3 --version`, `ffmpeg -version`, `ffprobe -version` e `node --version` ou `deno --version`. A engrenagem na página mostra os componentes detectados. Em versões antigas do Debian ou Ubuntu, confira se o Python tem pelo menos a versão 3.11.

## Comando `youtube` no Linux e no macOS

Para abrir o Cais de qualquer terminal, crie um link para o inicializador. Execute uma vez na pasta do projeto e mantenha o projeto nesse local.

```bash
mkdir -p "$HOME/.local/bin"
chmod +x iniciar.py
ln -s "$PWD/iniciar.py" "$HOME/.local/bin/youtube"
```

Se `~/.local/bin` ainda não estiver no `PATH`, acrescente `export PATH="$HOME/.local/bin:$PATH"` ao arquivo `~/.zshrc` ou `~/.bashrc` e abra outro terminal.

Execute `youtube`. Pressione **Enter** para aceitar a pasta exibida, digite o caminho de outra pasta ou digite **?** e pressione **Enter** para escolher em uma janela. O seletor usa o Finder no macOS e requer KDialog ou Zenity no Linux. O Cais cria a pasta se necessário. Cada playlist fica em uma subpasta com o título dela.

Para ir direto ao destino, use `youtube "$HOME/Downloads/Meus vídeos"`. Caminhos relativos partem da pasta atual do terminal. Use `youtube --sem-navegador` se quiser abrir o endereço manualmente.

O navegador abre no próprio computador. Se a porta 8765 estiver ocupada, o comando tenta a 8766 e, em seguida, uma porta livre. O terminal mostra o endereço escolhido. **Ctrl+C no mesmo terminal encerra o servidor** e interrompe transferências em andamento. Para usar duas sessões ao mesmo tempo, escolha pastas diferentes.

## Docker Compose

Com o Docker Compose v2 instalado, execute na raiz do projeto.

```bash
docker compose up --build
```

Abra [localhost:8765](http://localhost:8765). Os arquivos ficam em **./downloads**, dentro da pasta do projeto, com uma subpasta para cada playlist. O botão de pasta mostra o caminho. Para encerrar, use Ctrl+C e `docker compose down`. O destino é uma pasta do host e permanece após remover o contêiner.

O Compose pressupõe UID e GID 1000. Para usar os identificadores da sua conta Linux com o Docker convencional, execute o comando abaixo. Mantenha a pasta `downloads` existente e gravável.

```bash
mkdir -p downloads
CAIS_UID="$(id -u)" CAIS_GID="$(id -g)" docker compose up --build
```

Se estiver usando Docker rootless, verifique o mapeamento de usuários do seu daemon. A pasta é montada diretamente em `/downloads`. O contêiner escuta internamente em todas as interfaces, com publicação apenas em `127.0.0.1:8765` no host. Não exponha essa porta na rede.

A primeira instalação local, o Docker e a integração contínua verificam os pacotes Python com os hashes registrados em `requirements-pinned.txt`. A opção `--atualizar` é exclusiva da instalação local.

## Como usar

1. Cole o link em **Novo download** e clique em **Analisar**. O Cais aceita vídeos, Shorts, links curtos youtu.be, playlists e reprises disponíveis. Se um link tiver vídeo e lista, escolha **Só este vídeo** ou **Playlist inteira**.
2. Confira o título, a duração quando disponível e a lista. Desmarque os vídeos que quer pular. O controle junto ao contador marca ou desmarca **toda a lista**, inclusive os itens escondidos pela busca. A busca preserva a seleção.
3. Em **Vídeo + áudio**, escolha **Melhor disponível** ou uma resolução. Para um vídeo, o Cais usa as alturas encontradas no YouTube. Para a playlist, a resolução é um limite por vídeo. Com um teto de 1080p, um item disponível apenas em 720p sai em 720p. Se não houver nenhuma opção dentro do limite, o item registra erro e a fila continua.
4. Em **Só áudio**, escolha 128, 192, 256 ou 320 kbps. Esses valores controlam a codificação do MP3. A conversão não recupera informação ausente do áudio original.
5. Clique em **Baixar**. Os itens entram em ordem e recebem o número da posição na playlist. Se você escolher o segundo e o quinto vídeos, os nomes começam com `02 -` e `05 -`. Arquivos existentes são preservados com sufixos como `(2)`.
6. Acompanhe o progresso por etapa. Você pode cancelar itens ou a fila inteira. Consulte o **Histórico** para tentar novamente um item com erro, baixar outra cópia pelo navegador ou limpar os registros. Limpar registros preserva todos os arquivos.

O Cais conclui um arquivo por vez e valida as faixas com o ffprobe antes de gravá-lo com o nome final. O percentual é aproximado, pois o yt-dlp pode obter o vídeo e o áudio em etapas separadas. Um MP4 pode conter codecs modernos como AV1 ou VP9. Em caso de incompatibilidade, experimente um reprodutor atualizado.

## Ajustes e manutenção

| Objetivo | Comando |
| --- | --- |
| Trocar a pasta | `python3 iniciar.py --dir "$HOME/Videos/Cais"` |
| Usar outra porta | `python3 iniciar.py --port 9000` |
| Iniciar sem abrir o navegador | `python3 iniciar.py --sem-navegador` |
| Atualizar o yt-dlp e componentes no ambiente local | `python3 iniciar.py --atualizar` |
| Reconstruir o contêiner após atualizar o código | `docker compose build --pull --no-cache` e depois `docker compose up` |

Na engrenagem, ative **Lembrar formato e qualidade** se quiser salvar essas preferências no navegador. A escolha entre tema claro e escuro é lembrada automaticamente.

**A análise falhou?** Confira a visibilidade do link e as dependências locais. O YouTube pode mudar os formatos ou exigir autenticação. Atualize o yt-dlp e confira se o conteúdo é acessível sem entrar em uma conta. O Cais funciona com conteúdo acessível sem login e encerra a tentativa quando o YouTube exige autorização. Conteúdos privados, transmissões em curso, acessos restritos e mídias protegidas não são suportados. A plataforma pode omitir vídeos indisponíveis da listagem. Quando retorna apenas o identificador de um item, o Cais o exibe como indisponível e mantém sua posição na lista. Uma análise fica disponível por até duas horas ou até ser usada, com até 32 análises recentes em memória.

**Fechou o navegador?** A fila continua enquanto o servidor estiver rodando. Se encerrar o servidor, abra o histórico na próxima execução para reiniciar manualmente os itens interrompidos. A interface mostra os 200 registros finalizados mais recentes. O histórico fica no banco SQLite `.cais.sqlite3` na pasta base, compartilhado pelas playlists desse diretório. Use uma instância por pasta.

## Privacidade e uso

O processo local usa o yt-dlp para consultar o YouTube e baixar as mídias. As miniaturas vêm de `i.ytimg.com` no navegador. A interface, a fonte e a ilustração são locais. O Cais não usa analytics, chaves de API, cookies do navegador nem serviços de conversão de terceiros. A instalação requer internet e o uso com o YouTube também.

Use o Cais somente para downloads autorizados pelos [termos do YouTube](https://www.youtube.com/static?template=terms&gl=BR) e pelos titulares dos direitos. Este é um projeto independente.

## Desenvolvimento

O servidor usa Python, a biblioteca padrão e SQLite. O frontend é HTML, CSS e JavaScript sem compilação. O Node.js ou Deno é usado pelo yt-dlp. Para instalar manualmente em Linux ou macOS, rode os comandos na raiz do projeto.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r requirements-dev.txt
ruff check
ruff format --check
node --check web/app.js
python -m unittest discover -v
python -m cais --open
```

Os testes usam mídia sintética silenciosa criada pelo FFmpeg, isolam o acesso aos vídeos e exercitam a API em portas locais temporárias. Quando faltam ferramentas externas, as integrações dependentes delas são sinalizadas como ignoradas. A [integração contínua](.github/workflows/ci.yml) verifica os commits, a formatação e os [testes da aplicação e do contêiner](.github/workflows/test.yml).

| Arquivo | Responsabilidade |
| --- | --- |
| `iniciar.py` | Ambiente virtual, instalação inicial e abertura |
| `cais/terminal.py` | Escolha do destino no terminal ou em uma janela |
| `cais/links.py` | Normalização de links para hosts e rotas permitidos |
| `cais/media.py` | Inspeção, transferência, progresso, cancelamento e validação de mídia |
| `cais/jobs.py` | Fila, nomes dos arquivos e histórico no SQLite |
| `cais/server.py` | API local, entrega de arquivos e validação de origem |
| `web/` | Interface responsiva e recursos locais |

Leia o [guia de contribuição](CONTRIBUTING.md) e a [política de segurança](SECURITY.md). Não envie o banco de dados, conteúdo baixado, credenciais ou links de mídia temporários em relatos de falha.

## Licenças e documentação

O código do Cais está sob a [licença MIT](LICENSE). A fonte DM Sans usa [SIL Open Font License 1.1](web/OFL.txt). As ferramentas externas conservam suas próprias licenças. A ilustração do farol foi gerada para este projeto.

- [yt-dlp e seleção de formatos](https://github.com/yt-dlp/yt-dlp#format-selection)
- [Componentes de JavaScript do yt-dlp](https://github.com/yt-dlp/yt-dlp/wiki/EJS)
- [FFmpeg e ffprobe](https://ffmpeg.org/download.html)
- [Publicação de portas no Docker](https://docs.docker.com/engine/network/port-publishing/)
