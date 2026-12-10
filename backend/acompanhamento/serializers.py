from rest_framework import serializers

from pedidos.models import PedidoItem

from .models import Alerta, AlertaEvento, Configuracao, Divergencia, Feriado, Followup, Notificacao, RecebimentoFisico, RegraFrequencia


class FollowupSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.CharField(source="usuario.__str__", read_only=True)
    canal_nome = serializers.CharField(source="get_canal_display", read_only=True)
    mudou_previsao = serializers.BooleanField(read_only=True)
    completo = serializers.BooleanField(read_only=True)
    itens = serializers.PrimaryKeyRelatedField(many=True, read_only=True)

    class Meta:
        model = Followup
        fields = [
            "id", "pedido", "usuario", "usuario_nome", "registrado_em", "canal", "canal_nome", "fornecedor_retornou",
            "retorno", "dificuldade", "previsao_anterior", "previsao_nova", "justificativa", "proxima_data",
            "criticidade_no_registro", "itens", "mudou_previsao", "completo",
        ]


class NovoFollowupSerializer(serializers.Serializer):
    canal = serializers.ChoiceField(choices=Followup.Canal.choices)
    retorno = serializers.CharField()
    fornecedor_retornou = serializers.BooleanField(default=True)
    dificuldade = serializers.CharField(required=False, allow_blank=True, default="")
    previsao_nova = serializers.DateField(required=False, allow_null=True, default=None)
    justificativa = serializers.CharField(required=False, allow_blank=True, default="")
    proxima_data = serializers.DateField(required=False, allow_null=True, default=None)
    itens = serializers.PrimaryKeyRelatedField(queryset=PedidoItem.objects.all(), many=True, required=False, default=list)

    def validate_itens(self, v):
        return [i.pk for i in v]


class RecebimentoSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.CharField(source="usuario.__str__", read_only=True)
    item_descricao = serializers.CharField(source="item.descricao", read_only=True)
    item_sequencia = serializers.IntegerField(source="item.sequencia", read_only=True)

    class Meta:
        model = RecebimentoFisico
        fields = ["id", "item", "item_sequencia", "item_descricao", "quantidade", "data_recebimento", "usuario",
                  "usuario_nome", "registrado_em", "observacao"]


class NovoRecebimentoSerializer(serializers.Serializer):
    item = serializers.UUIDField()
    quantidade = serializers.DecimalField(max_digits=16, decimal_places=4)
    data_recebimento = serializers.DateField()
    observacao = serializers.CharField(required=False, allow_blank=True, default="")


class DivergenciaSerializer(serializers.ModelSerializer):
    tipo_nome = serializers.CharField(source="get_tipo_display", read_only=True)
    pedido_numero = serializers.CharField(source="pedido.numero", read_only=True)
    item_sequencia = serializers.IntegerField(source="item.sequencia", default=None, read_only=True)
    item_descricao = serializers.CharField(source="item.descricao", default=None, read_only=True)
    nota_numero = serializers.CharField(source="nota.numero", default=None, read_only=True)
    responsavel_nome = serializers.CharField(source="responsavel.__str__", default=None, read_only=True)

    class Meta:
        model = Divergencia
        fields = ["id", "tipo", "tipo_nome", "pedido", "pedido_numero", "item", "item_sequencia", "item_descricao",
                  "nota", "nota_numero", "esperado", "encontrado", "responsavel", "responsavel_nome", "status",
                  "criada_em", "encerrada_em", "justificativa"]


class AlertaEventoSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.CharField(source="usuario.__str__", default=None, read_only=True)
    tipo_nome = serializers.CharField(source="get_tipo_display", read_only=True)

    class Meta:
        model = AlertaEvento
        fields = ["id", "tipo", "tipo_nome", "registrado_em", "usuario_nome", "texto"]


class AlertaSerializer(serializers.ModelSerializer):
    tipo_nome = serializers.CharField(source="get_tipo_display", read_only=True)
    estado_nome = serializers.CharField(source="get_estado_display", read_only=True)
    responsavel_nome = serializers.CharField(source="responsavel.__str__", default=None, read_only=True)
    link = serializers.CharField(read_only=True)

    class Meta:
        model = Alerta
        fields = ["id", "tipo", "tipo_nome", "titulo", "mensagem", "cor", "critico", "estado", "estado_nome",
                  "responsavel", "responsavel_nome", "pedido", "tarefa", "link", "criado_em", "ciente_em",
                  "escalado_em", "resolvido_em", "adiado_ate"]


class AlertaDetalheSerializer(AlertaSerializer):
    eventos = AlertaEventoSerializer(many=True, read_only=True)

    class Meta(AlertaSerializer.Meta):
        fields = AlertaSerializer.Meta.fields + ["eventos"]


class NotificacaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notificacao
        fields = ["id", "titulo", "texto", "link", "cor", "imediata", "criada_em", "lida_em"]


class ConfiguracaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Configuracao
        exclude = ["id"]


class RegraFrequenciaSerializer(serializers.ModelSerializer):
    class Meta:
        model = RegraFrequencia
        fields = ["id", "nivel", "frequencia_dias"]
        read_only_fields = ["nivel"]


class FeriadoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Feriado
        fields = ["id", "data", "descricao"]
