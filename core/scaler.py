# -*- coding: utf-8 -*-
"""
Redimensionamento proporcional de layouts de impressão entre tamanhos de papel.

Amplia/reduz todos os itens (posição, tamanho, fontes, legenda, barras de escala,
tabelas, molduras, grades, símbolos) e a simbologia das camadas dentro de cada
mapa (via estilos travados do item de mapa), sem mexer no layout de origem nem
nas camadas do projeto.
"""
import math
import re
from contextlib import suppress

from qgis.core import (
    QgsProject, QgsLayoutExporter, QgsLayoutItem, QgsLayoutItemPage,
    QgsLayoutItemLabel, QgsLayoutItemScaleBar, QgsLayoutItemLegend,
    QgsLayoutItemMap, QgsLayoutItemShape, QgsLayoutItemPolyline,
    QgsLayoutItemPolygon, QgsLayoutItemHtml, QgsLayoutItemAttributeTable,
    QgsLayoutItemGroup, QgsLayoutSize, QgsLayoutPoint, QgsLayoutMeasurement,
    QgsLegendStyle, QgsScaleBarSettings, QgsSymbolLayerUtils,
    QgsReadWriteContext, QgsMapLayerStyle, QgsRectangle, QgsVectorLayer,
    QgsUnitTypes, QgsLayoutMeasurementConverter, QgsLayoutNodesItem,
)
from qgis.PyQt.QtCore import Qt, QSizeF, QMarginsF, QPointF
from qgis.PyQt.QtGui import QPainter, QPdfWriter, QPageSize, QPageLayout, QPolygonF
from qgis.PyQt.QtXml import QDomDocument

from .papers import PAPEIS, identifica_papel, calcula_transformacao

CTX = QgsReadWriteContext()
UNIDADES_PAPEL = {"MM", "Point", "Pixel", "Inch", "Points", "Pixels", "Inches"}

ARREDONDAR_EXATA = "exata"
ARREDONDAR_PROXIMO = "proximo"
ARREDONDAR_CIMA = "cima"


# =============================================================== relatório
class Relatorio:
    """Junta mensagens por layout; opcionalmente repassa para um callback."""

    def __init__(self, callback=None):
        self.linhas = []
        self.callback = callback
        self.avisos = 0
        self.erros = 0

    def _add(self, nivel, msg):
        self.linhas.append((nivel, msg))
        if nivel == "aviso":
            self.avisos += 1
        elif nivel == "erro":
            self.erros += 1
        if self.callback:
            self.callback(nivel, msg)

    def titulo(self, msg):
        self._add("titulo", msg)

    def info(self, msg):
        self._add("info", msg)

    def aviso(self, msg):
        self._add("aviso", msg)

    def erro(self, msg):
        self._add("erro", msg)

    def texto(self):
        pref = {"titulo": "", "info": "   ", "aviso": "   ⚠ ", "erro": "   ✖ "}
        return "\n".join(pref[n] + m for n, m in self.linhas)


# =============================================================== opções
class Opcoes:
    def __init__(self, papel="A0", largura=None, altura=None,
                 arredondar=ARREDONDAR_PROXIMO, algarismos=2,
                 trocar_nome_papel=True, corrigir_escala_texto=True,
                 sobrescrever=True, ajustar_simbologia=True):
        self.papel = papel                    # nome em PAPEIS ou "Personalizado"
        self.largura = largura                # mm (Personalizado)
        self.altura = altura
        self.arredondar = arredondar
        self.algarismos = max(1, int(algarismos))
        self.trocar_nome_papel = trocar_nome_papel
        self.corrigir_escala_texto = corrigir_escala_texto
        self.sobrescrever = sobrescrever
        self.ajustar_simbologia = ajustar_simbologia

    def dimensoes(self):
        if self.papel in PAPEIS:
            return PAPEIS[self.papel]
        if not self.largura or not self.altura:
            raise ValueError("Informe largura e altura do papel personalizado.")
        return float(self.largura), float(self.altura)

    def rotulo_papel(self):
        if self.papel in PAPEIS:
            return self.papel
        return f"{self.largura:g}x{self.altura:g}mm"


# =============================================================== escala
def escala_redonda(s, modo=ARREDONDAR_PROXIMO, algarismos=2):
    if s <= 0:
        return s
    if modo == ARREDONDAR_EXATA:
        return int(round(s))
    passo = 10 ** (math.floor(math.log10(s)) - (algarismos - 1))
    passo = max(passo, 1)
    func = math.ceil if modo == ARREDONDAR_CIMA else round
    return int(func(s / passo) * passo)


