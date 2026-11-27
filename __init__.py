# -*- coding: utf-8 -*-


def classFactory(iface):
    from .plugin import LayoutScalerPlugin
    return LayoutScalerPlugin(iface)
