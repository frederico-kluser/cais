# Como contribuir com o Cais

Para relatar um problema, procure primeiro nas [issues](https://github.com/frederico-kluser/cais/issues) e inclua a versão do Cais, o sistema operacional e os passos para reproduzir o erro. Remova endereços temporários de mídia, cookies, credenciais e dados pessoais. Use o [canal privado de segurança](SECURITY.md) para vulnerabilidades. Siga o [código de conduta](CODE_OF_CONDUCT.md).

## Como testar uma alteração

Crie um fork e clone a sua cópia. Instale Python 3.11 ou superior, FFmpeg, ffprobe e Node.js 22 ou superior. Em um terminal na raiz do projeto, prepare o ambiente.

```bash
git switch -c fix/nome-da-playlist
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

Inclua um teste que reproduza o problema. Os testes de mídia geram arquivos locais temporários com FFmpeg e funcionam sem acesso ao YouTube. Confira se algum teste foi ignorado por falta de dependências.

```bash
ruff check
ruff format --check
node --check web/app.js
python -m unittest discover -v
```

Para conferir a interface sem alterar seu histórico, use `python -m cais --dir ./downloads --open`. Se mudar o contêiner, siga também a [inicialização pelo Docker Compose](README.md#docker-compose).

## Como enviar

- Separe cada mudança em uma branch curta, como `feat/qualidade`, `fix/cancelamento`, `test/playlists` ou `docs/instalacao`.
- Escreva commits e títulos de pull requests no formato [Conventional Commits](https://www.conventionalcommits.org/pt-br/v1.0.0/), com até 72 caracteres. Por exemplo, `fix(fila): preserve a numeração ao pular vídeos`.
- Abra um pull request para `main`. Explique o comportamento esperado e como testou. Inclua capturas de tela sem dados pessoais quando úteis.
- Aguarde as verificações e a revisão. Resolva as conversas antes de integrar com squash. O histórico de mudanças é gerado a partir dos commits.

Não inclua arquivos baixados, bancos SQLite, arquivos de configuração pessoais ou ambientes virtuais.
