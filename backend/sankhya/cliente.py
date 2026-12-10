"""Cliente da API Gateway do Sankhya (somente leitura).

Baseado na documentação oficial (consultada em 10/12/2026):
- Autenticação OAuth 2.0 client_credentials:
  POST https://api.sankhya.com.br/authenticate
  form: client_id, client_secret, grant_type=client_credentials
  header: X-Token (gerado no Sankhya Om em Configurações Gateway)
  https://developer.sankhya.com.br/reference/post_authenticate
- Serviços: POST /gateway/v1/mge/service.sbr?serviceName=...&outputType=json
  com Authorization: Bearer <token>.
- loadRecords: paginação por offsetPage, enquanto hasMoreResult = "true".
  https://developer.sankhya.com.br/reference/get_loadrecords
- Limites: 1.000 requisições/min por cliente, timeout de 1 min, paginação obrigatória.

Este cliente NÃO expõe nenhum serviço de gravação. A integração é de leitura.
"""

from __future__ import annotations

import base64
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Iterator

import requests

log = logging.getLogger(__name__)

GATEWAYS = {
    "producao": "https://api.sankhya.com.br",
    "sandbox": "https://api.sandbox.sankhya.com.br",
}

# Serviços permitidos: apenas leitura. Qualquer outro nome é recusado.
SERVICOS_LEITURA = frozenset(
    {
        "CRUDServiceProvider.loadRecords",
        "CRUDServiceProvider.loadRecord",
        "CRUDServiceProvider.loadView",
    }
)


class ErroSankhya(Exception):
    """Falha de comunicação ou erro retornado pelo Sankhya."""


class ErroAutenticacaoSankhya(ErroSankhya):
    pass


class LimitadorTaxa:
    """Garante no máximo `maximo` chamadas por `janela` segundos."""

    def __init__(self, maximo: int = 900, janela: float = 60.0):
        self.maximo, self.janela = maximo, janela
        self._chamadas: deque[float] = deque()
        self._lock = threading.Lock()

    def aguardar(self):
        with self._lock:
            agora = time.monotonic()
            while self._chamadas and agora - self._chamadas[0] > self.janela:
                self._chamadas.popleft()
            if len(self._chamadas) >= self.maximo:
                espera = self.janela - (agora - self._chamadas[0])
                if espera > 0:
                    time.sleep(espera)
            self._chamadas.append(time.monotonic())


@dataclass
class Pagina:
    registros: list[dict[str, Any]]
    tem_mais: bool
    total: int | None = None


