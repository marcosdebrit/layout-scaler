# -*- coding: utf-8 -*-
"""Procurar e substituir texto nos rótulos dos layouts."""
import re

from qgis.core import QgsLayoutItemLabel

TRECHO = "trecho"   # troca só o trecho encontrado
ROTULO = "rotulo"   # troca o rótulo inteiro pelo novo valor


class Ocorrencia:
    """Um rótulo que contém o texto procurado e como ele vai ficar."""

    def __init__(self, layout, item, atual, novo, achados):
        self.layout = layout
        self.uuid = item.uuid()
        self.nome_item = nome_rotulo(item)
        self.atual = atual
        self.novo = novo
        self.achados = achados

    def item(self):
        return self.layout.itemByUuid(self.uuid)


def nome_rotulo(item):
    """Id do rótulo; sem id, o começo do texto (como no painel Itens)."""
    if item.id():
        return item.id()
    t = " ".join(item.text().split())
    return (t[:28] + "…") if len(t) > 28 else (t or "(rótulo vazio)")


def padrao(procurar, maiusculas=False, palavra=False):
    if not procurar:
        raise ValueError("Informe o texto a procurar.")
    p = re.escape(procurar)
    if palavra:
        p = rf"(?<!\w){p}(?!\w)"
    return re.compile(p, 0 if maiusculas else re.IGNORECASE)


def localiza(layouts, procurar, novo, modo=TRECHO, maiusculas=False, palavra=False):
    """Devolve as ocorrências (sem alterar nada)."""
    pad = padrao(procurar, maiusculas, palavra)
    saida = []
    for lay in layouts:
        rotulos = [i for i in lay.items() if isinstance(i, QgsLayoutItemLabel)]
        rotulos.sort(key=lambda i: (i.pagePos().y(), i.pagePos().x()))
        for item in rotulos:
            atual = item.text()
            achados = len(pad.findall(atual))
            if not achados:
                continue
            if modo == ROTULO:
                resultado = novo
            else:
                # função no lugar da string: "\1" ou "\n" no novo valor entram literais
                resultado = pad.sub(lambda m: novo, atual)
            if resultado != atual:
                saida.append(Ocorrencia(lay, item, atual, resultado, achados))
    return saida


def aplica(ocorrencias, aviso=None):
    """Grava as trocas e devolve as que foram feitas. Cada uma entra no desfazer (Ctrl+Z)."""
    feitas = []
    for o in ocorrencias:
        item = o.item()
        if item is None:
            if aviso:
                aviso(f"{o.layout.name()} / {o.nome_item}: rótulo não existe mais, ignorado.")
            continue
        if item.text() != o.atual:
            if aviso:
                aviso(f"{o.layout.name()} / {o.nome_item}: texto mudou depois da busca, ignorado.")
            continue
        pilha = o.layout.undoStack()
        pilha.beginCommand(item, "Substituir texto")
        item.setText(o.novo)
        pilha.endCommand()
        item.refresh()
        feitas.append(o)
    return feitas
