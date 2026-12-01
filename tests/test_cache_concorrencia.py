"""Regressões de disputa entre leitura expirada e escrita no cache TTL."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
from types import SimpleNamespace

from app.nucleo import cache as cache_mod


class LockComSinalDeContencao:
    """Encaminha para o RLock e expõe quando uma aquisição fica bloqueada."""

    def __init__(self, lock, escritor_avancou):
        self._lock = lock
        self._escritor_avancou = escritor_avancou

    def __enter__(self):
        adquirido = self._lock.acquire(blocking=False)
        if not adquirido:
            self._escritor_avancou.set()
            self._lock.acquire()
        return self

    def __exit__(self, *_):
        self._lock.release()


def test_leitura_expirada_nao_apaga_gravacao_concorrente(monkeypatch):
    """Uma leitura expirada não pode apagar um valor gravado enquanto ela espera.

    Antes, sem a aquisição em `get` ou `set`, o leitor podia remover a entrada
    velha depois que o escritor já havia substituído a chave pelo valor novo.
    """
    leitor_no_relogio = Event()
    leitor_liberado = Event()
    escritor_avancou = Event()
    chamadas_relogio = 0
    trava_relogio = Lock()

    def agora():
        nonlocal chamadas_relogio
        with trava_relogio:
            chamadas_relogio += 1
            chamada = chamadas_relogio
        if chamada == 1:
            return 100.0
        if chamada == 2:
            leitor_no_relogio.set()
            assert leitor_liberado.wait(5)
        return 106.0

    # Substitui somente o binding usado pelo módulo do cache, sem tocar em
    # time.time para os demais módulos ou threads do processo.
    monkeypatch.setattr(cache_mod, "time", SimpleNamespace(time=agora))
    cache = cache_mod.CacheComTTL(ttl_segundos=5)
    cache.set("chave", "antigo")
    cache._lock = LockComSinalDeContencao(cache._lock, escritor_avancou)

    def gravar():
        try:
            cache.set("chave", "novo")
        finally:
            # Se a aquisição não bloquear, o próprio avanço até o fim do set
            # libera o leitor para tentar remover a entrada velha.
            escritor_avancou.set()

    with ThreadPoolExecutor(max_workers=2) as executor:
        leitor = executor.submit(cache.get, "chave")
        try:
            assert leitor_no_relogio.wait(5)
            escritor = executor.submit(gravar)
            # O evento vem da tentativa que encontrou o RLock ocupado ou da
            # conclusão do set, se a aquisição já não bloquear a escrita.
            assert escritor_avancou.wait(5)
        finally:
            leitor_liberado.set()

        assert leitor.result(timeout=5) is None
        assert escritor.result(timeout=5) is None

    assert cache.get("chave") == "novo"
