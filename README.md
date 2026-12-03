# template-python-api

Template de API Python (FastAPI) do Assistente de Código com IA. Base de conhecimento **fictícia**.
Políticas aplicadas: ARC-001 a ARC-004, SEC-001, SEC-003, SEC-007, COD-002, COD-003, COD-004, PIP-001.

## O que já vem pronto (o assistente não altera)

| Item | Onde | Política |
|---|---|---|
| Autenticação Entra ID (JWT) e papéis `Leitor`, `Editor`, `Administrador` | `src/app_template/core/auth.py` | SEC-001 |
| Logger JSON com os campos obrigatórios e `correlation_id` | `core/logging.py`, `core/correlation.py` | COD-003 |
| Erro padrão com `correlation_id` | `core/errors.py` | ARC-003 |
| Health checks `/health/live` e `/health/ready` | `api/health.py` | COD-003 |
| OpenAPI em `/api/v1/openapi.json` | `main.py` | ARC-003 |
| Dockerfile não-root | `Dockerfile` | ARC-004 |
| Helm chart (probes, limites, labels, NetworkPolicy, Workload Identity) | `helm/` | ARC-004 |
| Workflows `ci.yml` e `cd.yml` | `.github/workflows/` | PIP-001 |

## O que o assistente altera

Para cada entidade nova, copie o conjunto do recurso de exemplo `itens`:

1. `schemas/item.py`: entrada e saída (Pydantic)
2. `repositories/item_repository.py`: acesso a dados
3. `services/item_service.py`: regra de negócio (a cobertura de 70% é medida aqui)
4. `api/itens.py`: rotas em `/api/v1/<recurso-no-plural>`, com o papel exigido em cada rota
5. `tests/`: sucesso, entrada inválida e acesso não autorizado por endpoint

Renomeie o pacote `app_template`, o nome da aplicação, os labels e as configurações do Helm.

## Primeiros passos

```bash
uv lock                      # gera o uv.lock (obrigatório, ainda não está no repositório)
uv sync
uv run ruff format .         # formata o código na primeira vez
uv run ruff check . --fix
uv run mypy src
uv run pytest --cov=src/app_template/services --cov-fail-under=70
```

Execução local:

```bash
cp .env.example .env.local   # preencha as variáveis (o arquivo não vai para o Git)
uv run uvicorn app_template.main:create_app --factory --port 8080
```

## Pendências conhecidas (leia antes de usar)

- **O código não foi executado.** O ambiente em que foi escrito não tinha acesso à internet, então só a
  sintaxe foi checada. Rode os comandos acima e corrija o que aparecer.
- **`uv.lock` não existe.** Gere com `uv lock`. O Dockerfile e o `ci.yml` dependem dele.
- **Actions sem SHA.** Troque `REPLACE_WITH_SHA` pelo SHA real de cada action (PIP-001).
- **Placeholders:** `<registry>` (Dockerfile e Helm), `@ORG/...` (CODEOWNERS), variáveis do GitHub no `cd.yml`.
- **Repositório em memória.** Serve só para o template rodar. Quem guarda dados deve usar SQLAlchemy em
  Azure SQL ou PostgreSQL gerenciado (ARC-001 pede aplicação sem estado).
- **Validação de políticas** no `ci.yml` está comentada até existir o validador.
- **Segredos:** o chart não monta o Secrets Store CSI Driver. Acrescente quando houver Key Vault.
- **Rede:** a saída para a internet é bloqueada (ARC-004), mas a validação do token precisa alcançar o Entra ID
  (`login.microsoftonline.com`). Libere esse destino em `networkPolicy.egressCidrs` ou no firewall.
- **Frontend estático** (telas) ainda não existe neste template. É uma extensão do grupo, tratada à parte.
