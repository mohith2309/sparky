"""Clearance between posed CAD solids, with a labelled mesh-box fallback."""
import math
from .project import ProjectError


def clearance(first, second, *, first_shape=None, second_shape=None):
    """Measure bounds and, when supplied, already-posed CadQuery Shapes.

    The two bounds arguments and original return keys remain supported. Gaps,
    delta and centerDistance always describe mesh bounding boxes; distance is
    the kernel clearance when both shapes are supplied, otherwise boxDistance.
    Overlapping solids (including containment) have zero clearance. Contact is
    classified within the CAD kernel's tolerance, not the display precision.
    Kernel failures are errors, never silently reported as exact measurements.
    """
    gaps = [max(0.0, a - d, c - b) for (a, b), (c, d) in zip(first, second)]
    delta = [(c + d - a - b) / 2 for (a, b), (c, d) in zip(first, second)]
    result = {'gaps': gaps, 'distance': math.hypot(*gaps),
              'delta': delta, 'centerDistance': math.hypot(*delta),
              'boxDistance': math.hypot(*gaps),
              'method': 'bounding-box', 'status': 'unknown'}
    if first_shape is None and second_shape is None:
        return result
    if first_shape is None or second_shape is None:
        raise ProjectError('Exact clearance requires both posed CAD shapes.')

    try:
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        from OCP.Precision import Precision

        measure = BRepExtrema_DistShapeShape(first_shape.wrapped, second_shape.wrapped)
        if not measure.IsDone():
            raise ProjectError('The CAD kernel could not determine part clearance.')
        distance = measure.Value()
        if not math.isfinite(distance) or distance < 0:
            raise ProjectError('The CAD kernel returned an invalid clearance.')
        status = 'separated'
        if distance <= Precision.Confusion_s():
            # Extrema alone cannot distinguish boundary contact from overlap.
            common = first_shape.intersect(second_shape)
            if not common.isValid():
                raise ProjectError('The CAD kernel could not classify part contact.')
            status = 'intersecting' if any(s.Volume() > 0 for s in common.Solids()) else 'touching'
            distance = 0.0
        result.update(distance=distance, method='kernel', status=status)
        return result
    except ProjectError:
        raise
    except Exception as exc:
        raise ProjectError(f'Cannot measure exact part clearance: {str(exc)[:180]}') from exc
