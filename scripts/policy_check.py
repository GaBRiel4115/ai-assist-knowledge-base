#!/usr/bin/env python3
"""policy_check: validar um projeto contra as políticas verificáveis da base de conhecimento.

Uso:
  python policy_check.py --policies <pasta com os 3 yaml> --project <raiz do projeto>
                         [--format text|json] [--strict]

Somente biblioteca padrão (Python 3.11+). Verifica apenas as dependências DECLARADAS
(pyproject.toml e package.json), não as transitivas.
Código de saída: 0 sem erros, 1 com erros (ou avisos, com --strict), 2 problema de uso.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

# --------------------------------------------------------------------------------------
# Leitor mínimo de YAML (só o subconjunto usado em policies/*.yaml, sem dependências)
# --------------------------------------------------------------------------------------


def _strip_comment(line: str) -> str:
    saida: list[str] = []
    aspas: str | None = None
    for ch in line:
        if aspas:
            if ch == aspas:
                aspas = None
        elif ch in "\"'":
            aspas = ch
        elif ch == "#":
            break
        saida.append(ch)
    return "".join(saida).rstrip()


def _split_csv(texto: str) -> list[str]:
    partes: list[str] = []
    atual: list[str] = []
    aspas: str | None = None
    for ch in texto:
        if aspas:
            if ch == aspas:
                aspas = None
            atual.append(ch)
        elif ch in "\"'":
            aspas = ch
            atual.append(ch)
        elif ch == ",":
            partes.append("".join(atual))
            atual = []
        else:
            atual.append(ch)
    partes.append("".join(atual))
    return [p.strip() for p in partes if p.strip()]


def _scalar(texto: str) -> Any:
    t = texto.strip()
    if t.startswith("[") and t.endswith("]"):
        interior = t[1:-1].strip()
        return [_scalar(p) for p in _split_csv(interior)] if interior else []
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        return t[1:-1]
    baixo = t.lower()
    if baixo in ("true", "false"):
        return baixo == "true"
    if baixo in ("null", "~", ""):
        return None
    if re.fullmatch(r"-?\d+", t):
        return int(t)
    return t


Linhas = list[tuple[int, str]]


def _block(linhas: Linhas, i: int, indent: int) -> tuple[Any, int]:
    if linhas[i][1].startswith("- "):
        return _list(linhas, i, indent)
    return _map(linhas, i, indent)


def _map(linhas: Linhas, i: int, indent: int) -> tuple[dict[str, Any], int]:
    resultado: dict[str, Any] = {}
    while i < len(linhas) and linhas[i][0] == indent and not linhas[i][1].startswith("- "):
        chave, _, resto = linhas[i][1].partition(":")
        chave = chave.strip()
        resto = resto.strip()
        i += 1
        if resto:
            resultado[chave] = _scalar(resto)
        elif i < len(linhas) and linhas[i][0] > indent:
            resultado[chave], i = _block(linhas, i, linhas[i][0])
        elif i < len(linhas) and linhas[i][0] == indent and linhas[i][1].startswith("- "):
            resultado[chave], i = _list(linhas, i, indent)
        else:
            resultado[chave] = None
    return resultado, i


def _list(linhas: Linhas, i: int, indent: int) -> tuple[list[Any], int]:
    itens: list[Any] = []
    while i < len(linhas) and linhas[i][0] == indent and linhas[i][1].startswith("- "):
        corpo = linhas[i][1][2:].strip()
        i += 1
        if re.match(r"^[\w-]+:(\s|$)", corpo):
            j = i
            while j < len(linhas) and linhas[j][0] > indent:
                j += 1
            sub: Linhas = [(indent + 2, corpo), *linhas[i:j]]
            item, _ = _map(sub, 0, indent + 2)
            itens.append(item)
            i = j
        else:
            itens.append(_scalar(corpo))
    return itens, i


def parse_yaml(texto: str) -> Any:
    linhas: Linhas = []
    for bruta in texto.splitlines():
        s = _strip_comment(bruta)
        if s.strip():
            linhas.append((len(s) - len(s.lstrip(" ")), s.strip()))
    if not linhas:
        return {}
    valor, _ = _block(linhas, 0, linhas[0][0])
    return valor


# --------------------------------------------------------------------------------------
# Modelo de resultado
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str  # "erro" ou "aviso"
    policy: str
    message: str
    location: str = ""


def load_policies(pasta: Path) -> dict[str, Any]:
    nomes = {
        "allowed": "allowed-dependencies.yaml",
        "forbidden": "forbidden-dependencies.yaml",
        "runtime": "runtime-versions.yaml",
    }
    saida: dict[str, Any] = {}
    for chave, nome in nomes.items():
        arquivo = pasta / nome
        if not arquivo.is_file():
            raise FileNotFoundError(f"Arquivo de política não encontrado: {arquivo}")
        saida[chave] = parse_yaml(arquivo.read_text(encoding="utf-8"))
    return saida


# --------------------------------------------------------------------------------------
# Dependências
# --------------------------------------------------------------------------------------


def _normalize_py(spec: str) -> str:
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", spec)
    nome = m.group(1) if m else spec
    return re.sub(r"[-_.]+", "-", nome).lower()


def _normalize_node(spec: str) -> str:
    return spec.strip().lower()


def _policy_ids(texto: str, padrao: str) -> str:
    ids = re.findall(r"[A-Z]{3}-\d{3}", texto)
    return ", ".join(dict.fromkeys(ids)) if ids else padrao


def _check_deps(
    deps: list[str],
    linguagem: str,
    policies: dict[str, Any],
    origem: str,
    findings: list[Finding],
    normalizar: Any,
) -> None:
    aprovadas = {normalizar(str(x)) for x in (policies["allowed"].get(linguagem) or [])}
    proibidas = {
        normalizar(str(d["name"])): str(d.get("reason", ""))
        for d in (policies["forbidden"].get(linguagem) or [])
        if isinstance(d, dict) and "name" in d
    }
    padroes = [str(p).lower() for p in (policies["forbidden"].get("patterns") or [])]
    for dep in deps:
        nome = normalizar(dep)
        if nome in proibidas:
            motivo = proibidas[nome]
            findings.append(
                Finding(
                    "DEP-PROIBIDA",
                    "erro",
                    _policy_ids(motivo, "ARC-002"),
                    f"'{nome}' é proibida: {motivo}",
                    origem,
                )
            )
        elif any(fnmatch.fnmatch(nome, p) for p in padroes):
            findings.append(
                Finding(
                    "DEP-PROIBIDA",
                    "erro",
                    "SEC-006",
                    f"'{nome}' bate com um padrão proibido (telemetria ou analytics de terceiros).",
                    origem,
                )
            )
        elif nome not in aprovadas:
            if nome.startswith("@types/"):
                findings.append(
                    Finding(
                        "DEP-TIPOS",
                        "aviso",
                        "ARC-002",
                        f"'{nome}' não consta da lista aprovada. Tipos do TypeScript são "
                        "necessários na prática; peça aprovação ao time de arquitetura.",
                        origem,
                    )
                )
            else:
                findings.append(
                    Finding(
                        "DEP-NAO-APROVADA",
                        "erro",
                        "ARC-002",
                        f"'{nome}' não está na lista aprovada; exige aprovação do time de "
                        "arquitetura.",
                        origem,
                    )
                )


def _python_dependencies(dados: dict[str, Any]) -> list[str]:
    projeto = dados.get("project", {})
    deps = [d for d in projeto.get("dependencies", []) if isinstance(d, str)]
    for lista in projeto.get("optional-dependencies", {}).values():
        deps += [d for d in lista if isinstance(d, str)]
    for lista in dados.get("dependency-groups", {}).values():
        deps += [d for d in lista if isinstance(d, str)]
    deps += [d for d in dados.get("tool", {}).get("uv", {}).get("dev-dependencies", [])]
    return deps


def _node_dependencies(dados: dict[str, Any]) -> list[str]:
    deps: list[str] = []
    for chave in ("dependencies", "devDependencies", "optionalDependencies"):
        deps += list((dados.get(chave) or {}).keys())
    return deps


# --------------------------------------------------------------------------------------
# Runtime, lockfile, container, Helm e workflows
# --------------------------------------------------------------------------------------


def _check_lockfile(project: Path, cfg: dict[str, Any], findings: list[Finding]) -> None:
    lock = cfg.get("lockfile")
    if lock and not (project / str(lock)).is_file():
        findings.append(
            Finding(
                "LOCKFILE-AUSENTE",
                "erro",
                "ARC-002",
                f"Lockfile '{lock}' obrigatório e não encontrado.",
                str(lock),
            )
        )


def _check_python_runtime(
    project: Path, dados: dict[str, Any], policies: dict[str, Any], findings: list[Finding]
) -> None:
    cfg = (policies["runtime"].get("python") or {})
    permitidas = [str(v) for v in cfg.get("allowed", [])]
    requisito = str(dados.get("project", {}).get("requires-python", ""))
    m = re.search(r"(\d+)\.(\d+)", requisito)
    if not m:
        findings.append(
            Finding("RUNTIME-PYTHON", "aviso", "ARC-002", "requires-python ausente.", "pyproject.toml")
        )
    elif f"{m.group(1)}.{m.group(2)}" not in permitidas:
        findings.append(
            Finding(
                "RUNTIME-PYTHON",
                "erro",
                "ARC-002",
                f"Python {m.group(1)}.{m.group(2)} não é permitido (permitidos: "
                f"{', '.join(permitidas)}).",
                "pyproject.toml",
            )
        )
    _check_lockfile(project, cfg, findings)


def _check_node_runtime(
    project: Path, dados: dict[str, Any], policies: dict[str, Any], findings: list[Finding]
) -> None:
    cfg = (policies["runtime"].get("nodejs") or {})
    permitidas = [str(v) for v in cfg.get("allowed", [])]
    motor = str((dados.get("engines") or {}).get("node", ""))
    m = re.search(r"(\d+)", motor)
    if not m:
        findings.append(
            Finding("RUNTIME-NODE", "aviso", "ARC-002", "engines.node ausente.", "package.json")
        )
    elif m.group(1) not in permitidas:
        findings.append(
            Finding(
                "RUNTIME-NODE",
                "erro",
                "ARC-002",
                f"Node {m.group(1)} não é permitido (permitidos: {', '.join(permitidas)}).",
                "package.json",
            )
        )
    todas = _node_dependencies(dados)
    if cfg.get("typescript_required") and "typescript" not in todas:
        findings.append(
            Finding(
                "TYPESCRIPT-OBRIGATORIO",
                "erro",
                "COD-001",
                "TypeScript é obrigatório em projetos Node.js.",
                "package.json",
            )
        )
    if dados.get("type") != "module":
        findings.append(
            Finding(
                "ES-MODULES", "aviso", "COD-001", 'Use "type": "module" (módulos ES).', "package.json"
            )
        )
    _check_lockfile(project, cfg, findings)


def _check_dockerfile(
    project: Path, linguagem: str, policies: dict[str, Any], findings: list[Finding]
) -> None:
    arquivo = project / "Dockerfile"
    if not arquivo.is_file():
        findings.append(
            Finding("ARQUIVO-AUSENTE", "erro", "ARC-004", "Dockerfile não encontrado.", "Dockerfile")
        )
        return
    args: dict[str, str] = {}
    estagios: set[str] = set()
    imagens: list[tuple[int, str]] = []
    usuario: str | None = None
    for numero, linha in enumerate(arquivo.read_text(encoding="utf-8").splitlines(), 1):
        texto = linha.strip()
        if not texto or texto.startswith("#"):
            continue
        partes = texto.split()
        instrucao = partes[0].upper()
        if instrucao == "ARG" and len(partes) > 1 and "=" in partes[1]:
            nome, _, valor = partes[1].partition("=")
            args[nome] = valor.strip("\"'")
        elif instrucao == "FROM":
            resto = [p for p in partes[1:] if not p.startswith("--")]
            if resto:
                imagens.append((numero, resto[0]))
                if len(resto) >= 3 and resto[1].upper() == "AS":
                    estagios.add(resto[2])
        elif instrucao == "USER" and len(partes) > 1:
            usuario = partes[1]

    container = policies["runtime"].get("container") or {}
    esperada = (container.get("base_images") or {}).get(linguagem)
    proibir_latest = container.get("forbid_tag_latest", True)

    for numero, imagem in imagens:
        if imagem in estagios:
            continue
        resolvida = re.sub(r"\$\{?(\w+)\}?", lambda m: args.get(m.group(1), m.group(0)), imagem)
        local = f"Dockerfile:{numero}"
        if "@sha256:" not in resolvida:
            ultimo = resolvida.rsplit("/", 1)[-1]
            tag = ultimo.split(":", 1)[1] if ":" in ultimo else ""
            if not tag or (proibir_latest and tag == "latest"):
                findings.append(
                    Finding(
                        "IMG-LATEST",
                        "erro",
                        "ARC-004",
                        f"Imagem '{resolvida}' sem tag fixa ou com 'latest'.",
                        local,
                    )
                )
        if ".azurecr.io/" not in resolvida:
            findings.append(
                Finding(
                    "IMG-REGISTRY",
                    "erro",
                    "ARC-004",
                    f"Imagem '{resolvida}' fora do ACR corporativo.",
                    local,
                )
            )
        elif esperada and ".azurecr.io/" in str(esperada):
            if resolvida.split(".azurecr.io/")[-1] != str(esperada).split(".azurecr.io/")[-1]:
                findings.append(
                    Finding(
                        "IMG-BASE",
                        "aviso",
                        "ARC-002",
                        f"Imagem base '{resolvida}' difere da corporativa esperada '{esperada}'.",
                        local,
                    )
                )

    if usuario is None or usuario.split(":")[0].lower() in ("root", "0"):
        findings.append(
            Finding(
                "USER-ROOT",
                "erro",
                "ARC-004",
                "O container deve rodar como usuário não-root (instrução USER).",
                "Dockerfile",
            )
        )


_HELM_EXIGIDOS = (
    "runAsNonRoot",
    "readOnlyRootFilesystem",
    "allowPrivilegeEscalation",
    "livenessProbe",
    "readinessProbe",
    "resources",
    "cost-center",
    "owner",
    "environment",
    "azure.workload.identity",
)


def _check_helm(project: Path, findings: list[Finding]) -> None:
    pasta = project / "helm"
    if not pasta.is_dir():
        findings.append(
            Finding("HELM-AUSENTE", "aviso", "ARC-004", "Pasta helm/ não encontrada.", "helm/")
        )
        return
    templates = pasta / "templates"
    texto = ""
    if templates.is_dir():
        texto = "\n".join(
            p.read_text(encoding="utf-8") for p in sorted(templates.rglob("*")) if p.is_file()
        )
    for item in _HELM_EXIGIDOS:
        if item not in texto:
            findings.append(
                Finding(
                    "HELM-REQUISITO",
                    "erro",
                    "ARC-004",
                    f"Helm chart sem '{item}' (requisito obrigatório do deployment).",
                    "helm/templates",
                )
            )
    values = pasta / "values.yaml"
    if values.is_file() and re.search(r"tag:\s*[\"']?latest", values.read_text(encoding="utf-8")):
        findings.append(
            Finding("IMG-LATEST", "erro", "ARC-004", "values.yaml usa a tag 'latest'.", "helm/values.yaml")
        )


def _check_workflows(project: Path, findings: list[Finding]) -> None:
    pasta = project / ".github" / "workflows"
    for nome in ("ci.yml", "cd.yml"):
        if not (pasta / nome).is_file():
            findings.append(
                Finding(
                    "ARQUIVO-AUSENTE",
                    "erro",
                    "PIP-001",
                    f"Workflow obrigatório '{nome}' não encontrado.",
                    f".github/workflows/{nome}",
                )
            )
    if not pasta.is_dir():
        return
    for arquivo in sorted(list(pasta.glob("*.yml")) + list(pasta.glob("*.yaml"))):
        texto = arquivo.read_text(encoding="utf-8")
        rel = f".github/workflows/{arquivo.name}"
        if "permissions:" not in texto:
            findings.append(
                Finding(
                    "WORKFLOW-SEM-PERMISSIONS",
                    "erro",
                    "PIP-001",
                    "Declare 'permissions:' explícito (menor privilégio).",
                    rel,
                )
            )
        if re.search(r"secrets\.AZURE_CREDENTIALS|client-secret\s*:", texto):
            findings.append(
                Finding(
                    "AZURE-CREDENCIAL",
                    "erro",
                    "PIP-001",
                    "Credenciais do Azure em secrets são proibidas; use OIDC.",
                    rel,
                )
            )
        for numero, linha in enumerate(texto.splitlines(), 1):
            m = re.search(r"uses:\s*([^\s@]+)@([^\s#]+)", linha)
            if not m:
                continue
            acao, ref = m.groups()
            if acao.startswith(("./", "docker://")) or re.fullmatch(r"[0-9a-f]{40}", ref):
                continue
            if ref.startswith("REPLACE_WITH_SHA"):
                findings.append(
                    Finding(
                        "ACTION-PLACEHOLDER",
                        "aviso",
                        "PIP-001",
                        f"'{acao}' ainda usa o placeholder de SHA.",
                        f"{rel}:{numero}",
                    )
                )
            else:
                findings.append(
                    Finding(
                        "ACTION-SEM-SHA",
                        "erro",
                        "PIP-001",
                        f"'{acao}@{ref}': fixe a action pelo SHA do commit, não por tag.",
                        f"{rel}:{numero}",
                    )
                )


# --------------------------------------------------------------------------------------
# Padrões de código proibidos (SEC-007) e boas práticas
# --------------------------------------------------------------------------------------

PY = {".py"}
JS = {".ts", ".tsx", ".js", ".mjs", ".cjs"}
_SQL = r"(SELECT\s.+\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)"

_PADROES: list[tuple[str, re.Pattern[str], set[str], str, str, str]] = [
    ("SEC007-EVAL", re.compile(r"(?<![\w.])(eval|exec)\s*\("), PY, "SEC-007", "erro",
     "Uso de eval/exec."),
    ("SEC007-EVAL", re.compile(r"(?<![\w.])eval\s*\(|new\s+Function\s*\("), JS, "SEC-007", "erro",
     "Uso de eval ou new Function."),
    ("SEC007-SHELL", re.compile(r"shell\s*=\s*True"), PY, "SEC-007", "erro",
     "subprocess com shell=True."),
    ("SEC007-SHELL",
     re.compile(r"import\s*\{[^}]*\bexec(Sync)?\b[^}]*\}\s*from\s*['\"](node:)?child_process['\"]"),
     JS, "SEC-007", "erro", "child_process.exec; use lista de argumentos sem shell."),
    ("SEC007-PICKLE", re.compile(r"\bpickle\.loads?\s*\("), PY, "SEC-007", "erro",
     "Desserialização com pickle."),
    ("SEC007-TLS", re.compile(r"verify\s*=\s*False"), PY, "SEC-007", "erro",
     "Verificação TLS desabilitada."),
    ("SEC007-TLS", re.compile(r"rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED"), JS,
     "SEC-007", "erro", "Verificação TLS desabilitada."),
    ("SEC007-CORS", re.compile(r"allow_origins\s*=\s*\[\s*['\"]\*['\"]"), PY, "SEC-007", "erro",
     "CORS com '*'."),
    ("SEC007-CORS", re.compile(r"origin\s*:\s*(\[\s*)?['\"]\*['\"]"), JS, "SEC-007", "erro",
     "CORS com '*'."),
    ("SEC007-HASH", re.compile(r"hashlib\.(md5|sha1)\s*\("), PY, "SEC-007", "erro",
     "Algoritmo de hash fraco (MD5/SHA-1)."),
    ("SEC007-HASH", re.compile(r"createHash\(\s*['\"](md5|sha1)['\"]"), JS, "SEC-007", "erro",
     "Algoritmo de hash fraco (MD5/SHA-1)."),
    ("SEC007-SQL", re.compile(r"(?i)f['\"][^'\"\n]*\b" + _SQL + r"\b[^'\"\n]*\{"), PY, "SEC-007",
     "erro", "SQL montado por interpolação; use consulta parametrizada."),
    ("SEC007-SQL", re.compile(r"(?i)\b" + _SQL + r"\b[^\n]*['\"]\s*\+"), PY | JS, "SEC-007",
     "erro", "SQL montado por concatenação; use consulta parametrizada."),
    ("SEC007-SQL", re.compile(r"(?i)`[^`\n]*\b" + _SQL + r"\b[^`\n]*\$\{"), JS, "SEC-007",
     "erro", "SQL montado por interpolação; use consulta parametrizada."),
    ("SEC007-RANDOM", re.compile(r"Math\.random\s*\("), JS, "SEC-007", "aviso",
     "Math.random não deve gerar tokens; use crypto.randomUUID."),
    ("SEC007-RANDOM",
     re.compile(r"(?<![\w.])random\.(random|randint|choice|getrandbits)\s*\("), PY, "SEC-007",
     "aviso", "random não deve gerar tokens; use o módulo secrets."),
    ("SEC007-TRACEBACK", re.compile(r"traceback\.format_exc\s*\("), PY, "SEC-007", "aviso",
     "Não devolva stack trace na resposta da API."),
    ("SEC003-SEGREDO",
     re.compile(r"(?i)\b(password|passwd|secret|api[_-]?key|client[_-]?secret|connection[_-]?string)"
                r"\b\s*[:=]\s*['\"][^'\"\s]{6,}['\"]"),
     PY | JS, "SEC-003", "aviso", "Possível segredo literal no código."),
    ("COD-PRINT", re.compile(r"(?<![\w.])print\s*\("), PY, "COD-002", "aviso",
     "Use o logger padrão em vez de print."),
    ("COD-CONSOLE", re.compile(r"console\.(log|debug)\s*\("), JS, "COD-001", "aviso",
     "Use o logger padrão (pino) em vez de console.log."),
]

_PULAR = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", "tests", "dist", "build", "kb", "htmlcov",
}


def _scan_code(project: Path, findings: list[Finding]) -> None:
    for pasta, subpastas, arquivos in os.walk(project):
        subpastas[:] = [d for d in subpastas if d not in _PULAR]
        for nome in arquivos:
            caminho = Path(pasta) / nome
            sufixo = caminho.suffix.lower()
            if sufixo not in PY and sufixo not in JS:
                continue
            try:
                linhas = caminho.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            rel = caminho.relative_to(project).as_posix()
            for numero, linha in enumerate(linhas, 1):
                if linha.strip().startswith(("#", "//")):
                    continue
                for regra, regex, extensoes, politica, severidade, mensagem in _PADROES:
                    if sufixo in extensoes and regex.search(linha):
                        findings.append(
                            Finding(regra, severidade, politica, mensagem, f"{rel}:{numero}")
                        )


# --------------------------------------------------------------------------------------
# Orquestração
# --------------------------------------------------------------------------------------


def run_checks(project: Path, policies: dict[str, Any]) -> list[Finding]:
    findings: list[Finding] = []
    pyproject = project / "pyproject.toml"
    package = project / "package.json"
    linguagem: str | None = None

    if pyproject.is_file():
        dados = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        _check_deps(
            _python_dependencies(dados), "python", policies, "pyproject.toml", findings,
            _normalize_py,
        )
        _check_python_runtime(project, dados, policies, findings)
        linguagem = "python"
    if package.is_file():
        dados_node = json.loads(package.read_text(encoding="utf-8"))
        _check_deps(
            _node_dependencies(dados_node), "nodejs", policies, "package.json", findings,
            _normalize_node,
        )
        _check_node_runtime(project, dados_node, policies, findings)
        linguagem = linguagem or "nodejs"
    if linguagem is None:
        findings.append(
            Finding(
                "PROJETO-NAO-RECONHECIDO",
                "erro",
                "ARC-001",
                "Nem pyproject.toml nem package.json foram encontrados.",
                "",
            )
        )
        return findings

    _check_dockerfile(project, linguagem, policies, findings)
    _check_helm(project, findings)
    _check_workflows(project, findings)
    _scan_code(project, findings)
    return findings


def format_text(project: Path, findings: list[Finding]) -> str:
    erros = [f for f in findings if f.severity == "erro"]
    avisos = [f for f in findings if f.severity == "aviso"]
    linhas = [
        f"policy-check: {project}",
        f"Resultado: {len(erros)} erro(s), {len(avisos)} aviso(s)",
        "",
    ]
    for f in erros + avisos:
        etiqueta = "[ERRO]" if f.severity == "erro" else "[AVISO]"
        local = f"  {f.location}" if f.location else ""
        linhas.append(f"{etiqueta} {f.rule} ({f.policy}){local}")
        linhas.append(f"    {f.message}")
    if not findings:
        linhas.append("Nenhuma violação encontrada.")
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except (AttributeError, OSError):
            pass
    ap = argparse.ArgumentParser(description="Valida um projeto contra as políticas da base.")
    ap.add_argument("--policies", required=True, type=Path, help="pasta com os 3 arquivos yaml")
    ap.add_argument("--project", default=".", type=Path, help="raiz do projeto a validar")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--strict", action="store_true", help="avisos também fazem o comando falhar")
    args = ap.parse_args(argv)

    try:
        policies = load_policies(args.policies)
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2

    projeto = args.project.resolve()
    findings = run_checks(projeto, policies)

    if args.format == "json":
        print(json.dumps([asdict(f) for f in findings], ensure_ascii=False, indent=2))
    else:
        print(format_text(projeto, findings))

    tem_erro = any(f.severity == "erro" for f in findings)
    tem_aviso = any(f.severity == "aviso" for f in findings)
    return 1 if tem_erro or (args.strict and tem_aviso) else 0


if __name__ == "__main__":
    sys.exit(main())
