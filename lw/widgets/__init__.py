"""Реестр типов виджетов. Новый тип — добавить класс сюда (см. base.py)."""
from .battery_widget import BatteryWidget
from .now_playing import NowPlayingWidget

WIDGET_TYPES = {cls.TYPE: cls for cls in (NowPlayingWidget, BatteryWidget)}
