# -*- coding: utf-8 -*-
"""Temas claro/escuro da janela (folha de estilo Qt)."""
import os

from qgis.PyQt.QtWidgets import QApplication

_RECURSOS = os.path.join(os.path.dirname(__file__), "recursos").replace("\\", "/")

CLARO = {
    "fundo": "#f3f5f8", "cartao": "#ffffff", "borda": "#d5dbe3", "borda_forte": "#b9c2ce",
    "texto": "#1f2328", "texto_suave": "#5b6472", "titulo": "#1a5fb4",
    "campo": "#ffffff", "campo_hover": "#f7f9fc", "desab": "#eef1f5", "texto_desab": "#9aa3ae",
    "botao": "#eef1f5", "botao_hover": "#e2e7ee", "botao_press": "#d5dce6",
    "acento": "#1a73e8", "acento_hover": "#1765cc", "acento_press": "#1557b0",
    "selecao": "#d6e6fc", "selecao_texto": "#0b3d91",
    "banner_fundo": "#e8f5e9", "banner_borda": "#9fd4a3", "banner_texto": "#1e6b2a",
    "log": "#fbfcfd",
    "rel_titulo": "#1f2328", "rel_info": "#3c4450", "rel_aviso": "#a35f00", "rel_erro": "#c62828",
    "seta": "seta_clara.svg",
}

ESCURO = {
    "fundo": "#1e1f22", "cartao": "#2a2c31", "borda": "#3b3e45", "borda_forte": "#4b4f58",
    "texto": "#e3e5e8", "texto_suave": "#a4a9b2", "titulo": "#6ea8fe",
    "campo": "#1f2125", "campo_hover": "#25272c", "desab": "#26282c", "texto_desab": "#6b7079",
    "botao": "#34373d", "botao_hover": "#3d4047", "botao_press": "#464a52",
    "acento": "#1a73e8", "acento_hover": "#2b7fef", "acento_press": "#1765cc",
    "selecao": "#1d3a66", "selecao_texto": "#e3eeff",
    "banner_fundo": "#183222", "banner_borda": "#2f6b3e", "banner_texto": "#8fdc9b",
    "log": "#1a1b1e",
    "rel_titulo": "#e3e5e8", "rel_info": "#c2c6cd", "rel_aviso": "#f0b44c", "rel_erro": "#ff7a7a",
    "seta": "seta_escura.svg",
}

TEMAS = {"claro": CLARO, "escuro": ESCURO}


def tema_padrao():
    """Segue o QGIS: fundo escuro na interface → tema escuro."""
    try:
        return "escuro" if QApplication.palette().window().color().lightness() < 128 else "claro"
    except Exception:
        return "claro"


def folha(nome):
    c = dict(TEMAS.get(nome, CLARO))
    c["rec"] = _RECURSOS
    return _QSS % c


