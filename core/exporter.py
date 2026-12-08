# -*- coding: utf-8 -*-
"""Exportação em lote de layouts do Gerenciador para PDF/PNG."""
import os
import re
from contextlib import suppress

from qgis.core import QgsLayoutExporter, QgsUnitTypes, QgsLayoutMeasurementConverter
from qgis.PyQt.QtCore import QSizeF, QMarginsF
from qgis.PyQt.QtGui import QPainter, QPdfWriter, QPageSize, QPageLayout

_ERROS = {
    QgsLayoutExporter.ExportResult.Canceled: "cancelado",
    QgsLayoutExporter.ExportResult.MemoryError: "memória insuficiente",
    QgsLayoutExporter.ExportResult.FileError: "não foi possível gravar o arquivo (está aberto em outro programa?)",
    QgsLayoutExporter.ExportResult.PrintError: "erro de impressão",
    QgsLayoutExporter.ExportResult.SvgLayerError: "erro em camada SVG",
    QgsLayoutExporter.ExportResult.IteratorError: "erro no atlas",
}


def nome_arquivo(nome):
    return re.sub(r'[\\/:*?"<>|]+', "_", nome).strip() or "layout"


def _bool(v, padrao=False):
    if v is None:
        return padrao
    return str(v).lower() in ("true", "1", "yes")


def _dpi_layout(layout):
    try:
        return float(layout.renderContext().dpi())
    except Exception:
        return 300.0


# O Qt não cria imagens com lado maior que 32767 px. Quando o QGIS rasteriza a
# página (ou um item grande) acima disso, o que passa do limite sai em branco —
# o PDF/PNG fica "cortado". Margem de segurança abaixo do limite.
LIMITE_PX = 32000


def _maior_lado_mm(layout):
    conv = QgsLayoutMeasurementConverter()
    maior = 0.0
    col = layout.pageCollection()
    for n in range(col.pageCount()):
        tam = conv.convert(col.page(n).pageSize(), QgsUnitTypes.LayoutMillimeters)
        maior = max(maior, tam.width(), tam.height())
    return maior


def dpi_seguro(dpi, maior_lado_mm, aviso=None, nome=""):
    """Limita o dpi para a página caber em LIMITE_PX pixels no maior lado."""
    if not maior_lado_mm:
        return dpi
    teto = int(LIMITE_PX * 25.4 / maior_lado_mm)
    if dpi > teto:
        if aviso:
            aviso(f"{nome + ': ' if nome else ''}{dpi:.0f} dpi passaria de {LIMITE_PX} px "
                  f"no lado de {maior_lado_mm:.0f} mm (o PDF sairia cortado); usando {teto} dpi.")
        return float(teto)
    return dpi


def _checa(res, err=""):
    if isinstance(res, tuple):
        res, err = res[0], res[1]
    if res != QgsLayoutExporter.ExportResult.Success:
        raise RuntimeError(err or _ERROS.get(res, f"código {res}"))


def config_pdf(layout, dpi=None, aviso=None):
    st = QgsLayoutExporter.PdfExportSettings()
    st.dpi = dpi_seguro(float(dpi) if dpi else _dpi_layout(layout),
                        _maior_lado_mm(layout), aviso, layout.name())
    st.rasterizeWholeImage = _bool(layout.customProperty("rasterize"))
    st.forceVectorOutput = _bool(layout.customProperty("forceVector"))
    st.appendGeoreference = _bool(layout.customProperty("pdfAppendGeoreference"), True)
    st.exportMetadata = _bool(layout.customProperty("pdfIncludeMetadata"), True)
    return st


def config_png(layout, dpi=None, recortar=False, aviso=None):
    st = QgsLayoutExporter.ImageExportSettings()
    st.dpi = dpi_seguro(float(dpi) if dpi else _dpi_layout(layout),
                        _maior_lado_mm(layout), aviso, layout.name())
    st.cropToContents = bool(recortar)
    st.generateWorldFile = _bool(layout.customProperty("exportWorldFile"))
    return st


def exporta_layout(layout, pasta, pdf=True, png=False, dpi=None, recortar_png=False,
                   sobrescrever=True, aviso=None):
    """
    Exporta um layout. Atlas ativo: PDF único com todas as feições e um PNG por feição.
    Devolve a lista de arquivos gerados.
    """
    os.makedirs(pasta, exist_ok=True)
    base = os.path.join(pasta, nome_arquivo(layout.name()))
    gerados = []
    atlas = layout.atlas()
    usa_atlas = atlas.enabled() and atlas.coverageLayer() is not None

    if pdf:
        caminho = base + ".pdf"
        if not sobrescrever and os.path.exists(caminho):
            raise RuntimeError(f"já existe {caminho}")
        st = config_pdf(layout, dpi, aviso)
        if usa_atlas:
            _checa(QgsLayoutExporter.exportToPdf(atlas, caminho, st))
        else:
            _checa(QgsLayoutExporter(layout).exportToPdf(caminho, st))
        gerados.append(caminho)

    if png:
        st = config_png(layout, dpi, recortar_png, aviso)
        if usa_atlas:
            _checa(QgsLayoutExporter.exportToImage(atlas, base, "png", st))
            gerados.append(base + "_*.png")
        else:
            caminho = base + ".png"
            if not sobrescrever and os.path.exists(caminho):
                raise RuntimeError(f"já existe {caminho}")
            _checa(QgsLayoutExporter(layout).exportToImage(caminho, st))
            gerados.append(caminho)
            n = layout.pageCollection().pageCount()
            for p in range(2, n + 1):
                gerados.append(f"{base}_{p}.png")
    return gerados


def _excluida(pagina):
    """Página marcada para não exportar (propriedade que não existe em QGIS antigos)."""
    with suppress(Exception):
        return bool(pagina.excludeFromExports())
    return False


def exporta_pdf_unico(layouts, caminho, dpi=300, progresso=None, aviso=None):
    """
    Junta vários layouts em um único PDF (uma página por página de layout),
    cada página no tamanho do seu layout. Atlas não é percorrido.
    """
    pasta = os.path.dirname(caminho)
    if pasta:
        os.makedirs(pasta, exist_ok=True)
    maior = max((_maior_lado_mm(l) for l in layouts), default=0)
    dpi = int(dpi_seguro(float(dpi), maior, aviso, os.path.basename(caminho)))
    writer = QPdfWriter(caminho)
    writer.setResolution(int(dpi))
    writer.setCreator("QGIS - Layout Scaler")
    painter = None
    total = 0
    for k, lay in enumerate(layouts):
        exp = QgsLayoutExporter(lay)
        col = lay.pageCollection()
        old_dpi = lay.renderContext().dpi()
        lay.renderContext().setDpi(dpi)
        try:
            for n in range(col.pageCount()):
                pg = col.page(n)
                if _excluida(pg):
                    continue
                tam = QgsLayoutMeasurementConverter().convert(pg.pageSize(),
                                                              QgsUnitTypes.LayoutMillimeters)
                pl = QPageLayout(QPageSize(QSizeF(tam.width(), tam.height()),
                                           QPageSize.Unit.Millimeter, "", QPageSize.SizeMatchPolicy.ExactMatch),
                                 QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0))
                writer.setPageLayout(pl)
                if painter is None:
                    painter = QPainter(writer)
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                else:
                    writer.newPage()
                exp.renderPage(painter, n)
                total += 1
        finally:
            lay.renderContext().setDpi(old_dpi)
        if progresso:
            progresso(k + 1)
    if painter is not None:
        painter.end()
    return total
