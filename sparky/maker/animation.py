"""Portable, deterministic keyframe mechanism animation (docs/4.0/SHARED-FORMAT-ADDITIONS.md).

Animation is authored motion, separate from physics or controller evidence.
The shared extension shape matches the web client exactly.
"""
import math
from .geometry import Mesh
from .project import ProjectError


def validate_animation(project):
    animation = project.get('extensions', {}).get('animation')
    if animation is None:
        return None
    if not isinstance(animation, dict):
        raise ProjectError('Animation must be an object.')
    joint = next((j for j in project['robot']['joints'] if j['id'] == animation.get('jointId') and j['type'] == 'hinge'), None)
    if not joint:
        raise ProjectError('Animation must reference an existing hinge.')
    for key, low, high in [('duration', .1, 30), ('start', -360, 360), ('end', -360, 360)]:
        value = animation.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise ProjectError(f'Animation {key} must be a finite number from {low} to {high}.')
    if animation.get('easing', 'linear') not in ('linear', 'smooth'):
        raise ProjectError('Animation easing must be linear or smooth.')
    tracks = animation.get('tracks')
    if tracks is None:
        return animation
    if not isinstance(tracks, list) or not 1 <= len(tracks) <= 6:
        raise ProjectError('An animation has 1 to 6 hinge tracks.')
    hinges, seen = {j['id'] for j in project['robot']['joints'] if j['type'] == 'hinge'}, set()
    for track in tracks:
        if not isinstance(track, dict) or track.get('jointId') not in hinges or track['jointId'] in seen:
            raise ProjectError('Each animation track needs a different existing hinge.')
        seen.add(track['jointId'])
        keys = track.get('keyframes')
        if not isinstance(keys, list) or not 2 <= len(keys) <= 16:
            raise ProjectError('Each animation track has 2 to 16 keyframes.')
        previous = None
        for key in keys:
            time, angle = (key.get('time'), key.get('angle')) if isinstance(key, dict) else (None, None)
            if (type(time) not in (int, float) or not math.isfinite(time) or not 0 <= time <= animation['duration'] + 1e-9
                    or type(angle) not in (int, float) or not math.isfinite(angle) or not -360 <= angle <= 360):
                raise ProjectError('Keyframes need a time within the animation and an angle from -360 to 360.')
            if previous is not None and not time > previous:
                raise ProjectError('Keyframe times must keep increasing.')
            previous = time
        if keys[0]['time'] != 0 or abs(keys[-1]['time'] - animation['duration']) > 1e-9:
            raise ProjectError('Each track starts at 0 seconds and ends at the animation length.')
    first = tracks[0]['keyframes']
    if (animation['jointId'], animation['start'], animation['end']) != (tracks[0]['jointId'], first[0]['angle'], first[-1]['angle']):
        raise ProjectError('The animation summary must match its first track.')
    return animation


def tracks_of(animation):
    """The animation's tracks; a legacy animation is one two-keyframe track."""
    return animation.get('tracks') or [{'jointId': animation['jointId'], 'keyframes': [
        {'time': 0, 'angle': animation['start']}, {'time': animation['duration'], 'angle': animation['end']}]}]


def remove_joint(project, joint_id):
    """Keep the animation valid when a hinge goes away (same rule as the web studio):
    losing the first hinge drops the animation; losing another hinge drops its track."""
    animation = project.get('extensions', {}).get('animation')
    if not animation:
        return
    if animation.get('jointId') == joint_id:
        project['extensions'].pop('animation')
    elif animation.get('tracks'):
        animation['tracks'] = [t for t in animation['tracks'] if t.get('jointId') != joint_id]


def angles_at(animation, fraction):
    """Hinge angles (degrees, before joint limits) at a fraction of the animation."""
    t = max(0, min(1, fraction)) * animation['duration']
    angles = {}
    for track in tracks_of(animation):
        keys = track['keyframes']
        k = next((i for i in range(len(keys) - 1) if t <= keys[i + 1]['time']), len(keys) - 2)
        a, b = keys[k], keys[k + 1]
        u = max(0, min(1, (t - a['time']) / (b['time'] - a['time'])))
        if animation.get('easing') == 'smooth':
            u = u * u * (3 - 2 * u)
        angles[track['jointId']] = a['angle'] + (b['angle'] - a['angle']) * u
    return angles


def pose(project, meshes, fraction):
    animation = validate_animation(project)
    if animation is None:
        raise ProjectError('Save animation keyframes for a hinge first.')
    joints = {j['childId']: j for j in project['robot']['joints']}
    angles = angles_at(animation, fraction)

    def transform(point, part):
        joint = joints.get(part)
        if joint is None:
            return point
        if joint['type'] == 'hinge':
            low, high = joint.get('limits', [-180,180])
            rotation = math.radians(max(low, min(high, angles.get(joint['id'], 0))))
            origin = joint.get('origin', [0,0,0])
            axis = joint.get('axis', [0,0,1])
            length = math.sqrt(sum(x*x for x in axis))
            a = [x/length for x in axis]
            v = [point[i]-origin[i] for i in range(3)]
            dot = sum(a[i]*v[i] for i in range(3))
            cross = [a[1]*v[2]-a[2]*v[1], a[2]*v[0]-a[0]*v[2], a[0]*v[1]-a[1]*v[0]]
            point = tuple(origin[i]+v[i]*math.cos(rotation)+cross[i]*math.sin(rotation)+a[i]*dot*(1-math.cos(rotation)) for i in range(3))
        return transform(point, joint['parentId'])

    return [Mesh([transform(v,m.solid_id) for v in m.vertices], m.triangles, m.color, m.solid_id) for m in meshes]