_QSS = """
QDialog { background: %(fundo)s; color: %(texto)s; }
QWidget { color: %(texto)s; font-size: 9pt; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }
QLabel { background: transparent; }
QToolTip { background: %(cartao)s; color: %(texto)s; border: 1px solid %(borda)s;
           padding: 4px 6px; border-radius: 4px; }

/* ---------- barra do topo */
QFrame#topo { background: %(cartao)s; border: 1px solid %(borda)s; border-radius: 8px; }
QLabel#appTitulo { font-size: 12pt; font-weight: bold; color: %(texto)s; }
QLabel#appSub { color: %(texto_suave)s; }

/* ---------- cartões (QGroupBox) */
QGroupBox { background: %(cartao)s; border: 1px solid %(borda)s; border-radius: 8px;
            margin-top: 0px; padding: 28px 10px 10px 10px; font-weight: bold; }
QGroupBox * { font-weight: normal; }
QGroupBox::title { subcontrol-origin: padding; subcontrol-position: top left;
                   left: 12px; top: 8px; color: %(titulo)s; background: transparent; }

QLabel#secao { color: %(texto_suave)s; font-weight: bold; }

/* ---------- abas */
QTabWidget::pane { border: none; background: transparent; top: -1px; }
QTabBar { qproperty-drawBase: 0; font-weight: bold; }
QTabBar::tab { background: transparent; color: %(texto_suave)s; border: 1px solid transparent;
               border-bottom: 2px solid transparent; padding: 7px 18px; margin-right: 4px; }
QTabBar::tab:hover { color: %(texto)s; background: %(botao)s; border-radius: 6px; }
QTabBar::tab:selected { color: %(acento)s; border-bottom: 2px solid %(acento)s; }

/* ---------- campos */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background: %(campo)s; border: 1px solid %(borda)s; border-radius: 6px;
    padding: 4px 8px; min-height: 18px; selection-background-color: %(acento)s;
    selection-color: #ffffff; }
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover {
    border-color: %(borda_forte)s; background: %(campo_hover)s; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border-color: %(acento)s; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {
    background: %(desab)s; color: %(texto_desab)s; }

QComboBox { padding-right: 26px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right;
                       width: 24px; border: none; }
QComboBox::down-arrow { image: url(%(rec)s/%(seta)s); width: 10px; height: 10px; }
QComboBox QAbstractItemView { background: %(cartao)s; border: 1px solid %(borda)s;
                              selection-background-color: %(selecao)s;
                              selection-color: %(selecao_texto)s; outline: 0; padding: 2px; }

QSpinBox, QDoubleSpinBox { padding-right: 22px; }
QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border; width: 20px; border: none; background: transparent; }
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-position: top right; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-position: bottom right; }
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover { background: %(botao_hover)s; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url(%(rec)s/cima_%(seta)s); width: 8px; height: 8px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url(%(rec)s/%(seta)s); width: 8px; height: 8px; }

/* ---------- caixas de seleção */
QCheckBox { spacing: 8px; background: transparent; padding: 2px 0; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid %(borda_forte)s;
                       border-radius: 4px; background: %(campo)s; }
QCheckBox::indicator:hover { border-color: %(acento)s; }
QCheckBox::indicator:checked { background: %(acento)s; border-color: %(acento)s;
                               image: url(%(rec)s/check.svg); }
QCheckBox:disabled { color: %(texto_desab)s; }
QCheckBox::indicator:disabled { background: %(desab)s; border-color: %(borda)s; }

/* ---------- listas */
QListWidget { background: %(campo)s; border: 1px solid %(borda)s; border-radius: 8px;
              padding: 4px; outline: 0; }
QListWidget::item { padding: 5px 6px; border-radius: 5px; }
QListWidget::item:hover { background: %(campo_hover)s; }
QListWidget::item:selected { background: %(selecao)s; color: %(selecao_texto)s; }
QListWidget::indicator { width: 15px; height: 15px; border: 1px solid %(borda_forte)s;
                         border-radius: 4px; background: %(campo)s; }
QListWidget::indicator:checked { background: %(acento)s; border-color: %(acento)s;
                                 image: url(%(rec)s/check.svg); }

QTableWidget { background: %(campo)s; border: 1px solid %(borda)s; border-radius: 8px;
               gridline-color: %(borda)s; outline: 0; }
QTableWidget::item { padding: 4px 6px; border: none; }
QTableWidget::indicator { width: 15px; height: 15px; border: 1px solid %(borda_forte)s;
                          border-radius: 4px; background: %(campo)s; }
QTableWidget::indicator:checked { background: %(acento)s; border-color: %(acento)s;
                                  image: url(%(rec)s/check.svg); }
QHeaderView { background: transparent; }
QHeaderView::section { background: %(botao)s; color: %(texto_suave)s; border: none;
                       border-bottom: 1px solid %(borda)s; padding: 6px 8px; font-weight: bold; }
QTableCornerButton::section { background: %(botao)s; border: none; }

QTextEdit { background: %(log)s; border: 1px solid %(borda)s; border-radius: 8px; padding: 4px; }

/* ---------- botões */
QPushButton, QToolButton { background: %(botao)s; border: 1px solid %(borda)s; border-radius: 6px;
                           padding: 5px 14px; font-weight: bold; min-height: 18px; }
QPushButton:hover, QToolButton:hover { background: %(botao_hover)s; border-color: %(borda_forte)s; }
QPushButton:pressed, QToolButton:pressed { background: %(botao_press)s; }
QPushButton:disabled, QToolButton:disabled { color: %(texto_desab)s; background: %(desab)s; }
QPushButton#primario { background: %(acento)s; color: #ffffff; border: none; border-radius: 8px;
                       font-size: 10pt; padding: 9px 18px; }
QPushButton#primario:hover { background: %(acento_hover)s; }
QPushButton#primario:pressed { background: %(acento_press)s; }
QPushButton#tema { padding: 5px 12px; }

/* ---------- faixa verde da prévia */
QLabel#banner { background: %(banner_fundo)s; border: 1px solid %(banner_borda)s;
                color: %(banner_texto)s; border-radius: 6px; padding: 8px 10px; font-weight: bold; }

/* ---------- barras de rolagem e divisória */
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: %(borda_forte)s; border-radius: 4px; min-height: 24px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: %(borda_forte)s; border-radius: 4px; min-width: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QSplitter::handle { background: transparent; height: 8px; }

QProgressBar { background: %(campo)s; border: 1px solid %(borda)s; border-radius: 6px;
               text-align: center; min-height: 16px; }
QProgressBar::chunk { background: %(acento)s; border-radius: 5px; }
"""
