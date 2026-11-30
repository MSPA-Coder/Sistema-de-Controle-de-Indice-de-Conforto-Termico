"""O que o repositório entrega tem de ser inicializável, não só seguro.

POR QUE ESTE ARQUIVO EXISTE

Em 02/09/2026 a correção CT-02 acrescentou `app_factory._validar_transporte`,
que recusa a inicialização quando o cookie de sessão sairia sem `Secure` e a
escuta não é loopback. A guarda está certa.

O que ninguém revisitou foi o outro lado: o `compose.yaml` fixa
`CONFORTO_HOST: 0.0.0.0` -- e não há alternativa, porque em contêiner escutar
em loopback torna a porta publicada inalcançável --, enquanto o padrão de
`CONFORTO_COOKIE_SEGURO` continuava `0`, de 19/08. A combinação que o
repositório entregava, portanto, **não subia**: o `ict` morria no arranque.

O defeito passou despercebido por três semanas, e a razão importa mais que o
defeito: a CI executa o estágio `quality`, que roda testes e linters mas
**não levanta o `ict`**; e a pilha local de quem desenvolve seguia servindo uma
imagem construída antes da guarda, porque `docker compose up -d` sem `--build`
reaproveita a imagem que já existe. Nenhum dos dois caminhos jamais executou a
configuração entregue.

Este teste executa. Não sobe contêiner: lê os valores que o repositório
declara e submete a combinação à mesma função que decide no arranque real.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from sharedauth.config import ler_flag

from app.app_factory import HOSTS_LOOPBACK, AppConfig, _validar_transporte

RAIZ = Path(__file__).resolve().parents[1]

INTERPOLACAO_COMPOSE = re.compile(
    r"^\$\{(?P<nome>[A-Z][A-Z0-9_]*)(?:(?P<operador>:-|-)(?P<padrao>[^}]*))?\}$"
)
VALOR_ENV = re.compile(r"^CONFORTO_COOKIE_SEGURO=(.*)$", re.M)


def _carregar_compose(texto: str) -> dict:
    dados = yaml.safe_load(texto)
    assert isinstance(dados, dict) and isinstance(dados.get("services"), dict)
    return dados


def _ambiente_do_servico(compose: dict, nome: str) -> dict[str, str]:
    servico = compose["services"].get(nome)
    assert isinstance(servico, dict), f"servico {nome} nao encontrado no compose.yaml"
    ambiente = servico.get("environment", {})
    if isinstance(ambiente, dict):
        return {str(chave): "" if valor is None else str(valor) for chave, valor in ambiente.items()}
    if isinstance(ambiente, list):
        return {
            item.split("=", 1)[0]: item.split("=", 1)[1] if "=" in item else ""
            for item in ambiente
        }
    raise AssertionError(f"environment invalido para {nome}: {type(ambiente).__name__}")


def _resolver_compose(valor: str, nome_esperado: str) -> str:
    """Resolve literal ou default simples; rejeita interpolation fora deste contrato."""
    if "${" not in valor:
        return valor
    achado = INTERPOLACAO_COMPOSE.fullmatch(valor)
    assert achado, f"interpolacao Compose nao suportada para {nome_esperado}: {valor!r}"
    assert achado.group("nome") == nome_esperado, (
        f"esperava {nome_esperado}, recebi {achado.group('nome')}"
    )
    padrao = achado.group("padrao")
    assert padrao is not None, f"{nome_esperado} precisa de um default no Compose"
    return padrao


def _assert_host_publicado(host: str) -> None:
    assert host not in HOSTS_LOOPBACK, (
        f"CONFORTO_HOST em loopback no compose: {host}. Em contêiner isso torna "
        "a porta publicada inalcançável; se foi deliberado, este arquivo inteiro "
        "precisa ser reavaliado."
    )


def _destino_montagem(montagem: str | dict) -> str:
    if isinstance(montagem, dict):
        destino = montagem.get("target")
        assert isinstance(destino, str), f"destino de volume Compose invalido: {montagem!r}"
        return destino
    partes = [parte for parte in montagem.split(":") if parte.startswith("/")]
    assert partes, f"destino de volume Compose nao reconhecido: {montagem!r}"
    # Na sintaxe curta, o alvo do contêiner é o último segmento absoluto;
    # isso também tolera caminho de origem Windows e o sufixo opcional :ro.
    return partes[-1]


def _bool_declarado(bruto: str, monkeypatch) -> bool:
    """Interpreta o valor com a MESMA função que a aplicação usa.

    Não vale codificar aqui o que conta como verdadeiro: se `ler_flag` mudar de
    ideia sobre `"0"`, `"nao"` ou `""`, este teste tem de mudar junto.
    """
    monkeypatch.setenv("CONFORTO_COOKIE_SEGURO", bruto.strip())
    return ler_flag("CONFORTO_COOKIE_SEGURO", padrao=False, estrito=False)


def _config(host: str) -> AppConfig:
    # Só `host` importa para `_validar_transporte`; o resto é o mínimo que o
    # dataclass exige.
    return AppConfig(
        debug=False,
        host=host,
        port=5000,
        threaded=True,
        max_content_length=1024 * 1024,
    )


def test_o_compose_declara_escuta_fora_de_loopback():
    """Controle: se um dia o compose escutar em loopback, o resto muda de sentido."""
    compose = _carregar_compose((RAIZ / "compose.yaml").read_text(encoding="utf-8"))
    declarado = _ambiente_do_servico(compose, "ict").get("CONFORTO_HOST")

    assert declarado, "ict nao declara CONFORTO_HOST no compose.yaml"
    _assert_host_publicado(_resolver_compose(declarado, "CONFORTO_HOST"))


def test_o_padrao_do_compose_consegue_iniciar(monkeypatch):
    compose = _carregar_compose((RAIZ / "compose.yaml").read_text(encoding="utf-8"))
    ambiente = _ambiente_do_servico(compose, "ict")

    assert "CONFORTO_COOKIE_SEGURO" in ambiente, "ict nao declara CONFORTO_COOKIE_SEGURO"
    assert "CONFORTO_HOST" in ambiente, "ict nao declara CONFORTO_HOST"

    seguro = _bool_declarado(
        _resolver_compose(ambiente["CONFORTO_COOKIE_SEGURO"], "CONFORTO_COOKIE_SEGURO"),
        monkeypatch,
    )
    host = _resolver_compose(ambiente["CONFORTO_HOST"], "CONFORTO_HOST")
    _validar_transporte(_config(host), seguro)


def test_o_env_de_exemplo_local_consegue_iniciar(monkeypatch):
    """É o arquivo que a pessoa copia para `.env.docker` antes do primeiro `up`."""
    achados = VALOR_ENV.findall((RAIZ / ".env.docker.example").read_text(encoding="utf-8"))
    compose = _carregar_compose((RAIZ / "compose.yaml").read_text(encoding="utf-8"))
    declarado = _ambiente_do_servico(compose, "ict").get("CONFORTO_HOST")

    assert len(achados) == 1, f"esperava uma declaração, achei {len(achados)}"
    assert declarado, "ict nao declara CONFORTO_HOST no compose.yaml"

    seguro = _bool_declarado(achados[0], monkeypatch)
    host = _resolver_compose(declarado, "CONFORTO_HOST")
    _validar_transporte(_config(host), seguro)


def test_leitor_compose_preserva_valores_aspados_e_environment_em_lista():
    """YAML equivalente continua legível após aspas e troca do formato de environment."""
    compose = _carregar_compose(
        """
