"""The detail thresholds the area map measures the areas against."""

import dataclasses

import pytest

from app.modules.conversion.helpers.area_thresholds import (
    DEFAULT_AREA_THRESHOLDS,
    AreaThresholds,
)


def test_the_minimum_width_is_the_hypothesis_of_the_brief():
    assert DEFAULT_AREA_THRESHOLDS.min_width_mm == 0.8


def test_the_minimum_area_is_the_hypothesis_of_the_brief():
    assert DEFAULT_AREA_THRESHOLDS.min_area_mm2 == 3.0


def test_the_default_instance_carries_the_declared_thresholds():
    assert DEFAULT_AREA_THRESHOLDS == AreaThresholds(min_width_mm=0.8, min_area_mm2=3.0)


def test_the_thresholds_cannot_be_changed_after_they_are_built():
    with pytest.raises(dataclasses.FrozenInstanceError):
        DEFAULT_AREA_THRESHOLDS.min_width_mm = 1.0


def test_the_thresholds_can_be_replaced_by_another_calibration():
    calibrated = AreaThresholds(min_width_mm=1.2, min_area_mm2=5.0)

    assert calibrated.min_width_mm == 1.2
    assert calibrated.min_area_mm2 == 5.0
