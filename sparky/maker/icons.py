"""Maker line icons, in the same 24×24 round-stroke style as the IDE set."""
from ..ide import icons as base

base.ICONS.update({
    # the path
    'stage_plan': '<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5l-2 5-5 2 2-5z"/>',
    'stage_design': '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
    'stage_wire': '<path d="M8 3v5M16 3v5"/><path d="M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v4"/>',
    'stage_code': '<path d="M8 7l-5 5 5 5M16 7l5 5-5 5M13.5 5l-3 14"/>',
    'stage_move': '<circle cx="7" cy="17" r="2.5"/><path d="M9 15.5L19 6"/><path d="M15 5.5h4.5V10"/><path d="M4 21h11"/>',
    'stage_test': '<path d="M9 3h6M10 3v6l-5.5 9.5A1.7 1.7 0 0 0 6 21h12a1.7 1.7 0 0 0 1.5-2.5L14 9V3"/><path d="M7.5 15h9"/>',
    'stage_make': '<path d="M7 8V3h10v5"/><rect x="3" y="8" width="18" height="9" rx="2"/><path d="M7 14h10v7H7z"/><path d="M17.5 11h.01"/>',
    # create
    'box': '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
    'cylinder': '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/>',
    'polygon': '<path d="M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z"/>',
    'sphere': '<circle cx="12" cy="12" r="9"/><path d="M3 12c2 2.5 5.3 4 9 4s7-1.5 9-4"/>',
    'cone': '<path d="M12 3L4.5 18"/><path d="M12 3l7.5 15"/><ellipse cx="12" cy="18" rx="7.5" ry="3"/>',
    'tube': '<ellipse cx="12" cy="6" rx="8" ry="3"/><ellipse cx="12" cy="6" rx="3.6" ry="1.3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/>',
    'wedge': '<path d="M3 19h18L3 7z"/><path d="M3 7l5-3 15 11-2 4"/>',
    'outline': '<path d="M4 20l3-11 8-5 5 5-5 8z"/><circle cx="4" cy="20" r="1.2"/><circle cx="7" cy="9" r="1.2"/><circle cx="15" cy="4" r="1.2"/><circle cx="20" cy="9" r="1.2"/><circle cx="15" cy="17" r="1.2"/>',
    'import': '<path d="M12 3v11M8 10.5l4 4 4-4"/><path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
    # modify
    'round': '<path d="M4 20V12a8 8 0 0 1 8-8h8"/><path d="M4 20h4M20 4v4"/>',
    'bevel': '<path d="M4 20v-9l7-7h9"/><path d="M4 20h4M20 4v4"/>',
    'hollow': '<rect x="3.5" y="3.5" width="17" height="17" rx="2"/><path d="M8 3.5V16h8V3.5"/>',
    'hole': '<rect x="3.5" y="3.5" width="17" height="17" rx="2"/><circle cx="12" cy="12" r="4"/>',
    'pattern': '<rect x="3" y="9" width="5" height="6" rx="1"/><rect x="9.5" y="9" width="5" height="6" rx="1"/><rect x="16" y="9" width="5" height="6" rx="1"/>',
    'mirror': '<path d="M12 3v18" stroke-dasharray="2.5 3"/><path d="M8.5 7L3 17h5.5z"/><path d="M15.5 7L21 17h-5.5z"/>',
    # combine
    'join': '<rect x="3" y="3" width="12" height="12" rx="2"/><rect x="9" y="9" width="12" height="12" rx="2"/>',
    'cut': '<path d="M15 9V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h4"/><rect x="9" y="9" width="12" height="12" rx="2" stroke-dasharray="2.5 3"/>',
    'intersect': '<rect x="3" y="3" width="12" height="12" rx="2" stroke-dasharray="2.5 3"/><rect x="9" y="9" width="12" height="12" rx="2" stroke-dasharray="2.5 3"/><rect x="9" y="9" width="6" height="6"/>',
    'color': '<path d="M12 3a9 9 0 100 18c1.2 0 1.8-.8 1.8-1.7 0-1.2-1-1.6-1-2.6 0-1 .8-1.7 1.8-1.7H17a4 4 0 004-4C21 6.5 17 3 12 3z"/><circle cx="7.5" cy="11" r="1.1"/><circle cx="10" cy="7" r="1.1"/><circle cx="14.5" cy="7" r="1.1"/>',
    'more': '<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',
    'gap': '<path d="M3 4v16M21 4v16"/><path d="M7 12h10M7 12l3-3M7 12l3 3M17 12l-3-3M17 12l-3 3"/>',
    'export': '<path d="M12 15V3M8 7l4-4 4 4"/><path d="M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5"/>',
    # views and sketching
    'view_home': '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/>',
    'view_top': '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M12 8v8M8 12h8"/>',
    'view_front': '<rect x="4" y="6" width="16" height="12" rx="2"/><path d="M4 12h16"/>',
    'view_side': '<rect x="7" y="4" width="10" height="16" rx="2"/><path d="M12 4v16"/>',
    'line_tool': '<path d="M5 19L19 5"/><circle cx="5" cy="19" r="1.6"/><circle cx="19" cy="5" r="1.6"/>',
    'arc_tool': '<path d="M4 19A15 15 0 0 1 19 4"/><circle cx="4" cy="19" r="1.6"/><circle cx="19" cy="4" r="1.6"/>',
    'horizontal': '<path d="M4 12h16"/><path d="M8 8l-4 4 4 4M16 8l4 4-4 4"/>',
    'vertical': '<path d="M12 4v16"/><path d="M8 8l4-4 4 4M8 16l4 4 4-4"/>',
    'equal': '<path d="M6 9h12M6 15h12"/>',
    'perpendicular': '<path d="M4 20h16M12 20V5"/><path d="M12 15h5v5"/>',
    'parallel': '<path d="M9 4L5 20M19 4l-4 16"/>',
    'dimension': '<path d="M4 8v8M20 8v8M4 12h16"/><path d="M7 9l-3 3 3 3M17 9l3 3-3 3"/>',
    # wire page parts
    'part_board': '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 5v3M11 5v3M15 5v3M7 19v-3M11 19v-3"/><rect x="13" y="11" width="5" height="4" rx="1"/>',
    'part_resistor': '<path d="M2 12h4l2-4 3 8 3-8 3 8 2-4h3"/>',
    'part_led': '<path d="M8 21v-4M16 21v-4M5 17h14"/><path d="M7 17v-6a5 5 0 0 1 10 0v6"/>',
    'part_button': '<rect x="4" y="8" width="16" height="10" rx="2"/><path d="M9 8V5h6v3"/>',
    'part_knob': '<circle cx="12" cy="12" r="8"/><path d="M12 12l3.5-5"/>',
    'part_servo': '<rect x="3" y="8" width="18" height="10" rx="2"/><circle cx="9" cy="13" r="2.5"/><path d="M9 13L9 4"/>',
    'part_motor': '<circle cx="11" cy="12" r="7"/><path d="M18 12h4"/><path d="M8.5 15V9l5 6V9"/>',
    'part_driver': '<rect x="6" y="5" width="12" height="14" rx="1"/><path d="M6 9H3M6 15H3M18 9h3M18 15h3"/>',
    'part_buzzer': '<circle cx="10" cy="12" r="7"/><circle cx="10" cy="12" r="2"/><path d="M19 8a6 6 0 0 1 0 8"/>',
    'part_distance': '<circle cx="8" cy="12" r="4"/><circle cx="16" cy="12" r="4"/><rect x="2" y="6" width="20" height="12" rx="2"/>',
    'part_light': '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6L7 7M17 17l1.4 1.4M18.4 5.6L17 7M7 17l-1.4 1.4"/>',
    'part_temp': '<path d="M14 14.5V5a2 2 0 0 0-4 0v9.5a4 4 0 1 0 4 0z"/>',
    'part_rgb': '<circle cx="9" cy="9" r="5"/><circle cx="15" cy="9" r="5"/><circle cx="12" cy="15" r="5"/>',
    'part_switch': '<rect x="3" y="8" width="18" height="8" rx="4"/><circle cx="16" cy="12" r="2.5"/>',
    'part_breadboard': '<rect x="3" y="5" width="18" height="14" rx="1.5"/><path d="M7 9h.01M11 9h.01M15 9h.01M7 12h.01M11 12h.01M15 12h.01M7 15h.01M11 15h.01M15 15h.01"/>',
    # everything else
    'undo': '<path d="M8 5L3 10l5 5"/><path d="M3 10h11a6 6 0 0 1 0 12h-3"/>',
    'redo': '<path d="M16 5l5 5-5 5"/><path d="M21 10H10a6 6 0 0 0 0 12h3"/>',
    'cloud': '<path d="M7 18a4.5 4.5 0 0 1-.7-8.9A6 6 0 0 1 18 9.5a4.3 4.3 0 0 1-.5 8.5z"/>',
    'book': '<path d="M12 6.5C10 4.8 7 4 3 4v15c4 0 7 .8 9 2.5 2-1.7 5-2.5 9-2.5V4c-4 0-7 .8-9 2.5z"/><path d="M12 6.5v15"/>',
    'hint': '<path d="M9 18h6M10 21h4"/><path d="M12 3a6.5 6.5 0 0 0-4 11.6c.6.5 1 1.3 1 2.1V17h6v-.3c0-.8.4-1.6 1-2.1A6.5 6.5 0 0 0 12 3z"/>',
    'menu_dots': '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
    'duplicate': '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
    'file_html': '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/><path d="M8 14h8M8 17.5h5"/>',
    'robot': '<rect x="5" y="8" width="14" height="11" rx="2"/><path d="M12 8V4M9.5 13h.01M14.5 13h.01M9.5 16h5"/>',
    'film': '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M8 4v16M16 4v16M3 9h5M3 15h5M16 9h5M16 15h5"/>',
    'chip_small': '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    'chevron_up': '<path d="M6 15l6-6 6 6"/>',
})

PART_ICONS = {'uno': 'part_board', 'resistor': 'part_resistor', 'led': 'part_led', 'button': 'part_button', 'potentiometer': 'part_knob',
              'servo': 'part_servo', 'motor': 'part_motor', 'motor_driver': 'part_driver', 'buzzer': 'part_buzzer',
              'distance_sensor': 'part_distance', 'photoresistor': 'part_light', 'temperature_sensor': 'part_temp',
              'rgb_led': 'part_rgb', 'switch': 'part_switch', 'breadboard': 'part_breadboard'}
SOLID_ICONS = {'extrude': 'box', 'revolve': 'cylinder', 'union': 'join', 'cut': 'cut', 'intersect': 'intersect', 'fillet': 'round',
               'chamfer': 'bevel', 'shell': 'hollow', 'pattern': 'pattern', 'mirror': 'mirror', 'import': 'import'}

icon, pixmap = base.icon, base.pixmap
