# -*- coding: utf-8 -*-
"""Algoritmos de Processamento (usáveis em lote e em modelos)."""
import os

from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingProvider, QgsProcessingException,
    QgsProcessingParameterLayout, QgsProcessingParameterEnum, QgsProcessingParameterNumber,
    QgsProcessingParameterBoolean, QgsProcessingParameterFileDestination,
    QgsProcessingParameterString, QgsProcessingOutputString, QgsProcessingOutputNumber,
    QgsProject, QgsPrintLayout,
)
from qgis.PyQt.QtGui import QIcon

from ..core.papers import PAPEIS
from ..core.scaler import (Opcoes, RedimensionadorLayout, Relatorio,
                           ARREDONDAR_PROXIMO, ARREDONDAR_CIMA, ARREDONDAR_EXATA)
from ..core import exporter
from ..core import textos

ICONE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "icon.png")
PAPEIS_LISTA = list(PAPEIS.keys()) + ["Personalizado"]
ARRED = [ARREDONDAR_PROXIMO, ARREDONDAR_CIMA, ARREDONDAR_EXATA]


class _Base(QgsProcessingAlgorithm):
    def group(self):
        return "Layouts"

    def groupId(self):
        return "layouts"

    def icon(self):
        return QIcon(ICONE)

    def flags(self):
        # mexe em objetos do projeto: precisa rodar na thread principal
        return super().flags() | QgsProcessingAlgorithm.FlagNoThreading

    def createInstance(self):
        return self.__class__()

    def _layout(self, parameters, context):
        lay = self.parameterAsLayout(parameters, "LAYOUT", context)
        if lay is None or not isinstance(lay, QgsPrintLayout):
            raise QgsProcessingException("Layout de impressão não encontrado.")
        return lay