def fmt_escala(v):
    return f"{int(round(v)):,}".replace(",", ".")


RE_ESCALA = re.compile(r"(?<!\d)1\s?:\s?(\d{1,3}(?:\.\d{3})+|\d{3,})")


def aplica_escala(mapa, nova_escala, centro=None):
    """Muda a escala do mapa mantendo o centro."""
    c = centro or mapa.extent().center()
    mapa.setScale(nova_escala)
    e = mapa.extent()
    mapa.setExtent(QgsRectangle(c.x() - e.width() / 2, c.y() - e.height() / 2,
                                c.x() + e.width() / 2, c.y() + e.height() / 2))


# ============================================ ampliação genérica via XML
_ESPECIAIS = {"xOffset": "offsetUnits", "yOffset": "offsetUnits"}


def _candidatos(k):
    base = re.sub(r"(X|Y|Dist)$", "", k)
    c = [k + "Unit", k + "Units", k + "_unit", base + "Unit", base + "Units", base + "_unit"]
    if k in _ESPECIAIS:
        c.insert(0, _ESPECIAIS[k])
    return c


class EscalaXml:
    """Multiplica por `fator` todo valor numérico cujo par de unidade seja de papel."""

    def __init__(self, fator):
        self.fator = fator

    def _num(self, v):
        sep = "," if "," in v else (";" if ";" in v else None)
        partes = v.split(sep) if sep else [v]
        out = []
        for p in partes:
            try:
                out.append(f"{float(p) * self.fator:.6g}")
            except ValueError:
                return None
        return sep.join(out) if sep else out[0]

    @staticmethod
    def _filhos(el):
        f = el.firstChildElement()
        while not f.isNull():
            yield f
            f = f.nextSiblingElement()

    def _elemento(self, el):
        """Percorre o DOM do QGIS (QDomElement) e amplia os valores em unidade de papel."""
        attrs = el.attributes()
        nomes = [attrs.item(i).toAttr().name() for i in range(attrs.count())]
        for k in nomes:
            for u in _candidatos(k):
                if u != k and el.hasAttribute(u) and el.attribute(u) in UNIDADES_PAPEL:
                    novo = self._num(el.attribute(k))
                    if novo is not None:
                        el.setAttribute(k, novo)
                    break
        filhos = list(self._filhos(el))
        for tag, kn, kv in (("Option", "name", "value"), ("prop", "k", "v")):
            mapa = {f.attribute(kn): f for f in filhos if f.tagName() == tag and f.hasAttribute(kn)}
            for k, f in mapa.items():
                for u in _candidatos(k):
                    if u != k and u in mapa and mapa[u].attribute(kv) in UNIDADES_PAPEL:
                        novo = self._num(f.attribute(kv))
                        if novo is not None:
                            f.setAttribute(kv, novo)
                        break
        for f in filhos:
            self._elemento(f)

    def texto(self, xml):
        """Estilo de camada (XML gerado pelo próprio QGIS) com a simbologia ampliada."""
        doc = QDomDocument()
        doc.setContent(xml)
        raiz = doc.documentElement()
        if raiz.isNull():
            raise ValueError("estilo sem XML válido")
        self._elemento(raiz)
        return doc.toString(-1)

    def _via_dom(self, escrever, ler):
        doc = QDomDocument()
        el = escrever(doc)
        doc.appendChild(el)
        self._elemento(el)
        return ler(el)

    def simbolo(self, sym):
        if sym is None:
            return None
        return self._via_dom(lambda d: QgsSymbolLayerUtils.saveSymbol("s", sym, d, CTX),
                             lambda e: QgsSymbolLayerUtils.loadSymbol(e, CTX))

    def formato_texto(self, fmt):
        novo = fmt.__class__(fmt)
        self._via_dom(lambda d: fmt.writeXml(d, CTX), lambda e: novo.readXml(e, CTX))
        return novo


