# ConfortoTermico — guia de trabalho

<!-- comum: início. Cópia de _manutencao/compartilhados/AGENTS-comum.md; mude lá e rode sincronizar.py --aplicar. -->
## Regras comuns aos repositórios

**Escopo.** Confirme o checkout e leia a seção de validação deste projeto.
Em tarefas que cruzam repositórios, confira o guia de cada lado do contrato.
Use a documentação do assunto e o código que implementa a regra para resolver
divergências. Relatórios datados registram o estado observado naquela data.

**Autorização.** Deploy, publicação, alterações no VPS e exclusão de dados,
volumes ou backups exigem autorização do mantenedor. Respeite o escopo já
autorizado. Consultas de leitura pertinentes à tarefa e decisões técnicas
reversíveis estão incluídas. Não exponha dados privados nas consultas.

**Entrega.** Valide conforme a seção “Validação”. Em projetos com remoto,
use branch temporária e PR para a main. Aguarde a CI aplicável passar antes
do merge e remova a branch integrada. Dependabot segue por PR com revisão
e merge manual. Preserve o histórico da main, sem push forçado ou rebase.
Respeite pedidos de trabalho local. Informe comandos, resultados e pendências.
A exceção de desenvolvimento contínuo vale apenas para o site Villa Rica,
conforme o guia local. Deploy continua sujeito a autorização.

**Dados e dependências.** Identifique a origem dos dados e o alvo da operação.
Só trate como descartável o ambiente de teste identificado pelo projeto.
Guarde segredos fora do Git. Preserve o sigilo em documentos, código, imagens,
logs, diffs e relatórios.
Ao ampliar a faixa de uma dependência, preserve o piso verificado até haver
evidência de incompatibilidade.
Diante de alerta, confira a versão efetivamente resolvida no lock ou nas
constraints. Atualize e valide no ambiente do projeto. Registre motivo e data
de qualquer exceção.

**Testes.** Consulte `docs/TESTES.md` onde existir. Se um teste falhar, confronte
o resultado com o contrato e corrija o código, o teste ou o ambiente conforme a
causa. Execute em sequência as verificações que recriam o mesmo banco ou serviço.

**Manutenção dos guias.** Edite a fonte canônica dos arquivos compartilhados e
use o procedimento de conferência e aplicação em
`_manutencao/compartilhados/README.md`. No guia local, registre limites,
armadilhas, comandos e decisões próprias. Uma decisão com alternativas cabe
em ADR com a linha `Estado:`. Acima de 900 palavras locais, revise a concisão.

**Deploy no VPS1.** Com autorização específica, `~/deploy.sh <app>` atualiza
o checkout por fast-forward e verifica `/health`. Sites estáticos usam o checkout
diretamente. Nos apps com contêineres, o script monta as imagens ou usa a imagem
validada do Wealthfolio quando disponível. Se a nova versão falhar na sonda,
o script tenta voltar à anterior. A reversão de código não desfaz migrações
nem dados. Edite o código no repositório de origem. Em apps com imagem,
valide as bases novas localmente antes de executar `--refresh` a pedido do
mantenedor. A opção reconstrói a versão que já está no ar.

**Dados de produção.** Antes de mudança destrutiva, migração que transforma
dados ou conversão, faça um dump novo com `~/backup-db.sh --forcar` no VPS e
confira-o no catálogo do BackupRestore. O agente de sincronização exige o
checksum produzido pelo procedimento oficial.
<!-- comum: fim -->

## O sistema

Software experimental de pesquisa, mantido e usado por uma pessoa: calcula,
monitora e simula conforto térmico animal. No ar em
`https://conforto-mspa.duckdns.org` (deploy `~/deploy.sh conforto`; operação
em `docs/RUNBOOK.md`). Hoje roda em modo simulado e não aciona equipamento
físico. Ligar hardware exige autorização explícita do mantenedor e um plano de
segurança para animais e equipamentos antes de desligar o modo simulado.

**Trilha própria, fora da frota** (ADR 008): a arquitetura é livre; não compare
com o CB, o CRV ou o MegaSena nem proponha unificar por uniformidade. Continua
obrigatório o contrato operacional: VPS, `deploy.sh`, vigia, autocura, alerta,
backup e SharedAuth.

O `README.md` tem o índice de `docs/`; leia só o documento do assunto
(`docs/DOMINIO.md`, `docs/ARQUITETURA.md`, `docs/DESENVOLVIMENTO.md`,
`docs/SEGURANCA.md`, `docs/travas.md`, `docs/adr/`).

## Validação

```powershell
.\scripts\quality.ps1
```

Suíte (passos em `scripts/quality.passos`) em paralelo, com um banco de teste novo por worker e por execução. Rode
antes de todo commit de código.

- Persistência, migração, dependência ou contêiner: também a pilha completa
  (`up -d --build --wait`) e
  `docker compose --env-file .env.docker exec ict python -m scripts.verificar_postgres`.
- Mudança visível: percorra o fluxo na tela.
- Integração externa: teste controlado de falha, timeout e indisponibilidade.
- Só documentação: `git diff --check` e
  a conferência em Docker do guia de arquivos compartilhados.

## Limites

- Fórmulas, limites e combinações de espécie e índice têm fonte única em
  `app/termico/thermal_indices.py`. Mudança exige justificativa, exemplos
  numéricos e testes; os testes validam o software, não a validade acadêmica
  dos índices.
- `ict` é a única interface pública: autentica, autoriza e encaminha comandos.
  `coletor` é privado, mantém o ciclo por zona e expõe só `/health` e
  `/api/interno/*`; não se expõe nem se monta código do host nele.
  `criar_app_ict()` não importa cliente Modbus, `zona_service` nem estado do
  coletor; o navegador só fala com a API do ICT.
- Cada zona isola ciclo e estado. Falha de sensor ou atuador é observável sem
  derrubar processo, e entrada física inválida não recebe fallback silencioso.
- Contrato JSON muda junto com o backend, o JavaScript que o consome e a
  documentação, no mesmo trabalho.
- Sessão, CSRF, limite de login, senhas, cabeçalhos, CSP e health vêm do
  SharedAuth; perfis e áreas são deste projeto (`app/seguranca/auth.py`).
  Ocultar elemento na tela não é controle de acesso. Não se remove nem se
  desativa o último administrador ativo.
- PostgreSQL com os schemas `historico` e `dados_entrada`. O job `schema`
  aplica Alembic antes de `ict` e `coletor`; revisão nova com `upgrade` e
  `downgrade`, sem reescrever revisão aplicada nem usar `stamp`.
- Medições de pesquisa podem ser descartadas quando a tarefa autorizar; zonas,
  equipamentos, usuários e configurações se preservam.

## Armadilhas

- Não há `uv.lock`: as versões PyPI ficam em `constraints.txt` (runtime,
  ferramentas e isolamento de build), e o SharedAuth entra por referência Git
  imutável no `pyproject.toml`.
- `app/nucleo/db_backend.py` é uma camada de compatibilidade de SQL sobre o
  PostgreSQL; trocá-la por ORM ou driver direto é opção legítima se atrapalhar.
  Ao escrever SQL, prefira `jsonb_exists(coluna, ?)` ao operador `?` do JSONB e
  trate o `%` literal ao adaptar para o psycopg.
- Segredos ficam em `.secrets/`, montados só nos serviços que precisam; SMTP é
  só de escrita.
