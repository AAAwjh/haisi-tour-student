"""任务三纯函数单测：Haversine 顺序、CSV 公式转义、设备号脱敏。"""

from __future__ import annotations

from app.csv_export import csv_safe
from app.utils import mask_device_id
from app.utils_geo import haversine_m


def test_haversine_distance_and_argument_order():
    same = haversine_m(24.95, 118.67, 24.95, 118.67)
    assert same < 1e-6

    latitude_step = haversine_m(0, 0, 0.001, 0)
    longitude_step = haversine_m(0, 0, 0, 0.001)
    assert 110 < latitude_step < 112
    assert 110 < longitude_step < 112


def test_csv_formula_prefix_and_device_mask():
    assert csv_safe("=1+1") == "'=1+1"
    assert csv_safe("+2") == "'+2"
    assert csv_safe("-2") == "'-2"
    assert csv_safe("@SUM(1)") == "'@SUM(1)"
    assert csv_safe("洛阳桥") == "洛阳桥"
    assert mask_device_id("3f2a1b2c-3d4e-4f5a-8b6c-7d8e9f009c1b") == "3f2a****9c1b"
