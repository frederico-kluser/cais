# Segurança do Cais

As correções de segurança se concentram na versão atual do código em `main`. Se o problema também ocorrer numa versão anterior, inclua a versão ou o commit no relato.

## Relato privado

[Envie um relatório privado ao mantenedor pelo GitHub](https://github.com/frederico-kluser/cais/security/advisories/new). Evite expor vulnerabilidades em issues ou pull requests públicos enquanto são investigadas.

Descreva o impacto e os passos mínimos para reproduzir o problema. Informe o sistema operacional, a versão do Python e as dependências relevantes. Use dados de teste. Omita credenciais, cookies, URLs assinadas, bancos de histórico e mídias pessoais.

## Uso local

- Mantenha a porta HTTP restrita à máquina local. Não publique o servidor na rede.
- Use uma pasta de destino sob seu controle. O arquivo oculto `.cais.sqlite3` guarda o histórico e pode conter títulos e identificadores de vídeos.
- Para atualizar o yt-dlp no ambiente isolado, use `python3 iniciar.py --atualizar`.
