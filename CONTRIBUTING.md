# Como contribuir com o Cais

Para relatar um problema, procure primeiro nas [issues](https://github.com/frederico-kluser/cais/issues) e inclua a versão do Cais, o sistema operacional e os passos para reproduzir o erro. Remova endereços temporários de mídia, cookies, credenciais e dados pessoais. Use o [canal privado de segurança](SECURITY.md) para vulnerabilidades. Siga o [código de conduta](CODE_OF_CONDUCT.md).

## Como testar uma alteração

Crie um fork e clone a sua cópia. Instale Python 3.11 ou superior, FFmpeg, ffprobe e Node.js 22 ou superior. Em um terminal na raiz do projeto, prepare o ambiente.

```bash
git switch -c fix/nome-da-playlist
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r requirements-dev.txt
```

Inclua um teste que reproduza o problema. Os testes de mídia geram arquivos locais temporários com FFmpeg e funcionam sem acesso ao YouTube. Confira se algum teste foi ignorado por falta de dependências.

```bash
ruff check
ruff format --check
node --check web/app.js
python -m unittest discover -v
```

Para conferir a interface sem alterar seu histórico, use `python -m cais --dir ./downloads --open`. Se mudar o contêiner, siga também a [inicialização pelo Docker Compose](README.md#docker-compose).

Em Linux x86-64 com CPython 3.11, rode também `python -m tests.fuzz_titles -runs=10000 -max_len=512 -len_control=0`. Esse teste usa Atheris para gerar títulos de playlists, validar nomes de arquivos e verificar se normalizar um título duas vezes produz o mesmo resultado.

## Atualizar dependências

A primeira instalação local, o Docker e os testes usam `requirements-pinned.txt`. O inicializador usa `requirements.txt` quando recebe `--atualizar`. As ferramentas de desenvolvimento ficam em `requirements-tools.in` e `requirements-tools.txt`. A cada mudança de versão, gere novamente o arquivo correspondente com [uv](https://github.com/astral-sh/uv), revise a diferença e rode os testes.

```bash
uv pip compile requirements.txt --python-version 3.11 --generate-hashes --universal --upgrade -o requirements-pinned.txt
uv pip compile requirements-tools.in --python-version 3.11 --generate-hashes --universal --upgrade -o requirements-tools.txt
```

## Como enviar

- Separe cada mudança em uma branch curta, como `feat/qualidade`, `fix/cancelamento`, `test/playlists` ou `docs/instalacao`.
- Escreva commits e títulos de pull requests no formato [Conventional Commits](https://www.conventionalcommits.org/pt-br/v1.0.0/), com até 72 caracteres. Por exemplo, `fix(fila): preserve a numeração ao pular vídeos`.
- Abra um pull request para `main`. Explique o comportamento esperado e como testou. Inclua capturas de tela sem dados pessoais quando úteis.
- Aguarde as verificações e a revisão. Resolva as conversas antes de integrar com squash. O histórico de mudanças é gerado a partir dos commits.

Não inclua arquivos baixados, bancos SQLite, arquivos de configuração pessoais ou ambientes virtuais.