# =============================================================== motor
class RedimensionadorLayout:

    def __init__(self, opcoes, relatorio=None):
        self.op = opcoes
        self.rel = relatorio or Relatorio()

    # ------------------------------------------------ utilidades
    def _mult(self, obj, getter, setter=None):
        setter = setter or "set" + getter[0].upper() + getter[1:]
        with suppress(Exception):  # item sem essa propriedade nesta versão do QGIS
            getattr(obj, setter)(getattr(obj, getter)() * self.fator)

    def _simbolo(self, obj, getter, setter=None):
        setter = setter or "set" + getter[0].upper() + getter[1:]
        try:
            s = getattr(obj, getter)()
            if s is not None:
                getattr(obj, setter)(self.xml.simbolo(s))
        except Exception as e:
            self.rel.aviso(f"{getter}: não ampliado ({e})")

    def _medida(self, m):
        return QgsLayoutMeasurement(m.length() * self.fator, m.units())

    def corrige_texto(self, txt):
        if self.op.corrigir_escala_texto:
            def _sub(m):
                num = float(m.group(1).replace(".", ""))
                return "1:" + fmt_escala(escala_redonda(num / self.fator, self.op.arredondar,
                                                        self.op.algarismos))
            txt = RE_ESCALA.sub(_sub, txt)
        if self.op.trocar_nome_papel and self.papel_origem and \
                self.papel_origem != self.op.rotulo_papel():
            txt = re.sub(r"\b%s\b" % re.escape(self.papel_origem), self.op.rotulo_papel(), txt)
        return txt

    def nome_destino(self, nome):
        dest = self.op.rotulo_papel()
        if self.papel_origem:
            padrao = r"(?<![A-Za-z0-9])%s(?![0-9])" % re.escape(self.papel_origem)
            if re.search(padrao, nome):
                return re.sub(padrao, dest, nome)
        return f"{nome}_{dest}"

    def _prepara(self, layout):
        pg = layout.pageCollection().page(0)
        tam = QgsLayoutMeasurementConverter().convert(pg.pageSize(), QgsUnitTypes.LayoutMillimeters)
        larg, alt = tam.width(), tam.height()
        self.papel_origem = identifica_papel(larg, alt)
        dl, da = self.op.dimensoes()
        (self.fator, self.dx_mm, self.dy_mm,
         self.alvo_larg, self.alvo_alt, mesma) = calcula_transformacao(larg, alt, dl, da)
        self.xml = EscalaXml(self.fator)
        mm2lu = layout.convertToLayoutUnits(QgsLayoutMeasurement(1, QgsUnitTypes.LayoutMillimeters))
        self.dx, self.dy = self.dx_mm * mm2lu, self.dy_mm * mm2lu
        self.rel.info(f"Papel: {self.papel_origem or f'{larg:.0f}x{alt:.0f} mm'} → "
                      f"{self.op.rotulo_papel()} ({self.alvo_larg:.0f} x {self.alvo_alt:.0f} mm), "
                      f"fator {self.fator:.3f}")
        if not mesma:
            self.rel.aviso("Proporção do papel diferente: o conteúdo foi centralizado e "
                           "sobram margens em um dos lados.")
        if layout.pageCollection().pageCount() > 1:
            self.rel.aviso("Layout com várias páginas: confira o espaçamento entre páginas.")

    def _nova_escala(self, mapa):
        return escala_redonda(mapa.scale() / self.fator, self.op.arredondar, self.op.algarismos)

    # ------------------------------------------------ estilos das camadas
    def _estilos_camadas(self, mapa, escala_antiga, escala_nova):
        proj = QgsProject.instance()
        if mapa.followVisibilityPreset():
            tema = mapa.followVisibilityPresetName()
            col = proj.mapThemeCollection()
            camadas = col.mapThemeVisibleLayers(tema)
            overrides = dict(col.mapThemeStyleOverrides(tema))
            mapa.setFollowVisibilityPreset(False)
            self.rel.info(f"{mapa.displayName()}: tema '{tema}' convertido em camadas/estilos travados")
        else:
            camadas = mapa.layers() if mapa.keepLayerSet() else proj.layerTreeRoot().checkedLayers()
            overrides = dict(mapa.layerStyleOverrides()) if mapa.keepLayerStyles() else {}

        novos = {}
        for lyr in camadas:
            if lyr is None:
                continue
            xml = overrides.get(lyr.id())
            if xml is None:
                st = QgsMapLayerStyle()
                st.readFromLayer(lyr)
                xml = st.xmlData()
            try:
                novos[lyr.id()] = self.xml.texto(xml)
            except Exception as e:
                novos[lyr.id()] = xml
                self.rel.aviso(f"Estilo de '{lyr.name()}' não ampliado ({e})")
            self._verifica_camada(lyr, mapa, escala_antiga, escala_nova)

        mapa.setKeepLayerSet(True)
        mapa.setLayers(camadas)
        mapa.setKeepLayerStyles(True)
        mapa.setLayerStyleOverrides(novos)

    def _verifica_camada(self, lyr, mapa, antiga, nova):
        if lyr.hasScaleBasedVisibility() and lyr.isInScaleRange(antiga) != lyr.isInScaleRange(nova):
            estado = "passa a aparecer" if lyr.isInScaleRange(nova) else "deixa de aparecer"
            self.rel.aviso(f"'{lyr.name()}' {estado} em {mapa.displayName()} "
                           f"(visibilidade por escala, 1:{fmt_escala(nova)})")
        if isinstance(lyr, QgsVectorLayer) and lyr.renderer() is not None:
            r = lyr.renderer()
            if r.type() == "RuleRenderer":
                self.rel.aviso(f"'{lyr.name()}' usa regras: confira regras com faixa de escala")
            if self._tem_expressao(r):
                self.rel.aviso(f"'{lyr.name()}' tem propriedades definidas por "
                               f"expressão na simbologia: não são ampliadas")

    @staticmethod
    def _tem_expressao(renderer):
        from qgis.core import QgsRenderContext
        with suppress(Exception):
            for sym in renderer.symbols(QgsRenderContext()):
                for sl in sym.symbolLayers():
                    if sl.dataDefinedProperties().hasActiveProperties():
                        return True
        return False

    # ------------------------------------------------ conteúdo dos itens
    def _conteudo(self, item):
        with suppress(Exception):
            item.setFrameStrokeWidth(self._medida(item.frameStrokeWidth()))

        if isinstance(item, QgsLayoutItemLabel):
            item.setTextFormat(self.xml.formato_texto(item.textFormat()))
            self._mult(item, "marginX")
            self._mult(item, "marginY")
            antes = item.text()
            depois = self.corrige_texto(antes)
            if depois != antes:
                item.setText(depois)
                self.rel.info(f"Texto ajustado em '{item.displayName()[:40]}'")
            if item.mode() == QgsLayoutItemLabel.Mode.ModeHtml:
                self.rel.aviso(f"Rótulo HTML '{item.displayName()[:40]}': tamanhos definidos no "
                               f"HTML/CSS não são ampliados")

        elif isinstance(item, QgsLayoutItemLegend):
            for s in (QgsLegendStyle.Style.Title, QgsLegendStyle.Style.Group, QgsLegendStyle.Style.Subgroup,
                      QgsLegendStyle.Style.Symbol, QgsLegendStyle.Style.SymbolLabel):
                st = item.style(s)
                st.setTextFormat(self.xml.formato_texto(st.textFormat()))
                for lado in (QgsLegendStyle.Side.Top, QgsLegendStyle.Side.Bottom,
                             QgsLegendStyle.Side.Left, QgsLegendStyle.Side.Right):
                    st.setMargin(lado, st.margin(lado) * self.fator)
                item.setStyle(s, st)
            for g in ("symbolWidth", "symbolHeight", "wmsLegendWidth", "wmsLegendHeight",
                      "boxSpace", "columnSpace", "maximumSymbolSize", "minimumSymbolSize",
                      "rasterStrokeWidth"):
                self._mult(item, g)
            item.adjustBoxSize()

        elif isinstance(item, QgsLayoutItemScaleBar):
            item.setTextFormat(self.xml.formato_texto(item.textFormat()))
            for g in ("height", "labelBarSpace", "boxContentSpace", "minimumBarWidth",
                      "maximumBarWidth", "subdivisionsHeight"):
                self._mult(item, g)
            for g in ("lineSymbol", "fillSymbol", "alternateFillSymbol",
                      "divisionLineSymbol", "subdivisionLineSymbol"):
                self._simbolo(item, g)
            item.setUnitsPerSegment(item.unitsPerSegment())
            with suppress(Exception):
                item.resizeToMinimumWidth()

        elif isinstance(item, QgsLayoutItemShape):
            self._simbolo(item, "symbol")
            with suppress(Exception):
                item.setCornerRadius(self._medida(item.cornerRadius()))

        elif isinstance(item, (QgsLayoutItemPolyline, QgsLayoutItemPolygon)):
            self._simbolo(item, "symbol")
            if isinstance(item, QgsLayoutItemPolyline):
                self._mult(item, "arrowHeadWidth")
                self._mult(item, "arrowHeadStrokeWidth")

        elif isinstance(item, QgsLayoutItemMap):
            with suppress(Exception):
                item.setLabelMargin(self._medida(item.labelMargin()))
            for g in item.grids().asList():
                g.setAnnotationTextFormat(self.xml.formato_texto(g.annotationTextFormat()))
                for a in ("annotationFrameDistance", "frameWidth", "frameMargin",
                          "crossLength", "framePenSize"):
                    self._mult(g, a)
                self._simbolo(g, "lineSymbol")
                self._simbolo(g, "markerSymbol")
            for ov in item.overviews().asList():
                self._simbolo(ov, "frameSymbol")

    def _multiframes(self, layout):
        for mf in layout.multiFrames():
            if isinstance(mf, QgsLayoutItemHtml):
                css = mf.userStylesheet() if mf.userStylesheetEnabled() else ""
                css = re.sub(r"\n?html \{ zoom: [\d.]+; \}", "", css)
                zoom = self.fator * self._zoom_html_atual(mf)
                mf.setUserStylesheet(css + f"\nhtml {{ zoom: {zoom:.4f}; }}")
                mf.setUserStylesheetEnabled(True)
                mf.loadHtml()
            elif isinstance(mf, QgsLayoutItemAttributeTable):
                mf.setHeaderTextFormat(self.xml.formato_texto(mf.headerTextFormat()))
                mf.setContentTextFormat(self.xml.formato_texto(mf.contentTextFormat()))
                self._mult(mf, "cellMargin")
                self._mult(mf, "gridStrokeWidth")

    @staticmethod
    def _zoom_html_atual(mf):
        if not mf.userStylesheetEnabled():
            return 1.0
        m = re.search(r"html \{ zoom: ([\d.]+); \}", mf.userStylesheet())
        return float(m.group(1)) if m else 1.0

    # ------------------------------------------------ geometria
    def _geometria(self, layout, itens):
        lu = layout.units()
        f = self.fator
        # desfaz os grupos, amplia cada item e refaz os grupos (internos primeiro)
        grupos = [(g, list(g.items())) for g in itens if isinstance(g, QgsLayoutItemGroup)]
        for g, _ in grupos:
            g.removeItems()
        for i in itens:
            if isinstance(i, QgsLayoutItemGroup):
                continue
            pagina = max(i.page(), 0)
            sz = layout.convertToLayoutUnits(i.sizeWithUnits())
            pp = layout.convertToLayoutUnits(i.pagePositionWithUnits())
            if isinstance(i, QgsLayoutNodesItem):
                # nós em coordenadas do item: ampliar os nós em vez de redimensionar
                nos = i.nodes()
                i.setNodes(QPolygonF([QPointF(p.x() * f, p.y() * f) for p in nos]))
            else:
                i.attemptResize(QgsLayoutSize(sz.width() * f, sz.height() * f, lu))
            i.attemptMove(QgsLayoutPoint(pp.x() * f + self.dx, pp.y() * f + self.dy, lu),
                          True, False, pagina)
        aninhados = lambda gr: sum(isinstance(x, QgsLayoutItemGroup) for x in gr[1])
        for g, filhos in sorted(grupos, key=aninhados):
            for x in filhos:
                g.addItem(x)

    # ------------------------------------------------ principal
    def redimensiona(self, original):
        """Cria no Gerenciador uma cópia redimensionada de `original`. Devolve o layout."""
        ger = QgsProject.instance().layoutManager()
        self.rel.titulo(f"[{original.name()}]")
        self._prepara(original)

        nome = self.nome_destino(original.name())
        existente = ger.layoutByName(nome)
        if existente is not None:
            if not self.op.sobrescrever:
                raise RuntimeError(f"já existe o layout '{nome}'")
            ger.removeLayout(existente)
        lay = ger.duplicateLayout(original, nome)
        if lay is None:
            raise RuntimeError("não foi possível duplicar o layout")

        lu = lay.units()
        mm2lu = lay.convertToLayoutUnits(QgsLayoutMeasurement(1, QgsUnitTypes.LayoutMillimeters))
        for pg in lay.pageCollection().pages():
            pg.setPageSize(QgsLayoutSize(self.alvo_larg * mm2lu, self.alvo_alt * mm2lu, lu))

        itens = [i for i in lay.items()
                 if isinstance(i, QgsLayoutItem) and not isinstance(i, QgsLayoutItemPage)]

        mapas = {}
        for i in itens:
            if isinstance(i, QgsLayoutItemMap):
                mapas[i] = (i.extent().center(), i.scale(), self._nova_escala(i))

        self._geometria(lay, itens)

        for m, (centro, antiga, nova) in mapas.items():
            if lay.atlas().enabled() and m.atlasDriven():
                self.rel.aviso(f"{m.displayName()} é controlado pelo atlas: ajuste a margem/escala "
                               f"do atlas se necessário")
            aplica_escala(m, nova, centro)
            if self.op.ajustar_simbologia:
                self._estilos_camadas(m, antiga, nova)
            self.rel.info(f"{m.displayName()}: 1:{fmt_escala(antiga)} → 1:{fmt_escala(nova)}")

        for i in itens:
            if isinstance(i, QgsLayoutItemGroup):
                continue
            try:
                self._conteudo(i)
            except Exception as e:
                self.rel.aviso(f"{i.displayName()}: {e}")
        self._multiframes(lay)
        lay.refresh()
        self.rel.info(f"Layout criado: {lay.name()}")
        return lay

    # ------------------------------------------------ PDF por ampliação da página
    def pdf_ampliado(self, original, caminho, dpi=600, preparar=True):
        """
        Renderiza a página do layout de origem diretamente no papel de destino.
        Tudo sai proporcional (inclusive simbologia), escalas numéricas e textos
        são corrigidos numa cópia em memória.
        """
        if preparar or not hasattr(self, "fator"):
            self._prepara(original)
        layout = original.clone()
        itens = list(layout.items())
        for i in itens:
            if isinstance(i, QgsLayoutItemMap):
                aplica_escala(i, self._nova_escala(i) * self.fator)
        for i in itens:
            if isinstance(i, QgsLayoutItemScaleBar) and i.style() == "Numeric" and i.isVisible():
                self._rotulo_escala_numerica(layout, i)
            elif isinstance(i, QgsLayoutItemLabel):
                t = self.corrige_texto(i.text())
                if t != i.text():
                    i.setText(t)
        layout.refresh()

        from .exporter import dpi_seguro
        dpi = dpi_seguro(float(dpi), max(self.alvo_larg, self.alvo_alt),
                         self.rel.aviso, original.name())
        writer = QPdfWriter(caminho)
        writer.setResolution(int(dpi))
        writer.setTitle(original.name())
        writer.setCreator("QGIS - Layout Scaler")
        painter = None
        exp = QgsLayoutExporter(layout)
        col = layout.pageCollection()
        for n in range(col.pageCount()):
            pl = QPageLayout(QPageSize(QSizeF(self.alvo_larg, self.alvo_alt),
                                       QPageSize.Unit.Millimeter, self.op.rotulo_papel(),
                                       QPageSize.SizeMatchPolicy.ExactMatch),
                             QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0))
            writer.setPageLayout(pl)
            if painter is None:
                painter = QPainter(writer)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            else:
                writer.newPage()
            exp.renderPage(painter, n)
        if painter is not None:
            painter.end()

    _ALINH = {
        QgsScaleBarSettings.AlignLeft: Qt.AlignmentFlag.AlignLeft,
        QgsScaleBarSettings.AlignMiddle: Qt.AlignmentFlag.AlignHCenter,
        QgsScaleBarSettings.AlignRight: Qt.AlignmentFlag.AlignRight,
    }

    def _rotulo_escala_numerica(self, layout, sb):
        mapa = sb.linkedMap()
        if mapa is None:
            return
        lab = QgsLayoutItemLabel(layout)
        lab.setText("1:" + fmt_escala(round(mapa.scale() / self.fator)))
        lab.setTextFormat(sb.textFormat())
        lab.setHAlign(self._ALINH.get(sb.alignment(), Qt.AlignmentFlag.AlignHCenter))
        lab.setVAlign(Qt.AlignmentFlag.AlignVCenter)
        lab.setMarginX(0)
        lab.setMarginY(0)
        lab.setFrameEnabled(sb.frameEnabled())
        lab.setFrameStrokeColor(sb.frameStrokeColor())
        lab.setFrameStrokeWidth(sb.frameStrokeWidth())
        lab.setBackgroundEnabled(sb.hasBackground())
        lab.setBackgroundColor(sb.backgroundColor())
        layout.addLayoutItem(lab)
        lab.setReferencePoint(sb.referencePoint())
        lab.attemptResize(sb.sizeWithUnits())
        lab.attemptMove(sb.pagePositionWithUnits(), True, False, max(sb.page(), 0))
        lab.setZValue(sb.zValue())
        sb.setVisibility(False)