@dataclass
class ClienteSankhya:
    client_id: str
    client_secret: str
    x_token: str
    ambiente: str = "sandbox"
    timeout: float = 60.0
    tentativas: int = 4
    sessao: requests.Session = field(default_factory=requests.Session)
    limitador: LimitadorTaxa = field(default_factory=LimitadorTaxa)
    _token: str | None = field(default=None, init=False, repr=False)
    _expira_em: float = field(default=0.0, init=False, repr=False)

    @classmethod
    def das_configuracoes(cls) -> "ClienteSankhya":
        from django.conf import settings

        faltando = [
            n for n in ("SANKHYA_CLIENT_ID", "SANKHYA_CLIENT_SECRET", "SANKHYA_X_TOKEN")
            if not getattr(settings, n)
        ]
        if faltando:
            raise ErroAutenticacaoSankhya("Credenciais do Sankhya não configuradas: " + ", ".join(faltando))
        return cls(
            client_id=settings.SANKHYA_CLIENT_ID,
            client_secret=settings.SANKHYA_CLIENT_SECRET,
            x_token=settings.SANKHYA_X_TOKEN,
            ambiente=settings.SANKHYA_ENV,
        )

    @property
    def base_url(self) -> str:
        try:
            return GATEWAYS[self.ambiente]
        except KeyError as e:
            raise ErroSankhya(f"Ambiente Sankhya desconhecido: {self.ambiente}") from e

    # ---------- autenticação ----------
    def autenticar(self, forcar: bool = False) -> str:
        if self._token and not forcar and time.time() < self._expira_em - 60:
            return self._token
        self.limitador.aguardar()
        try:
            r = self.sessao.post(
                f"{self.base_url}/authenticate",
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "grant_type": "client_credentials",
                },
                headers={"X-Token": self.x_token, "Accept": "application/json"},
                timeout=self.timeout,
            )
        except requests.RequestException as e:
            raise ErroSankhya(f"Falha de conexão ao autenticar no Sankhya: {e}") from e
        if r.status_code in (400, 401):
            raise ErroAutenticacaoSankhya(
                f"Sankhya recusou as credenciais (HTTP {r.status_code}). Confira client_id, "
                "client_secret e X-Token, e se são todos do mesmo ambiente (sandbox ou produção)."
            )
        if r.status_code >= 400:
            raise ErroSankhya(f"Erro do Sankhya ao autenticar: HTTP {r.status_code}")
        dados = r.json()
        token = dados.get("access_token") or dados.get("token")
        if not token:
            raise ErroAutenticacaoSankhya("Resposta de autenticação sem access_token.")
        self._token = token
        self._expira_em = time.time() + int(dados.get("expires_in") or 300)
        return token

    # ---------- chamada de serviço ----------
    def chamar(self, servico: str, corpo: dict[str, Any]) -> dict[str, Any]:
        if servico not in SERVICOS_LEITURA:
            raise ErroSankhya(f"Serviço não permitido (integração somente leitura): {servico}")
        url = f"{self.base_url}/gateway/v1/mge/service.sbr"
        params = {"serviceName": servico, "outputType": "json"}
        payload = {"serviceName": servico, "requestBody": corpo}
        reautenticou = False
        for tentativa in range(1, self.tentativas + 1):
            token = self.autenticar()
            self.limitador.aguardar()
            try:
                r = self.sessao.post(
                    url, params=params, json=payload, timeout=self.timeout,
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                )
            except requests.RequestException as e:
                if tentativa == self.tentativas:
                    raise ErroSankhya(f"Falha de conexão com o Sankhya: {e}") from e
                self._esperar(tentativa)
                continue
            if r.status_code == 401 and not reautenticou:
                self.autenticar(forcar=True)
                reautenticou = True
                continue
            if r.status_code == 429 or r.status_code >= 500:
                if tentativa == self.tentativas:
                    raise ErroSankhya(f"Sankhya indisponível: HTTP {r.status_code}")
                self._esperar(tentativa)
                continue
            if r.status_code >= 400:
                raise ErroSankhya(f"Sankhya recusou a requisição: HTTP {r.status_code} {r.text[:300]}")
            dados = r.json()
            if str(dados.get("status")) not in ("1", "2"):  # 1 = ok, 2 = ok com aviso
                raise ErroSankhya("Erro retornado pelo Sankhya: " + _mensagem(dados))
            return dados.get("responseBody") or {}
        raise ErroSankhya("Número máximo de tentativas excedido.")

    @staticmethod
    def _esperar(tentativa: int):
        time.sleep(min(2 ** tentativa, 30))

    # ---------- leitura paginada ----------
    def carregar_pagina(
        self, entidade: str, campos: list[str], pagina: int = 0, criterio: str | None = None,
        parametros: list[tuple[Any, str]] | None = None, modificado_desde: str | None = None,
    ) -> Pagina:
        data_set: dict[str, Any] = {
            "rootEntity": entidade,
            "includePresentationFields": "N",
            "offsetPage": str(pagina),
            "ignoreCalculatedFields": "true",
            "entity": {"fieldset": {"list": ",".join(campos)}},
        }
        if criterio:
            data_set["criteria"] = {
                "expression": {"$": criterio},
                "parameter": [{"$": str(v), "type": t} for v, t in (parametros or [])],
            }
        if modificado_desde:
            data_set["modifiedSince"] = modificado_desde
        corpo = self.chamar("CRUDServiceProvider.loadRecords", {"dataSet": data_set})
        return interpretar_entities(corpo.get("entities") or {}, campos)

    def carregar_todos(self, entidade: str, campos: list[str], **kwargs) -> Iterator[dict[str, Any]]:
        pagina = 0
        while True:
            p = self.carregar_pagina(entidade, campos, pagina=pagina, **kwargs)
            yield from p.registros
            if not p.tem_mais:
                return
            pagina += 1

    def testar_conexao(self) -> dict[str, Any]:
        inicio = time.monotonic()
        self.autenticar(forcar=True)
        return {"ambiente": self.ambiente, "ms": int((time.monotonic() - inicio) * 1000)}


def interpretar_entities(entities: dict[str, Any], campos: list[str]) -> Pagina:
    """Converte o formato do loadRecords ({"f0": {"$": v}, ...}) em dicionários
    {CAMPO: valor}, usando os metadados de campos quando presentes."""
    nomes = campos
    meta = (entities.get("metadata") or {}).get("fields", {}).get("field")
    if meta:
        meta = meta if isinstance(meta, list) else [meta]
        nomes = [m.get("name") for m in meta]
    brutos = entities.get("entity") or []
    if isinstance(brutos, dict):
        brutos = [brutos]
    registros = []
    for e in brutos:
        reg = {}
        for i, nome in enumerate(nomes):
            v = e.get(f"f{i}")
            reg[nome] = v.get("$") if isinstance(v, dict) else v
        registros.append(reg)
    total = entities.get("total")
    return Pagina(
        registros=registros,
        tem_mais=str(entities.get("hasMoreResult", "false")).lower() == "true",
        total=int(total) if total not in (None, "") else None,
    )


def _mensagem(dados: dict[str, Any]) -> str:
    msg = dados.get("statusMessage") or ""
    try:
        decod = base64.b64decode(msg, validate=True).decode("utf-8")
        if decod.isprintable():
            return decod
    except Exception:  # noqa: BLE001 - mensagem pode não estar em base64
        pass
    return msg or "sem mensagem"
