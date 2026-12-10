"""Indicadores de desempenho por comprador: pesos da nota, metas individuais e
coletivas e a foto semanal (para o histórico não mudar depois)."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from core.models import ModeloAuditado

# chave: (nome, tipo, sentido) — tipo pct|qtd|horas; sentido +1 maior é melhor, -1 menor é melhor, 0 neutro
CATALOGO = {
    "pedidos_abertos": ("Pedidos sob responsabilidade", "qtd", 0),
    "pedidos_acompanhados": ("Pedidos acompanhados no período", "qtd", 1),
    "followups_registrados": ("Follow-ups realizados", "qtd", 1),
    "followups_em_dia_pct": ("Follow-ups em dia", "pct", 1),
    "followups_vencidos": ("Pedidos sem follow-up (vencido)", "qtd", -1),
    "qualidade_followup_pct": ("Qualidade do follow-up", "pct", 1),
    "pedidos_atrasados": ("Pedidos atrasados", "qtd", -1),
    "entregas_no_prazo_pct": ("Entregas no prazo", "pct", 1),
    "previsao_confiavel_pct": ("Previsão confiável", "pct", 1),
    "mudancas_prazo_por_pedido": ("Mudanças de prazo por pedido entregue", "qtd", -1),
    "atrasos_tratados_pct": ("Atrasos tratados em até 1 dia útil", "pct", 1),
    "tarefas_concluidas": ("Tarefas concluídas", "qtd", 1),
    "tarefas_no_prazo_pct": ("Tarefas no prazo", "pct", 1),
    "tarefas_atrasadas": ("Tarefas vencidas abertas", "qtd", -1),
    "horas_ate_ciencia": ("Horas até a ciência da tarefa", "horas", -1),
    "horas_ate_conclusao": ("Horas até concluir a tarefa", "horas", -1),
    "fornecedores_prospectados": ("Fornecedores prospectados", "qtd", 1),
    "cadastros_completos": ("Cadastros completos (homologados)", "qtd", 1),
    "avisos_escalados": ("Avisos escalados ao coordenador", "qtd", -1),
}

PESOS_PADRAO = {
    "followups_em_dia_pct": 25, "qualidade_followup_pct": 15, "tarefas_no_prazo_pct": 20,
    "entregas_no_prazo_pct": 15, "previsao_confiavel_pct": 10, "atrasos_tratados_pct": 15,
}
INDICADORES_DA_NOTA = list(PESOS_PADRAO)


def pesos_padrao():
    return dict(PESOS_PADRAO)


class ConfiguracaoIndicadores(models.Model):
    """Pesos da nota de desempenho (0 a 100), definidos pelo coordenador. Registro único."""

    pesos = models.JSONField(default=pesos_padrao)
    atualizado_em = models.DateTimeField(auto_now=True)

    @classmethod
    def atual(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def clean(self):
        if set(self.pesos) - set(INDICADORES_DA_NOTA):
            raise ValidationError({"pesos": "Indicador fora da nota."})
        if any(not isinstance(v, (int, float)) or v < 0 for v in self.pesos.values()):
            raise ValidationError({"pesos": "Os pesos precisam ser números maiores ou iguais a zero."})
        if not sum(self.pesos.values()):
            raise ValidationError({"pesos": "Ao menos um peso precisa ser maior que zero."})


class MetaIndicador(ModeloAuditado):
    """Meta mensal de um indicador: individual (com usuário) ou coletiva (sem usuário)."""

    modulo_auditoria = "indicadores"

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                related_name="metas", help_text="Vazio = meta coletiva da equipe.")
    indicador = models.CharField(max_length=40, choices=[(k, v[0]) for k, v in CATALOGO.items()])
    mes = models.DateField(help_text="Primeiro dia do mês.")
    alvo = models.DecimalField(max_digits=10, decimal_places=2)
    ativo = models.BooleanField(default=True)
    observacao = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-mes", "usuario__first_name", "indicador"]
        constraints = [models.UniqueConstraint(fields=["usuario", "indicador", "mes"], name="meta_indicador_unica",
                                               nulls_distinct=False)]

    def __str__(self):
        return f"{self.get_indicador_display()} ≥ {self.alvo}"

    def clean(self):
        if self.mes and self.mes.day != 1:
            self.mes = self.mes.replace(day=1)
        if CATALOGO.get(self.indicador, ("", "", 0))[2] == 0:
            raise ValidationError({"indicador": "Este indicador não serve como meta (não tem sentido de melhor/pior)."})
        if self.alvo is not None and self.alvo < 0:
            raise ValidationError({"alvo": "O alvo não pode ser negativo."})
        if CATALOGO.get(self.indicador, ("", ""))[1] == "pct" and self.alvo is not None and self.alvo > 100:
            raise ValidationError({"alvo": "Percentual vai até 100."})


class IndicadorSemanal(models.Model):
    """Foto dos indicadores de um comprador numa semana (segunda a domingo),
    gravada quando a semana termina. Somente inclusão."""

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    semana = models.DateField(help_text="Segunda-feira da semana.")
    valores = models.JSONField()
    nota = models.DecimalField(max_digits=5, decimal_places=1, null=True)
    calculado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["semana"]
        constraints = [models.UniqueConstraint(fields=["usuario", "semana"], name="indicador_semana_unico")]
