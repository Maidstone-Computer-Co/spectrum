"""Registry for mapping adjustment types to control widgets."""

from typing import Type, Callable, Optional, Any, Dict

from spectrum.model.adjustments.base import Adjustment
from spectrum.model.adjustments.tilt import TiltAdjustment
from spectrum.model.adjustments.exposure import ExposureAdjustment
from spectrum.model.adjustments.contrast import ContrastAdjustment
from spectrum.model.adjustments.crop import CropAdjustment
from spectrum.ui.controls.tilt_ctrl import TiltControl
from spectrum.ui.controls.exposure_ctrl import ExposureControl
from spectrum.ui.controls.contrast_ctrl import ContrastControl
from spectrum.ui.controls.crop_ctrl import CropControl


# Map adjustment class to control widget class
CONTROL_WIDGETS: Dict[Type[Adjustment], Type] = {
    TiltAdjustment: TiltControl,
    ExposureAdjustment: ExposureControl,
    ContrastAdjustment: ContrastControl,
    CropAdjustment: CropControl,
}

# Map adjustment class to factory function
ADJUSTMENT_FACTORIES: Dict[str, Callable[[], Adjustment]] = {
    "Tilt": TiltAdjustment,
    "Exposure": ExposureAdjustment,
    "Contrast": ContrastAdjustment,
    "Crop": CropAdjustment,
}


def get_control_widget(
    adjustment: Adjustment,
    on_change: Optional[Callable[[str, Any], None]] = None,
) -> Optional[Any]:
    """
    Get control widget for an adjustment.

    Args:
        adjustment: Adjustment instance.
        on_change: Callback(param_name, value) when control changes.

    Returns:
        Control widget instance, or None if no widget for this type.
    """
    adj_class = type(adjustment)

    if adj_class not in CONTROL_WIDGETS:
        return None

    control_class = CONTROL_WIDGETS[adj_class]

    # Get initial value from adjustment params
    if isinstance(adjustment, TiltAdjustment):
        initial = adjustment.params.get("angle", 0.0)

        def on_tilt_change(value: float) -> None:
            if on_change:
                on_change("angle", value)

        return control_class(initial_value=initial, on_change=on_tilt_change)

    elif isinstance(adjustment, ExposureAdjustment):
        initial = adjustment.params.get("exposure", 0.0)

        def on_exp_change(value: float) -> None:
            if on_change:
                on_change("exposure", value)

        return control_class(initial_value=initial, on_change=on_exp_change)

    elif isinstance(adjustment, ContrastAdjustment):
        initial = adjustment.params.get("contrast", 0.0)

        def on_con_change(value: float) -> None:
            if on_change:
                on_change("contrast", value)

        return control_class(initial_value=initial, on_change=on_con_change)

    elif isinstance(adjustment, CropAdjustment):
        top = adjustment.params.get("top", 0.0)
        left = adjustment.params.get("left", 0.0)
        height = adjustment.params.get("height", 1.0)
        width = adjustment.params.get("width", 1.0)

        def on_crop_change(t: float, left_val: float, h: float, w: float) -> None:
            if on_change:
                on_change("crop", (t, left_val, h, w))

        control = control_class(on_change=on_crop_change)
        control.set_crop_rect(top, left, height, width)
        return control

    return None


def get_adjustment_names() -> list[str]:
    """Get list of available adjustment names for "Add Adjustment" dropdown."""
    return list(ADJUSTMENT_FACTORIES.keys())


def create_adjustment(name: str) -> Optional[Adjustment]:
    """Create new adjustment instance by name."""
    factory = ADJUSTMENT_FACTORIES.get(name)
    if factory:
        return factory()
    return None
