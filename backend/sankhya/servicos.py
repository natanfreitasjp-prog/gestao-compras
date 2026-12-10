from django.utils import timezone

from .cliente import ClienteSankhya, ErroSankhya
from .models import SyncExecucao


def testar_conexao(gatilho=SyncExecucao.Gatilho.MANUAL, usuario=None) -> SyncExecucao:
    from django.conf import settings

    ex = SyncExecucao.objects.create(
        entidade="conexao", gatilho=gatilho, disparado_por=usuario, ambiente=settings.SANKHYA_ENV
    )
    try:
        r = ClienteSankhya.das_configuracoes().testar_conexao()
        ex.situacao = SyncExecucao.Situacao.SUCESSO
        ex.mensagem = f"Autenticação OK no ambiente {r['ambiente']} em {r['ms']} ms."
    except ErroSankhya as e:
        ex.situacao = SyncExecucao.Situacao.FALHA
        ex.mensagem = str(e)
    ex.finalizado_em = timezone.now()
    ex.save()
    return ex