class RedimensionarLayout(_Base):
    def name(self):
        return "redimensionar_layout"

    def displayName(self):
        return "Redimensionar layout para outro papel"

    def shortHelpString(self):
        return ("Cria uma cópia do layout em outro tamanho de papel (ex.: A3 → A0), ampliando "
                "proporcionalmente itens, fontes, legenda, barras de escala, tabelas e a simbologia "
                "das camadas no mapa. Arredonda a escala dos mapas. Opcionalmente gera o PDF.\n\n"
                "Use 'Executar como processo em lote' para vários layouts.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterLayout("LAYOUT", "Layout de origem"))
        self.addParameter(QgsProcessingParameterEnum("PAPEL", "Papel de destino", PAPEIS_LISTA,
                                                     defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            "LARGURA", "Largura (mm) — só para Personalizado",
            QgsProcessingParameterNumber.Type.Double, 0, optional=True, minValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            "ALTURA", "Altura (mm) — só para Personalizado",
            QgsProcessingParameterNumber.Type.Double, 0, optional=True, minValue=0))
        self.addParameter(QgsProcessingParameterEnum(
            "ARREDONDAR", "Arredondar escala",
            ["Redonda — mais próxima", "Redonda — para cima", "Exata (só inteiro)"], defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            "ALGARISMOS", "Algarismos significativos", QgsProcessingParameterNumber.Type.Integer, 2,
            minValue=1, maxValue=4))
        self.addParameter(QgsProcessingParameterBoolean(
            "SIMBOLOGIA", "Ampliar a simbologia das camadas no mapa", True))
        self.addParameter(QgsProcessingParameterBoolean(
            "TEXTOS", "Corrigir textos (nome do papel e escalas escritas)", True))
        self.addParameter(QgsProcessingParameterBoolean(
            "CRIAR", "Criar o layout no Gerenciador", True))
        self.addParameter(QgsProcessingParameterEnum(
            "MODO_PDF", "Modo do PDF",
            ["Exportar o layout criado", "Ampliar a página original"], defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            "DPI", "Resolução no papel final (dpi)", QgsProcessingParameterNumber.Type.Integer, 300,
            minValue=72, maxValue=2400))
        self.addParameter(QgsProcessingParameterFileDestination(
            "PDF", "PDF de saída", "PDF (*.pdf)", optional=True, createByDefault=False))
        self.addOutput(QgsProcessingOutputString("LAYOUT_CRIADO", "Layout criado"))

    def processAlgorithm(self, parameters, context, feedback):
        lay = self._layout(parameters, context)
        papel = PAPEIS_LISTA[self.parameterAsEnum(parameters, "PAPEL", context)]
        textos = self.parameterAsBool(parameters, "TEXTOS", context)
        op = Opcoes(
            papel=papel,
            largura=self.parameterAsDouble(parameters, "LARGURA", context),
            altura=self.parameterAsDouble(parameters, "ALTURA", context),
            arredondar=ARRED[self.parameterAsEnum(parameters, "ARREDONDAR", context)],
            algarismos=self.parameterAsInt(parameters, "ALGARISMOS", context),
            ajustar_simbologia=self.parameterAsBool(parameters, "SIMBOLOGIA", context),
            trocar_nome_papel=textos, corrigir_escala_texto=textos, sobrescrever=True)
        criar = self.parameterAsBool(parameters, "CRIAR", context)
        pdf = self.parameterAsFileOutput(parameters, "PDF", context)
        modo = self.parameterAsEnum(parameters, "MODO_PDF", context)
        dpi = self.parameterAsInt(parameters, "DPI", context)
        if not criar and not pdf:
            raise QgsProcessingException("Marque 'Criar o layout' e/ou informe o PDF de saída.")

        def log(nivel, msg):
            if nivel == "erro":
                feedback.reportError(msg)
            elif nivel == "aviso":
                feedback.pushWarning(msg)
            else:
                feedback.pushInfo(msg)

        motor = RedimensionadorLayout(op, Relatorio(log))
        novo = motor.redimensiona(lay) if criar else None
        res = {"LAYOUT_CRIADO": novo.name() if novo else ""}
        if pdf:
            if modo == 0 and novo is not None:
                st = exporter.config_pdf(novo, dpi, motor.rel.aviso)
                exporter._checa(exporter.QgsLayoutExporter(novo).exportToPdf(pdf, st))
            else:
                motor.pdf_ampliado(lay, pdf, dpi=max(72, dpi * motor.fator), preparar=novo is None)
            res["PDF"] = pdf
        return res


class ExportarLayout(_Base):
    def name(self):
        return "exportar_layout"

    def displayName(self):
        return "Exportar layout (PDF/PNG)"

    def shortHelpString(self):
        return ("Exporta um layout do Gerenciador para PDF ou PNG, usando as configurações do "
                "layout. Com atlas ativo, gera o atlas. A extensão do arquivo de saída define o "
                "formato. Use 'Executar como processo em lote' para vários layouts.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterLayout("LAYOUT", "Layout"))
        self.addParameter(QgsProcessingParameterNumber(
            "DPI", "Resolução (dpi) — 0 usa a do layout", QgsProcessingParameterNumber.Type.Integer, 0,
            minValue=0, maxValue=2400))
        self.addParameter(QgsProcessingParameterFileDestination(
            "OUTPUT", "Arquivo de saída", "PDF (*.pdf);;PNG (*.png)"))

    def processAlgorithm(self, parameters, context, feedback):
        lay = self._layout(parameters, context)
        dpi = self.parameterAsInt(parameters, "DPI", context) or None
        saida = self.parameterAsFileOutput(parameters, "OUTPUT", context)
        ext = os.path.splitext(saida)[1].lower()
        exp = exporter.QgsLayoutExporter(lay)
        atlas = lay.atlas()
        usa_atlas = atlas.enabled() and atlas.coverageLayer() is not None
        if ext == ".png":
            st = exporter.config_png(lay, dpi)
            if usa_atlas:
                exporter._checa(exporter.QgsLayoutExporter.exportToImage(
                    atlas, os.path.splitext(saida)[0], "png", st))
            else:
                exporter._checa(exp.exportToImage(saida, st))
        else:
            if ext != ".pdf":
                saida += ".pdf"
            st = exporter.config_pdf(lay, dpi)
            if usa_atlas:
                exporter._checa(exporter.QgsLayoutExporter.exportToPdf(atlas, saida, st))
            else:
                exporter._checa(exp.exportToPdf(saida, st))
        feedback.pushInfo(f"Gerado: {saida}")
        return {"OUTPUT": saida}


class SubstituirTexto(_Base):
    def name(self):
        return "substituir_texto"

    def displayName(self):
        return "Substituir texto em layouts"

    def shortHelpString(self):
        return ("Procura um texto nos rótulos dos layouts e troca pelo novo valor: só o trecho "
                "encontrado ou o rótulo inteiro. Sem layout escolhido, procura em todos os layouts "
                "do projeto. Salve o projeto depois para manter as alterações.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterLayout(
            "LAYOUT", "Layout (vazio = todos os layouts do projeto)", optional=True))
        self.addParameter(QgsProcessingParameterString("PROCURAR", "Procurar"))
        self.addParameter(QgsProcessingParameterString(
            "SUBSTITUIR", "Substituir por", defaultValue="", optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            "MODO", "Trocar", ["Só o trecho encontrado", "O rótulo inteiro"], defaultValue=0))
        self.addParameter(QgsProcessingParameterBoolean(
            "MAIUSCULAS", "Diferenciar maiúsculas e minúsculas", False))
        self.addParameter(QgsProcessingParameterBoolean("PALAVRA", "Só palavra inteira", False))
        self.addOutput(QgsProcessingOutputNumber("ROTULOS", "Rótulos alterados"))

    def processAlgorithm(self, parameters, context, feedback):
        if parameters.get("LAYOUT"):
            layouts = [self._layout(parameters, context)]
        else:
            layouts = [l for l in QgsProject.instance().layoutManager().layouts()
                       if isinstance(l, QgsPrintLayout)]
        procurar = self.parameterAsString(parameters, "PROCURAR", context)
        novo = self.parameterAsString(parameters, "SUBSTITUIR", context) or ""
        modo = [textos.TRECHO, textos.ROTULO][self.parameterAsEnum(parameters, "MODO", context)]
        try:
            oc = textos.localiza(layouts, procurar, novo, modo,
                                 self.parameterAsBool(parameters, "MAIUSCULAS", context),
                                 self.parameterAsBool(parameters, "PALAVRA", context))
        except ValueError as e:
            raise QgsProcessingException(str(e))
        feitas = textos.aplica(oc, feedback.pushWarning)
        for o in feitas:
            feedback.pushInfo(f"{o.layout.name()} / {o.nome_item}: {o.atual!r} → {o.novo!r}")
        feedback.pushInfo(f"{len(feitas)} rótulo(s) alterado(s) em {len(layouts)} layout(s).")
        return {"ROTULOS": len(feitas)}


class Provedor(QgsProcessingProvider):
    def id(self):
        return "layoutscaler"

    def name(self):
        return "Layout Scaler"

    def icon(self):
        return QIcon(ICONE)

    def loadAlgorithms(self):
        self.addAlgorithm(RedimensionarLayout())
        self.addAlgorithm(ExportarLayout())
        self.addAlgorithm(SubstituirTexto())