services:
  ict:
    environment:
      CONFORTO_HOST: "0.0.0.0"
      CONFORTO_COOKIE_SEGURO: ${CONFORTO_COOKIE_SEGURO:-1}
  coletor:
    environment:
      - SMTP_PASS=
"""
    )
    ambiente = _ambiente_do_servico(compose, "ict")

    assert ambiente["CONFORTO_HOST"] == "0.0.0.0"
    assert _resolver_compose(ambiente["CONFORTO_HOST"], "CONFORTO_HOST") == "0.0.0.0"
    assert _resolver_compose(ambiente["CONFORTO_COOKIE_SEGURO"], "CONFORTO_COOKIE_SEGURO") == "1"
    assert _ambiente_do_servico(compose, "coletor") == {"SMTP_PASS": ""}


def test_host_loopback_interpolado_e_recusado():
    compose = _carregar_compose(
        """
services:
  ict:
    environment:
      CONFORTO_HOST: ${CONFORTO_HOST:-127.0.0.1}
"""
    )
    host = _resolver_compose(
        _ambiente_do_servico(compose, "ict")["CONFORTO_HOST"], "CONFORTO_HOST"
    )

    assert host == "127.0.0.1"
    with pytest.raises(AssertionError, match="loopback"):
        _assert_host_publicado(host)


def test_literal_seguro_do_compose_e_aceito():
    assert _resolver_compose("1", "CONFORTO_COOKIE_SEGURO") == "1"


def test_a_guarda_continua_recusando_o_que_deve_recusar():
    """Controle negativo: sem ele, os dois acima passariam com a guarda morta."""
    with pytest.raises(RuntimeError, match="CONFORTO_COOKIE_SEGURO"):
        _validar_transporte(_config("0.0.0.0"), False)


def _variaveis_do_servico(nome: str) -> set[str]:
    """Nomes de variavel do `environment:` de um servico do `compose.yaml`."""
    compose = _carregar_compose((RAIZ / "compose.yaml").read_text(encoding="utf-8"))
    return set(_ambiente_do_servico(compose, nome))


def test_o_servico_que_envia_email_recebe_a_senha_smtp():
    """Quem envia e-mail e o `coletor` (`Email.enviar` e a fila de notificacoes).

    `SMTP_PASS` so estava no `ict`, que apenas mostra "ha senha configurada":
    seguir o RUNBOOK deixava a tela dizendo que a senha existia e o coletor
    tentava `login(usuario, "")`.
    """
    assert "SMTP_PASS" in _variaveis_do_servico("coletor")
    assert "SMTP_PASS" in _variaveis_do_servico("ict")


def test_o_ict_nao_monta_volume_em_workspace_instance():
    """Chave de sessao e tokens vem de `/run/secrets`; o volume `instance` era um
    segundo lugar onde uma chave de assinatura antiga ficava esquecida."""
    compose = _carregar_compose((RAIZ / "compose.yaml").read_text(encoding="utf-8"))
    volumes = compose["services"]["ict"].get("volumes", [])
    destinos = {_destino_montagem(montagem) for montagem in volumes}
    assert "/workspace/instance" not in destinos
    assert "app_instance" not in compose.get("volumes", {})
