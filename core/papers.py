# -*- coding: utf-8 -*-
"""Tamanhos de papel e cálculo do fator de escala entre eles."""

# (largura, altura) em mm, retrato
PAPEIS = {
    "A0": (841.0, 1189.0),
    "A1": (594.0, 841.0),
    "A2": (420.0, 594.0),
    "A3": (297.0, 420.0),
    "A4": (210.0, 297.0),
    "A5": (148.0, 210.0),
    "Carta": (215.9, 279.4),
    "Ofício": (215.9, 355.6),
    "Tabloide": (279.4, 431.8),
}

TOLERANCIA_MM = 1.0


def identifica_papel(larg, alt):
    """Nome do papel que corresponde a (larg, alt) em mm, em qualquer orientação."""
    a, b = sorted((larg, alt))
    for nome, (w, h) in PAPEIS.items():
        if abs(a - w) <= TOLERANCIA_MM and abs(b - h) <= TOLERANCIA_MM:
            return nome
    return None


def orienta(larg, alt, ref_larg, ref_alt):
    """Coloca (larg, alt) na mesma orientação de (ref_larg, ref_alt)."""
    menor, maior = sorted((larg, alt))
    if ref_larg >= ref_alt:
        return maior, menor
    return menor, maior


def calcula_transformacao(orig_larg, orig_alt, dest_larg, dest_alt):
    """
    Devolve (fator, dx, dy, alvo_larg, alvo_alt, mesma_proporcao).
    O destino é girado para a orientação da origem. Se a proporção for diferente,
    usa o maior fator que cabe e centraliza (dx, dy em mm).
    """
    tw, th = orienta(dest_larg, dest_alt, orig_larg, orig_alt)
    fx, fy = tw / orig_larg, th / orig_alt
    fator = min(fx, fy)
    dx = (tw - orig_larg * fator) / 2.0
    dy = (th - orig_alt * fator) / 2.0
    mesma = abs(fx - fy) / max(fx, fy) < 0.01
    if mesma:
        dx = dy = 0.0
    return fator, dx, dy, tw, th, mesma
