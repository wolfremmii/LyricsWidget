"""Registry of widget types. To add a new type, add its class here (see base.py)."""
from .battery_widget import BatteryWidget
from .now_playing import NowPlayingWidget

WIDGET_TYPES = {cls.TYPE: cls for cls in (NowPlayingWidget, BatteryWidget)}
