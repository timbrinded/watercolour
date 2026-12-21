"""Updraught. Gannets banking in the lee of a sandstone stack.

Coordinates below are on the 360 by 540 compositional study. The horizon
lies just above the turf. Light crosses the stone from the upper left.
"""

import math
import random
from collections.abc import Sequence

from seascape import Sheet

WIDTH, HEIGHT, SEED = 1440, 2160, 917
PALETTE = ["cobalt_blue", "burnt_sienna", "phthalo_turquoise", "hansa_yellow", "opaque_white"]
PROMPT = (
    "Updraught. A colony of gannets spirals off the dark sheer face of a sandstone sea stack. "
    "From the high turf a hundred metres above the water, the morning light catches the "
    "left edge of the rock. The distant headlands fade into pearl mist."
)
type Point = tuple[float, float] | tuple[float, float, float]
type Paint = dict[str, float]


def mixture(blue: float = 0, sienna: float = 0, turquoise: float = 0, yellow: float = 0) -> Paint:
    return {name: value for name, value in zip(PALETTE, (blue, sienna, turquoise, yellow)) if value}


def coordinates(points: Sequence[Point]) -> list[list[float]]:
    return [[4 * x, 4 * y, *pressure] for x, y, *pressure in points]


def stroke(
    sheet: Sheet,
    radius: float,
    paint: Paint,
    *points: Point,
    water: float = 0.94,
    speed: float = 360,
    brush: str = "round",
    angle: float = 45,
    smooth: bool = True,
) -> None:
    sheet.stroke(
        4 * radius, paint, coordinates(points), water=water, speed=speed, brush=brush, angle=angle, smooth=smooth
    )


# Centre of the back, half span, angle of bank and wing flexion. The closest
# gannet is crossing the shadow while the rest of its group climbs to the right.
FLOCK = (
    (183, 254, 35, -23, 0.21),
    (219, 198, 17, 34, -0.24),
    (156, 290, 14, 13, 0.4),
    (213, 221, 7, 4, 0.44),
    (207, 169, 6.5, 48, 0.31),
    (193, 151, 5.5, -23, -0.32),
    (242, 303, 11, -30, 0.24),
    (215, 321, 7, 21, 0.55),
    (234, 333, 4.5, -58, 0.16),
    (176, 305, 5, -18, -0.15),
    (179, 312, 3, 14, 0.32),
    (195, 294, 4, -20, -0.33),
)


def wing_position(x: float, y: float, span: float, bank: float, along: float, aft: float, pressure: float) -> Point:
    angle = math.radians(bank)
    return (
        x + span * (along * math.cos(angle) - aft * math.sin(angle)),
        y + span * (along * math.sin(angle) + aft * math.cos(angle)),
        pressure,
    )


def reserve_wings(sheet: Sheet) -> None:
    # The pale wings and necks will cross several washes and rock strata.
    for x, y, span, bank, flex in FLOCK:
        for side in (-1, 1):
            wing = [(0, 0, 0.7), (0.29, -flex * 0.5, 1), (0.61, -flex, 0.63), (0.88, -0.55 * flex, 0.03)]
            sheet.mask(span * 0.27, coordinates([wing_position(x, y, span, bank, side * a, b, p) for a, b, p in wing]))
        if span > 8:
            back = [(0, -0.31, 0.25), (0.01, -0.18, 0.43), (0, 0.01, 1), (0, 0.21, 0.59), (0, 0.32, 0.17)]
            sheet.mask(span * 0.285, coordinates([wing_position(x, y, span, bank, *point) for point in back]))


def reserve_surf(sheet: Sheet) -> None:
    # The foam breaks up to the windward side, trails towards the right.
    for radius, path in (
        (1.7, [(69, 406, 0.1), (84, 401, 0.68), (91, 399, 0.7), (94, 395, 0.6), (109, 391, 0.06)]),
        (2.9, [(77, 405, 0.05), (103, 411, 0.63), (107, 410, 0.55), (115, 412, 0.85), (131, 410, 0.04)]),
        (1.6, [(93, 407, 0.06), (103, 410, 0.89), (126, 410, 0.33), (133, 412, 0.76), (146, 411, 0.04)]),
        (1.3, [(132, 417, 0.11), (160, 418, 0.9), (173, 424, 0.32), (188, 426, 0.05)]),
        (2.1, [(171, 415, 0.1), (185, 419, 0.63), (191, 418, 0.88), (198, 420, 0.61), (209, 418, 0.18)]),
        (1.4, [(224, 416, 0.05), (249, 409, 0.5), (260, 409, 1), (273, 406, 0.07)]),
        (1.1, [(290, 400, 0.05), (306, 395, 1), (293, 391, 0.14)]),
        (0.8, [(77, 386, 0.04), (94, 383, 0.74), (101, 383, 0.1)]),
    ):
        sheet.mask(4 * radius, coordinates(path))


def atmosphere(sheet: Sheet) -> None:
    # Touch the rows into one another while they are still carrying water.
    # Let most of the reflected sunlight fall on the left of the stack.
    colours = (
        mixture(0.48, 0.16),
        mixture(0.28, 0.1),
        mixture(0.048, 0.097, 0, 0.049),
        mixture(0.012, 0.048, 0, 0.071),
        mixture(0.05, 0.035, 0, 0.02),
        mixture(0.09, 0.035),
        mixture(0.135, 0.038, 0.013),
        mixture(0.17, 0.065, 0.011),
        mixture(0.21, 0.05, 0.036),
        mixture(0.29, 0.075, 0.049),
        mixture(0.33, 0.07, 0.078),
        mixture(0.4, 0.08, 0.093),
        mixture(0.46, 0.116, 0.115),
        mixture(0.54, 0.15, 0.14),
        mixture(0.54, 0.19, 0.158),
        mixture(0.57, 0.19, 0.204),
        mixture(0.5, 0.21, 0.24),
        mixture(0.54, 0.22, 0.31),
        mixture(0.68, 0.25, 0.32),
        mixture(0.87, 0.24, 0.29),
        mixture(0.95, 0.26, 0.28),
        mixture(0.95, 0.28, 0.23),
        mixture(1.12, 0.42, 0.18),
    )
    for index, colour in enumerate(colours):
        y = 4 + 24 * index
        start, end = (0, 359.75) if index % 2 == 0 else (359.75, 0)
        stroke(sheet, 19.9, colour, (start, y, 0.88), (end, y, 0.92), speed=520, brush="flat_wash")
        if index == 4:
            stroke(
                sheet,
                14,
                mixture(1.13, 0.44),
                (360, 8, 0.94),
                (279, 16, 0.74),
                (221, 26, 0.23),
                (172, 32, 0),
                water=0.79,
            )
            stroke(sheet, 8, mixture(0, 0.49, 0, 0.18), (-1, 57, 0.78), (58, 49, 0.46), (183, 39, 0), water=0.72)
        if index == 9:
            stroke(
                sheet, 19, mixture(0.48, 0.09, 0.1), (360, 175, 0.95), (283, 161, 0.65), (148, 150, 0.04), water=0.88
            )
        if index == 15:
            stroke(sheet, 18, mixture(0.42, 0.2, 0.52), (360, 311, 0.97), (278, 325, 0.96), (206, 326, 0.1), water=0.91)


def sunlit_planes(sheet: Sheet) -> None:
    # Without this sliver of untouched paper the increasingly green sea
    # shows through the warm face. Use short strokes so the brush can turn
    # at each change in the angle of the beds.
    for radius, path in (
        (7, [(155, 102, 0.03), (153, 119, 0.85), (151, 136, 0.82), (144, 168, 0.16)]),
        (9, [(168, 95, 0.03), (163, 126, 0.67), (153, 154, 0.87), (152, 174, 0.06)]),
        (10, [(141, 145, 0.03), (138, 169, 1), (127, 195, 0.63), (131, 221, 0.04)]),
        (9, [(152, 150, 0.14), (147, 188, 0.96), (141, 205, 0.76), (136, 216, 0.22)]),
        (7, [(136, 198, 0.18), (132, 210, 0.89), (133, 229, 0.83), (131, 246, 0.05)]),
        (9, [(142, 225, 0.13), (138, 249, 0.77), (130, 266, 1), (131, 293, 0.19)]),
        (6, [(126, 244, 0.15), (125, 264, 0.62), (122, 285, 0.88), (127, 309, 0.05)]),
        (8, [(136, 275, 0.03), (129, 302, 0.77), (128, 316, 0.64), (119, 338, 0.09)]),
        (5, [(122, 292, 0.05), (119, 325, 1), (114, 340, 0.75), (112, 352, 0.12)]),
        (4, [(117, 327, 0.05), (110, 337, 0.73), (106, 361, 0.31), (100, 378, 0.04)]),
    ):
        sheet.mask(4 * radius, coordinates(path))


def headlands(sheet: Sheet) -> None:
    # The farthest bluff lies below the crest of the stack. Leave a slip
    # of bright water where each bluff ends against the next one.
    veil = mixture(0.17, 0.082)
    coast = mixture(0.42, 0.205, 0.017)
    rock = mixture(0.63, 0.31, 0.05)
    stroke(sheet, 0.75, mixture(0.27, 0.072), (0, 58, 0.85), (74, 58, 0.43), (141, 58, 0.01))
    stroke(sheet, 0.54, mixture(0.25, 0.07), (258, 58, 0.04), (323, 58, 0.35), (363, 58, 0.52))
    stroke(sheet, 10, veil, (361, 84, 0.92), (332, 87, 0.74), (311, 92, 0.72), (281, 94, 0.37), (264, 105, 0.02))
    stroke(sheet, 9, veil, (361, 96, 0.94), (318, 99, 1), (282, 100, 0.8), (255, 105, 0.04))
    stroke(sheet, 3, veil, (264, 107, 0.1), (310, 107, 0.69), (339, 107, 0.94), (361, 104, 0.77))
    stroke(sheet, 11, coast, (361, 103, 0.91), (338, 105, 0.68), (317, 118, 0.94), (296, 122, 0.17), smooth=False)
    stroke(sheet, 8, coast, (361, 119, 1), (330, 116, 0.85), (303, 126, 0.79), (272, 132, 0.04))
    stroke(sheet, 4, coast, (267, 133, 0.04), (292, 131, 0.97), (327, 129, 0.8), (360, 128, 0.95))
    stroke(sheet, 5, coast, (313, 112, 0.02), (299, 114, 0.66), (293, 127, 0.83), (283, 130, 0.02), smooth=False)
    stroke(sheet, 10, rock, (303, 150, 0.04), (316, 139, 0.57), (340, 134, 0.89), (349, 119, 0.86), (360, 116, 0.94))
    stroke(sheet, 14, rock, (325, 146, 0.05), (342, 142, 0.96), (361, 131, 0.93))
    stroke(sheet, 5, rock, (361, 153, 0.9), (338, 151, 0.84), (296, 152, 0.01))
    stroke(sheet, 2.8, rock, (319, 159, 0.01), (342, 157, 0.8), (361, 159, 0.94))


def stack(sheet: Sheet) -> None:
    sunlight = mixture(0.016, 0.55, 0, 0.28)
    copper = mixture(0.095, 0.92, 0, 0.13)
    ochre = mixture(0.145, 0.68, 0.006, 0.24)
    slate = mixture(1.11, 0.63)
    deep = mixture(1.74, 0.83, 0.17)
    blue = mixture(1.13, 0.43, 0.19)
    # Cut the broken edge in the light and connect its vertical planes.
    stroke(
        sheet,
        4.8,
        ochre,
        (132, 165, 0.06),
        (146, 139, 0.52),
        (148, 113, 0.76),
        (146, 110, 0.74),
        (151, 92, 0.9),
        (167, 87, 1),
        (173, 80, 0.99),
        (213, 78, 0.36),
        smooth=False,
    )
    stroke(sheet, 11, sunlight, (164, 87, 0.1), (155, 108, 1), (157, 142, 0.8), (141, 194, 0.04), smooth=False)
    stroke(
        sheet,
        19,
        copper,
        (191, 85, 0.04),
        (168, 113, 0.92),
        (161, 174, 0.88),
        (142, 226, 0.95),
        (149, 244, 0.89),
        (137, 316, 0.89),
        (125, 369, 0.55),
        (103, 390, 0.12),
        smooth=False,
        speed=465,
    )
    stroke(
        sheet,
        16,
        sunlight,
        (140, 150, 0.06),
        (134, 201, 0.88),
        (138, 243, 0.74),
        (131, 260, 0.45),
        (129, 301, 0.88),
        (117, 341, 0.55),
        (111, 357, 0.14),
        smooth=False,
    )
    stroke(
        sheet,
        6,
        ochre,
        (142, 149, 0.02),
        (129, 158, 0.88),
        (124, 186, 0.54),
        (120, 196, 0.93),
        (120, 216, 0.45),
        (130, 244, 0.59),
        (125, 259, 0.09),
        smooth=False,
    )
    stroke(
        sheet,
        7,
        copper,
        (119, 271, 0.1),
        (122, 296, 0.89),
        (112, 316, 0.83),
        (119, 337, 0.94),
        (104, 362, 0.04),
        smooth=False,
    )
    stroke(sheet, 17, ochre, (140, 293, 0.3), (118, 337, 0.87), (106, 381, 0.84), (90, 397, 0.06), smooth=False)
    # The ridge runs diagonally from a thin sunlit cap to a nearly black foot.
    stroke(
        sheet,
        11,
        slate,
        (166, 81, 0.06),
        (196, 83, 0.96),
        (214, 83, 0.44),
        (227, 105, 0.91),
        (229, 146, 0.04),
        smooth=False,
    )
    stroke(
        sheet,
        19.9,
        slate,
        (204, 80, 0.08),
        (186, 111, 1),
        (180, 180, 0.97),
        (164, 241, 0.95),
        (160, 330, 1),
        (136, 388, 0.72),
        (133, 403, 0.12),
        smooth=False,
        speed=469,
    )
    stroke(
        sheet,
        19.9,
        deep,
        (219, 95, 0.11),
        (209, 120, 1),
        (201, 173, 1),
        (192, 236, 1),
        (188, 295, 0.96),
        (175, 356, 1),
        (177, 398, 0.86),
        smooth=False,
        speed=478,
    )
    stroke(
        sheet,
        18,
        blue,
        (223, 102, 0.11),
        (226, 132, 0.79),
        (216, 183, 0.85),
        (224, 234, 1),
        (221, 291, 1),
        (227, 349, 0.99),
        (227, 394, 0.91),
        smooth=False,
        speed=470,
    )
    stroke(sheet, 13, blue, (216, 131, 0.71), (225, 177, 0.72), (219, 204, 0.97), (239, 278, 0.12), smooth=False)
    stroke(sheet, 17, deep, (202, 230, 0.25), (206, 278, 0.86), (193, 342, 0.98), (201, 397, 0.96), smooth=False)
    stroke(
        sheet,
        16,
        slate,
        (229, 230, 0.04),
        (233, 260, 0.72),
        (247, 286, 0.76),
        (246, 322, 0.92),
        (256, 374, 1),
        (261, 393, 0.22),
        smooth=False,
    )
    stroke(
        sheet,
        13,
        deep,
        (230, 172, 0.03),
        (233, 244, 0.4),
        (249, 302, 0.59),
        (253, 329, 0.9),
        (285, 387, 0.41),
        (298, 392, 0.06),
        smooth=False,
    )
    stroke(sheet, 18, deep, (289, 393, 0.26), (267, 384, 0.92), (244, 355, 0.78), (238, 308, 0.15), smooth=False)
    stroke(sheet, 19, deep, (96, 398, 0.14), (124, 385, 0.95), (164, 373, 0.9), (220, 381, 0.93), (258, 372, 0.18))
    stroke(
        sheet,
        16,
        deep,
        (86, 399, 0.04),
        (131, 395, 0.92),
        (178, 399, 0.91),
        (201, 400, 0.97),
        (244, 398, 0.75),
        (291, 397, 0.11),
        smooth=False,
    )
    stroke(sheet, 11, deep, (127, 322, 0.05), (145, 338, 0.95), (143, 379, 0.96), (123, 397, 0.04), smooth=False)
    stroke(sheet, 10, slate, (174, 154, 0.11), (151, 218, 0.72), (157, 242, 0.96), (139, 305, 0.94), (153, 369, 0.35))
    stroke(sheet, 12, copper, (170, 104, 0.14), (160, 165, 0.97), (142, 204, 0.45), (140, 264, 0.08), water=0.73)
    stroke(sheet, 9, deep, (212, 135, 0.02), (191, 172, 0.96), (178, 240, 0.91), (176, 312, 0.08), water=0.76)


def ledge(sheet: Sheet) -> None:
    # A closer, steeply foreshortened lip of turf at bottom left.
    rust = mixture(0.18, 0.84, 0, 0.58)
    turf = mixture(0.22, 0.36, 0.1, 0.83)
    slate = mixture(1.37, 0.58, 0.04)
    stroke(
        sheet, 11, turf, (-1, 440, 1), (27, 445, 0.6), (43, 456, 0.96), (69, 459, 0.51), (95, 478, 0.06), smooth=False
    )
    stroke(
        sheet, 16, rust, (-1, 451, 1), (47, 464, 0.74), (76, 468, 0.72), (86, 478, 0.73), (131, 495, 0.05), smooth=False
    )
    stroke(
        sheet,
        19,
        slate,
        (-1, 468, 1),
        (53, 479, 0.91),
        (80, 486, 0.96),
        (112, 494, 0.75),
        (140, 516, 0.92),
        (191, 540, 0.05),
        smooth=False,
    )
    stroke(sheet, 20, slate, (-1, 494, 0.98), (69, 497, 0.94), (131, 530, 0.99), (173, 543, 0.62))
    stroke(sheet, 20, slate, (137, 540, 1), (64, 523, 1), (-1, 523, 0.99))
    stroke(sheet, 17, slate, (-1, 543, 1), (87, 541, 0.94), (164, 542, 0.95))
    stroke(sheet, 8, rust, (79, 478, 0.34), (101, 483, 0.85), (132, 497, 0.67), (154, 519, 0.16), smooth=False)


def rock_planes(sheet: Sheet) -> None:
    # The sedimentary beds tilt towards the right. At the foot, one fallen
    # block is turned against the grain, catching the light on its narrow edge.
    charcoal = mixture(2.24, 1.43, 0.14)
    grey = mixture(1.04, 0.57)
    umber = mixture(0.45, 1.23)
    gold = mixture(0.03, 0.91, 0, 0.6)
    shale = mixture(0.89, 0.77)
    for width, paint, path in (
        (8.5, grey, [(196, 79, 0.12), (210, 93, 0.98), (214, 109, 0.63), (210, 135, 0.09)]),
        (4.5, gold, [(167, 82, 0.1), (174, 91, 0.82), (162, 100, 0.03)]),
        (4.7, gold, [(141, 116, 0.04), (146, 105, 0.92), (149, 87, 0.57), (178, 81, 0.1)]),
        (6.2, umber, [(148, 86, 0.1), (162, 85, 0.53), (171, 76, 0.64), (197, 74, 0.16), (207, 76, 0.04)]),
        (5.8, grey, [(171, 79, 0.13), (180, 74, 0.5), (202, 73, 0.96), (216, 77, 0.46), (230, 100, 0.13)]),
        (5.7, charcoal, [(223, 87, 0.16), (234, 100, 0.94), (231, 121, 0.63), (223, 138, 0.04)]),
        (8.1, grey, [(174, 85, 0.06), (182, 99, 0.68), (166, 126, 0.94), (163, 151, 0.11)]),
        (11.5, charcoal, [(211, 90, 0.16), (192, 126, 0.68), (188, 174, 0.91), (171, 190, 0.08)]),
        (10, charcoal, [(171, 147, 0.04), (157, 183, 0.97), (155, 204, 0.51), (168, 238, 0.02)]),
        (18, grey, [(210, 143, 0.04), (217, 183, 0.9), (194, 214, 1), (170, 253, 0.36), (169, 277, 0)]),
        (17, charcoal, [(228, 201, 0.03), (201, 256, 1), (206, 322, 0.84), (190, 381, 0.07)]),
        (12, grey, [(246, 276, 0.08), (228, 298, 0.86), (216, 350, 0.42), (228, 382, 0.04)]),
        (10, charcoal, [(165, 225, 0.1), (147, 288, 0.85), (157, 319, 0.85), (150, 357, 0.03)]),
        (8, grey, [(204, 246, 0.07), (175, 264, 0.62), (156, 261, 0.78), (145, 248, 0.18)]),
        (13, charcoal, [(251, 311, 0.02), (256, 327, 0.71), (248, 343, 0.9), (276, 371, 0.67), (293, 384, 0.02)]),
        (14, grey, [(237, 302, 0.01), (242, 349, 0.82), (261, 374, 1), (250, 397, 0.38)]),
        (8, umber, [(158, 93, 0.12), (157, 114, 0.7), (148, 133, 0.69), (141, 161, 0.04)]),
        (6, gold, [(116, 194, 0.03), (122, 180, 0.82), (123, 157, 0.86), (139, 147, 0.2)]),
        (3.4, shale, [(118, 186, 0), (124, 165, 0.9), (123, 159, 0.56), (136, 156, 0.04)]),
        (4.3, shale, [(130, 159, 0.04), (131, 174, 0.52), (125, 196, 0.96), (125, 211, 0.1)]),
        (5, umber, [(151, 168, 0.01), (143, 192, 0.66), (138, 202, 0.84), (132, 236, 0.1)]),
        (6.4, shale, [(115, 199, 0.14), (124, 215, 0.8), (123, 229, 0.98), (134, 249, 0)]),
        (4.6, gold, [(127, 235, 0.13), (116, 254, 0.85), (118, 282, 0.74), (108, 320, 0)]),
        (7, umber, [(118, 241, 0.02), (126, 241, 0.67), (135, 268, 0.88), (125, 290, 0.68), (127, 324, 0.03)]),
        (10, shale, [(113, 298, 0), (105, 316, 0.79), (116, 339, 0.97), (118, 369, 0.18)]),
        (7, gold, [(112, 307, 0.03), (103, 329, 0.48), (104, 358, 0.96), (91, 389, 0.02)]),
        (6, charcoal, [(127, 309, 0), (122, 338, 0.91), (126, 356, 0.88), (110, 370, 0)]),
        (13, charcoal, [(157, 345, 0.04), (145, 374, 0.96), (106, 390, 0.8), (84, 403, 0.06)]),
        (18, charcoal, [(131, 398, 0), (169, 394, 0.77), (197, 400, 0.86), (228, 384, 0.56), (258, 394, 0.05)]),
        (8, charcoal, [(175, 416, 0), (207, 406, 0.88), (224, 409, 0.82), (276, 399, 0.58), (309, 394, 0.01)]),
        (4, shale, [(62, 398, 0), (76, 396, 0.62), (85, 388, 0.98), (91, 389, 0.59), (95, 396, 0.01)]),
    ):
        stroke(sheet, width, paint, *path, smooth=False, water=0.88, speed=385)


def open_water(sheet: Sheet) -> None:
    sea = mixture(0.62, 0.14, 0.15)
    shadow = mixture(0.98, 0.32, 0.39)
    # Two low ridges cut into the lighter, more distant headland.
    for width, path in (
        (3, [(369, 91, 0.92), (336, 97, 0.85), (329, 101, 0.16), (299, 106, 0.06)]),
        (6, [(363, 110, 0.9), (345, 118, 0.82), (338, 125, 0.86), (321, 127, 0.03)]),
        (5, [(352, 132, 0.09), (329, 143, 0.9), (316, 147, 0.92), (283, 154, 0.02)]),
        (4, [(314, 151, 0.03), (328, 149, 0.73), (350, 151, 0.89), (363, 146, 0.91)]),
        (1.1, [(273, 160, 0.01), (309, 158, 0.52), (322, 159, 0.93), (365, 159, 0.81)]),
    ):
        stroke(sheet, width, mixture(0.35, 0.17, 0.014), *path, water=0.86, smooth=False)
    for width, path in (
        (14, [(278, 373, 0.02), (304, 368, 0.84), (361, 359, 0.92)]),
        (18, [(283, 392, 0.02), (327, 384, 0.98), (361, 369, 0.86)]),
        (12, [(355, 374, 0.7), (309, 392, 0.59), (287, 406, 0.17)]),
        (8, [(211, 418, 0.1), (252, 413, 0.54), (311, 402, 0.92), (348, 401, 0.01)]),
        (6.5, [(101, 416, 0.04), (133, 415, 0.54), (176, 422, 0.9), (235, 421, 0.53), (271, 415, 0.01)]),
    ):
        stroke(sheet, width, shadow, *path, water=0.87)
    for width, path in (
        (1.5, [(0, 151, 0.72), (42, 152, 0.43), (84, 151, 0.03)]),
        (4, [(123, 232, 0.05), (86, 237, 0.76), (56, 235, 0.03)]),
        (2, [(295, 211, 0.03), (326, 209, 0.48), (361, 210, 0.65)]),
        (6.5, [(0, 288, 0.83), (20, 284, 0.84), (48, 287, 0.36), (64, 284, 0.12)]),
        (4, [(32, 348, 0.04), (81, 338, 0.6), (111, 343, 0.8)]),
        (13, [(363, 307, 1), (319, 314, 0.79), (271, 308, 0.04)]),
        (8, [(0, 400, 0.82), (26, 395, 0.86), (52, 397, 0.63), (81, 392, 0.05)]),
        (5, [(158, 435, 0.03), (210, 440, 0.57), (251, 438, 0.61), (315, 443, 0.04)]),
        (12, [(361, 453, 0.84), (325, 463, 0.89), (282, 458, 0.42), (223, 464, 0.02)]),
        (8, [(67, 460, 0.73), (114, 467, 0.83), (156, 474, 0.61), (211, 471, 0.04)]),
        (17, [(359, 493, 0.88), (300, 505, 0.94), (267, 501, 0.51), (228, 505, 0.04)]),
        (17, [(153, 495, 0.01), (208, 513, 0.55), (235, 525, 0.94), (279, 538, 0.12)]),
    ):
        stroke(sheet, width, sea, *path, water=0.76)


def beds(sheet: Sheet) -> None:
    umber = mixture(0.69, 1.6)
    dark = mixture(2.44, 1.42, 0.2)
    gold = mixture(0.07, 1.1, 0.09, 1.32)
    # Rust, then accents in the open fractures. An undercut at sea level
    # collects the deepest shadow, just behind the flash of the surf.
    for width, colour, path in (
        (3.5, gold, [(145, 90, 0), (153, 84, 0.89), (173, 76, 0.54), (201, 72, 0.05)]),
        (5.4, gold, [(165, 80, 0), (172, 73, 0.51), (195, 70, 0.74), (217, 76, 0.16)]),
        (2.1, umber, [(132, 154, 0.04), (140, 135, 0.95), (144, 120, 0.15)]),
        (3.1, umber, [(152, 129, 0.05), (153, 149, 0.57), (143, 167, 0.82), (139, 177, 0.01)]),
        (4, umber, [(120, 194, 0.02), (128, 211, 0.6), (124, 226, 0.86), (116, 231, 0.49), (120, 254, 0.1)]),
        (5.2, umber, [(113, 279, 0.03), (107, 306, 0.74), (112, 327, 0.23)]),
        (6, dark, [(160, 220, 0), (154, 232, 0.91), (161, 247, 0.01)]),
        (8, dark, [(204, 350, 0.04), (192, 360, 0.84), (184, 386, 1), (187, 405, 0.52)]),
        (12, dark, [(201, 361, 0.03), (201, 381, 0.95), (212, 402, 0.9)]),
        (7, dark, [(198, 351, 0.06), (210, 362, 0.88), (220, 401, 0.52)]),
        (3.1, dark, [(211, 83, 0.04), (211, 101, 0.93), (225, 108, 0.42), (228, 142, 0.08)]),
        (3.8, dark, [(213, 170, 0.08), (223, 174, 0.82), (238, 168, 0.09)]),
        (3.8, dark, [(154, 303, 0.03), (171, 311, 0.68), (203, 309, 0.38), (215, 300, 0.07)]),
        (7, dark, [(223, 325, 0.06), (231, 317, 0.68), (245, 314, 0.84), (259, 295, 0.05)]),
        (3.6, dark, [(135, 294, 0.02), (128, 314, 0.53), (130, 339, 0.82), (124, 360, 0.02)]),
        (5, dark, [(91, 398, 0.05), (93, 387, 0.74), (101, 371, 0.86), (111, 364, 0.05)]),
        (6.6, dark, [(285, 387, 0.06), (293, 383, 0.91), (302, 386, 0.66), (313, 397, 0.04)]),
        (4, dark, [(21, 453, 0), (57, 468, 0.88), (91, 471, 0.54), (104, 486, 0.08)]),
        (12, dark, [(-1, 461, 0.6), (34, 484, 0.9), (75, 499, 0.68), (107, 531, 0.1)]),
        (17, dark, [(65, 473, 0), (90, 497, 0.91), (116, 523, 0.8), (203, 543, 0.08)]),
        (18, dark, [(0, 486, 0.99), (51, 513, 0.85), (87, 544, 0.2)]),
    ):
        stroke(sheet, width, colour, *path, speed=305, smooth=False)

    generator = random.Random(SEED)
    # Each break steps down the light side and returns on the shaded plane.
    for x, y, length in (
        (147, 95, 56),
        (144, 109, 34),
        (138, 140, 77),
        (124, 163, 57),
        (119, 183, 50),
        (113, 197, 86),
        (120, 225, 32),
        (116, 255, 73),
        (113, 270, 40),
        (119, 274, 38),
        (104, 308, 65),
        (105, 336, 40),
        (101, 352, 26),
        (98, 376, 45),
    ):
        fall = generator.uniform(4, 16)
        width = generator.uniform(0.5, 2.5)
        stroke(
            sheet,
            width,
            dark,
            (x, y, 0.13),
            (x + 3.5, y - 1, 0.68),
            (x + 0.38 * length, y + fall * 0.34, 0.34),
            (x + 0.57 * length, y + fall, 0.82),
            (x + length, y + fall * 0.52, 0.02),
            water=0.82,
            smooth=False,
        )
        if width > 1.6:
            stroke(
                sheet,
                4.2,
                umber,
                (x, y + 1.8, 0.92),
                (x + 0.52 * length, y + fall + 2, 0.35),
                (x + 0.73 * length, y + fall, 0.03),
                water=0.54,
                angle=69,
                speed=325,
            )


def shelf_lights(sheet: Sheet) -> None:
    # Connect the broken outcrops to the rock behind them, leaving a
    # narrow streak of the first wash in the vertical clefts.
    ochre = mixture(0.19, 0.78, 0.01, 0.43)
    slate = mixture(1.14, 0.61, 0.11)
    for radius, paint, path in (
        (4.8, ochre, [(154, 80, 0.12), (145, 89, 0.82), (143, 102, 0.87), (144, 118, 0.03)]),
        (4.1, ochre, [(147, 107, 0.05), (141, 125, 0.84), (137, 144, 0.77), (131, 160, 0.06)]),
        (6, ochre, [(116, 153, 0.23), (115, 173, 0.89), (116, 194, 0.93), (122, 210, 0.07)]),
        (3, slate, [(120, 153, 0.08), (117, 175, 0.86), (117, 191, 0.54), (125, 203, 0.02)]),
        (9, slate, [(253, 214, 0.06), (250, 237, 0.92), (256, 250, 0.67), (257, 269, 0.08)]),
        (4, slate, [(256, 222, 0.09), (254, 231, 0.91), (262, 253, 0.09)]),
        (4, slate, [(261, 297, 0.04), (265, 318, 0.94), (271, 348, 0.08)]),
    ):
        stroke(sheet, radius, paint, *path, smooth=False)
    chalk = {"opaque_white": 2.13, "burnt_sienna": 0.032}
    glow = {"opaque_white": 1.85, "hansa_yellow": 0.24, "burnt_sienna": 0.09}
    generator = random.Random(SEED + 5)
    for x, y, length, count in (
        (174, 94, 29, 7),
        (154, 113, 11, 3),
        (208, 136, 17, 4),
        (130, 171, 18, 2),
        (177, 179, 13, 4),
    ):
        stroke(
            sheet,
            1.4,
            chalk,
            (x, y, 0.05),
            (x + 0.48 * length, y - 2, 0.78),
            (x + 0.64 * length, y - 1, 0.35),
            (x + length, y - 3, 0.03),
            water=0.71,
            angle=57,
            smooth=False,
        )
        for index in range(count):
            place = generator.random()
            left, top = x + length * place, y - 3 * place + generator.uniform(-2, 2)
            height = generator.uniform(6, 28) if index % 3 == 0 else generator.uniform(2, 10)
            drift = generator.uniform(0.02, 0.31) * height
            stroke(
                sheet,
                generator.uniform(0.48, 1.87),
                chalk,
                (left, top, 0.95),
                (left - drift * 0.24, top + 2, 0.57),
                (left - drift, top + height, 0.01),
                water=generator.uniform(0.55, 0.79),
                angle=67,
            )
    for x, y, length in ((142, 120, 31), (123, 162, 17), (117, 200, 18), (114, 245, 30), (105, 318, 23), (96, 355, 20)):
        stroke(
            sheet, 2.1, glow, (x + 9, y - length, 0.04), (x + 4, y - 9, 0.91), (x + 3, y, 0.23), water=0.64, angle=68
        )


def flock(sheet: Sheet) -> None:
    # An ochre cap, slim bill and dark outer primaries distinguish the closest
    # bird from those reduced to the smallest white ticks on the far face.
    ink = mixture(3.32, 1.92, 0.13)
    pearl = mixture(0.41, 0.19)
    for x, y, span, bank, flex in FLOCK:
        if span < 8:
            continue
        for side in (-1, 1):
            primary = [(0.73, -0.824 * flex, 0.06), (0.87, -0.57 * flex, 1), (1, -0.25 * flex + 0.02, 0.03)]
            stroke(
                sheet,
                0.042 * span,
                ink,
                *(wing_position(x, y, span, bank, side * a, b, p) for a, b, p in primary),
                speed=215,
            )
            if span < 25:
                continue
            underwing = [(0.03, 0.032, 0.05), (0.31, -0.5 * flex + 0.041, 0.93), (0.62, -flex + 0.025, 0.03)]
            stroke(
                sheet,
                1.17,
                pearl,
                *(wing_position(x, y, span, bank, side * a, b, p) for a, b, p in underwing),
                speed=215,
            )
            stroke(
                sheet,
                0.61,
                ink,
                wing_position(x, y, span, bank, side * 0.84, -0.11, 0.88),
                wing_position(x, y, span, bank, side * 0.94, 0, 0.02),
                speed=160,
            )
        if span > 25:
            for width, colour, segment in (
                (1.41, mixture(0.01, 0.31, 0, 0.95), [(0, -0.3, 0.89), (0.01, -0.19, 0.1)]),
                (0.62, ink, [(0, -0.277, 0.62), (-0.002, -0.38, 0.01)]),
                (1, pearl, [(0.04, -0.12, 0.08), (0.04, 0.03, 0.88), (0.02, 0.21, 0.1)]),
                (0.55, ink, [(-0.035, -0.267, 0.02), (0.0, -0.281, 0.72), (0.03, -0.267, 0.01)]),
            ):
                stroke(sheet, width, colour, *(wing_position(x, y, span, bank, *p) for p in segment), speed=135)
    # In open air the same birds turn grey against the light.
    for x, y, span, bank, flex in (
        (43, 280, 11, -23, -0.07),
        (77, 244, 6, 26, -0.22),
        (65, 250, 4, -18, 0.33),
        (104, 186, 7, -43, 0.37),
        (101, 164, 4, 11, 0.49),
        (88, 177, 4.8, -20, 0.16),
        (286, 193, 10, 43, 0.34),
        (292, 177, 4, 14, 0.31),
        (311, 171, 4.1, -9, -0.26),
        (250, 155, 5, -26, 0.51),
        (260, 161, 3, 27, 0.34),
        (132, 58, 4, -21, 0.28),
        (119, 54, 2.8, 14, 0.36),
        (149, 42, 3, 21, 0.55),
        (112, 65, 3, -12, 0.59),
        (100, 55, 2.1, -6, 0.38),
    ):
        shadow = mixture(1.7, 0.89) if span < 5 else ink
        for side in (-1, 1):
            wing = [(0, 0, 0.57), (0.43, -0.8 * flex, 1), (0.64, -flex, 0.61), (1, -0.4 * flex, 0.01)]
            stroke(
                sheet,
                0.077 * span,
                shadow,
                *(wing_position(x, y, span, bank, side * a, b, p) for a, b, p in wing),
                speed=135,
            )


def tide(sheet: Sheet) -> None:
    generator = random.Random(SEED + 7)
    pewter = mixture(0.64, 0.26, 0.028)
    foam = {"opaque_white": 4.9}
    jade = mixture(0.63, 0.29, 0.66)
    for x, y, length, strength in (
        (80, 394, 26, 1.4),
        (85, 393, 18, 1.6),
        (114, 404, 33, 2.1),
        (129, 410, 14, 0.84),
        (168, 410, 30, 1.46),
        (182, 413, 24, 1.48),
        (204, 418, 21, 2),
        (207, 424, 12, 0.58),
        (246, 407, 29, 1.28),
        (260, 406, 31, 1.9),
        (303, 394, 12, 1.88),
        (296, 396, 22, 1.74),
        (70, 404, 15, 0.7),
        (81, 408, 30, 1.1),
        (310, 400, 16, 0.63),
        (283, 402, 16, 1.2),
    ):
        stroke(
            sheet,
            strength,
            foam,
            (x - 0.36 * length, y + generator.uniform(-2, 3), 0.01),
            (x - 4, y, 0.91),
            (x + 0.21 * length, y + generator.uniform(-2, 2), 0.81),
            (x + 0.63 * length, y + generator.uniform(-2, 2), 0.02),
            water=0.91,
            speed=213,
        )
    for x, y, length, radius in (
        (34, 87, 31, 0.54),
        (13, 92, 25, 0.52),
        (57, 95, 22, 0.54),
        (5, 104, 24, 0.68),
        (39, 111, 11, 0.65),
        (54, 116, 46, 0.92),
        (16, 124, 23, 0.78),
        (0, 129, 53, 1.2),
        (69, 142, 35, 0.53),
        (36, 185, 63, 1.7),
        (295, 225, 38, 1),
        (332, 258, 33, 0.67),
        (347, 310, 22, 1.38),
        (32, 296, 22, 1.4),
        (-3, 317, 63, 1.7),
        (70, 334, 30, 0.82),
        (38, 382, 56, 1.5),
        (60, 419, 48, 1.4),
        (132, 443, 87, 2.3),
        (177, 447, 27, 1),
        (298, 442, 74, 2.6),
        (325, 491, 37, 2.9),
        (207, 479, 67, 1.7),
        (218, 484, 27, 1),
        (238, 526, 89, 2.6),
        (252, 533, 56, 2.1),
        (289, 512, 42, 0.91),
    ):
        rise = generator.uniform(-0.063, 0.055) * length
        colour = mixture(0.28, 0.09) if y < 128 else pewter if y < 320 else jade
        stroke(
            sheet,
            radius,
            colour,
            (x, y, 0.04),
            (x + length * 0.25, y + rise * 0.32, 0.73),
            (x + length * 0.62, y + rise - radius, 0.53),
            (x + length, y + rise, 0.02),
            water=0.84,
        )
        if generator.random() < 0.59:
            stroke(
                sheet,
                radius * 0.63,
                foam,
                (x + length * 0.39, y + 2, 0.12),
                (x + length * 0.64, y + 2 + rise, 0.79),
                (x + length * 0.92, y + rise + 1, 0.04),
                water=0.84,
            )


def pinnacles(sheet: Sheet) -> None:
    # A ragged cap and an isolated spur standing in the water.
    # The two spires at the right edge are part of the stack itself.
    oxide = mixture(0.12, 1.34, 0, 0.63)
    red = mixture(0.41, 1.1)
    basalt = mixture(1.62, 0.91, 0.07)
    shadow = mixture(2.33, 1.31, 0.16)
    ochre = {"opaque_white": 1.72, "hansa_yellow": 0.53, "burnt_sienna": 0.37}
    for width, colour, path in (
        (5, oxide, [(140, 114, 0.01), (138, 93, 0.55), (145, 84, 0.94), (148, 78, 0.07)]),
        (3, red, [(148, 82, 0.04), (149, 93, 0.93), (146, 113, 0.87), (138, 130, 0.02)]),
        (4.5, oxide, [(153, 91, 0.02), (166, 80, 0.85), (171, 69, 0.91), (186, 67, 0.18)]),
        (4.3, basalt, [(172, 71, 0.96), (185, 66, 0.63), (207, 68, 0.54), (223, 75, 0.06)]),
        (9, basalt, [(185, 67, 0.08), (179, 72, 0.61), (183, 91, 0.79), (177, 108, 0.05)]),
        (6, red, [(164, 78, 0), (171, 75, 0.93), (175, 84, 0.56), (172, 105, 0)]),
        (3.7, shadow, [(202, 68, 0.38), (214, 70, 0.71), (220, 79, 1), (215, 98, 0.03)]),
        (5.4, basalt, [(226, 96, 0.04), (233, 93, 0.71), (240, 99, 0.71), (233, 117, 0.09)]),
        (4, red, [(112, 188, 0), (115, 159, 0.76), (112, 154, 0.67), (126, 147, 0.03)]),
        (5, oxide, [(113, 161, 0), (117, 151, 0.92), (137, 147, 0.92), (148, 137, 0.06)]),
        (6.2, basalt, [(227, 186, 0.77), (239, 179, 0.85), (245, 200, 0.89), (231, 217, 0.6)]),
        (8, basalt, [(236, 182, 0.15), (237, 197, 0.96), (231, 212, 0.59)]),
        (6, basalt, [(178, 156, 0.12), (187, 127, 0.78), (194, 112, 0.05)]),
        (5, red, [(139, 146, 0.36), (131, 153, 0.89), (124, 182, 0.72), (119, 195, 0.09)]),
        (6, red, [(241, 241, 0.06), (254, 231, 0.7), (256, 212, 0.37), (260, 208, 0.04)]),
        (7, basalt, [(261, 210, 0.31), (262, 237, 0.92), (252, 251, 0.96), (246, 286, 0.78)]),
        (5, basalt, [(250, 227, 0.03), (245, 251, 0.97), (258, 280, 0.36), (266, 316, 0.08)]),
        (6, shadow, [(265, 232, 0.02), (262, 260, 0.63), (264, 280, 0.85), (252, 323, 0.03)]),
        (7, basalt, [(252, 249, 0.27), (257, 268, 0.86), (259, 287, 0.96), (252, 309, 0.12)]),
        (4.5, oxide, [(54, 297, 0.04), (51, 313, 0.75), (45, 318, 0.82), (43, 337, 0.68), (35, 347, 0)]),
        (6, basalt, [(57, 296, 0.05), (59, 301, 0.59), (57, 326, 0.95), (62, 343, 0.8), (72, 347, 0)]),
        (8, shadow, [(48, 315, 0.06), (52, 321, 0.8), (50, 338, 1), (50, 345, 0.89)]),
        (4.6, shadow, [(30, 349, 0), (46, 345, 0.97), (67, 346, 0.71), (81, 348, 0.03)]),
        (3.6, basalt, [(61, 328, 0.06), (66, 331, 0.73), (66, 344, 0.91), (75, 347, 0.1)]),
        (2.5, ochre, [(42, 336, 0.21), (45, 320, 0.76), (54, 301, 0.02)]),
        (3, basalt, [(17, 351, 0.01), (21, 347, 0.78), (25, 349, 0.73), (33, 349, 0)]),
    ):
        stroke(sheet, width, colour, *path, water=0.92, smooth=False, speed=295)
    stroke(sheet, 3, mixture(0.68, 0.24, 0.11), (42, 351, 0.06), (66, 351, 0.94), (84, 350, 0.07))
    stroke(sheet, 1.1, {"opaque_white": 3.2}, (15, 349, 0.08), (14, 351, 0.76), (35, 353, 0.71), (55, 353, 0.04))


def sea_grass(sheet: Sheet) -> None:
    straw = {"opaque_white": 2.36, "hansa_yellow": 0.68, "burnt_sienna": 0.22}
    olive = mixture(0.46, 0.65, 0.15, 1.14)
    sand = {"opaque_white": 1.09, "burnt_sienna": 0.59, "hansa_yellow": 0.48}
    stroke(sheet, 5, sand, (0, 435, 0.8), (22, 439, 0.77), (57, 459, 0.18), (82, 464, 0.02), water=0.79)
    stroke(sheet, 7, straw, (4, 452, 0.38), (29, 452, 0.81), (68, 466, 0.82), (123, 495, 0.02), water=0.59, angle=71)
    stroke(sheet, 5, olive, (2, 458, 0.91), (16, 453, 0.66), (32, 454, 0.91), (61, 462, 0.16), water=0.74)
    stroke(sheet, 3, sand, (89, 478, 0.06), (103, 486, 0.9), (127, 491, 0.64), (157, 519, 0.01), water=0.81)
    generator = random.Random(SEED + 4)
    for x, y, size in ((12, 445, 28), (21, 443, 20), (50, 462, 34), (68, 469, 18), (115, 494, 14)):
        for index in range(6):
            height = generator.uniform(0.33, 1.15) * size
            start, end = x + generator.uniform(-6, 6), x + generator.uniform(-7, height)
            tint = (olive, sand, straw)[index % 3]
            stroke(
                sheet,
                generator.uniform(0.43, 1.7),
                tint,
                (start, y + 1, 0.86),
                (start + (end - start) * 0.38, y - height * 0.65, 0.5),
                (end, y - height, 0.03),
                water=0.82,
                brush="designer",
                speed=216,
            )


def fractures(sheet: Sheet) -> None:
    blue = mixture(1.78, 0.86, 0.08)
    brown = mixture(0.71, 1.27)
    # Fine angular faults laid when the broad planes have gone dry.
    for width, tint, path in (
        (1.2, blue, [(224, 96, 0.04), (219, 111, 0.82), (223, 120, 0.84), (217, 140, 0)]),
        (1.4, blue, [(187, 108, 0.05), (176, 120, 0.88), (177, 135, 0.61), (171, 150, 0.03)]),
        (0.8, brown, [(122, 158, 0.04), (133, 165, 0.74), (146, 160, 0.51), (158, 167, 0.09)]),
        (1.1, brown, [(146, 134, 0.04), (138, 150, 0.77), (140, 159, 0.62), (135, 164, 0.03)]),
        (0.7, blue, [(146, 184, 0.07), (155, 192, 0.67), (191, 197, 0.83), (197, 204, 0.13)]),
        (1.4, brown, [(151, 161, 0.04), (138, 183, 0.67), (130, 205, 0.81), (133, 214, 0.06)]),
        (1.9, blue, [(228, 214, 0.06), (221, 221, 0.58), (224, 249, 0.82), (219, 269, 0.04)]),
        (0.82, blue, [(252, 282, 0.04), (246, 286, 0.71), (210, 295, 0.42), (206, 299, 0.01)]),
        (1.1, blue, [(244, 252, 0.05), (238, 273, 0.71), (241, 285, 0.86), (237, 302, 0.05)]),
        (1.5, blue, [(161, 323, 0.07), (163, 345, 0.64), (150, 361, 0.84), (148, 373, 0.02)]),
        (0.94, brown, [(126, 306, 0.12), (119, 323, 0.82), (120, 337, 0.43), (110, 355, 0.06)]),
    ):
        stroke(sheet, width, tint, *path, water=0.82, smooth=False, speed=295)


def distant_spire(sheet: Sheet) -> None:
    # Turn the planes of the smaller rock in front of the last glint on the water.
    amber = mixture(0.16, 1.29, 0, 0.64)
    slate = mixture(1.36, 0.72, 0.08)
    for radius, paint, path in (
        (4.7, slate, [(58, 299, 0.05), (55, 315, 0.9), (56, 323, 0.98), (52, 337, 0.45), (56, 345, 0.03)]),
        (3.8, amber, [(53, 301, 0.02), (50, 312, 0.35), (44, 317, 0.91), (43, 328, 0.71), (39, 339, 0.01)]),
        (4.1, mixture(1.69, 1.02), [(51, 310, 0.04), (49, 319, 0.91), (50, 328, 0.72), (46, 339, 0.03)]),
        (2.1, slate, [(61, 323, 0.02), (59, 331, 0.8), (63, 340, 0.69), (72, 346, 0.02)]),
    ):
        stroke(sheet, radius, paint, *path, water=0.85, smooth=False, speed=290)
    sheet.dry()
    sheet.end_pass("distant_spire")
    # The joints run obliquely across the lit shelf, as on the nearer cliff.
    sheet.pen(8, mixture(0.36, 0.64), [(163, 1268, 0.02), (166, 1279, 0.98), (164, 1289, 0.02)], smooth=False)
    sheet.pen(
        8,
        mixture(0.56, 0.38),
        [(201, 1234, 0.01), (195, 1259, 0.54), (183, 1279, 1), (185, 1293, 0.39), (176, 1318, 0.01)],
        smooth=False,
    )
    sheet.pen(6, mixture(0.46, 0.27), [(184, 1290, 0.04), (206, 1278, 0.89), (215, 1253, 0.01)], smooth=False)
    sheet.end_pass("rock_joints")


def compose(sheet: Sheet) -> None:
    sunlit_planes(sheet)
    reserve_wings(sheet)
    reserve_surf(sheet)
    atmosphere(sheet)
    sheet.dry()
    sheet.unmask()
    sheet.end_pass("light")

    # Renew only the birds and foam on the dry sheet. Sunlight
    # can now warm the stone while the underpainting still shows at the foot.
    reserve_wings(sheet)
    reserve_surf(sheet)
    headlands(sheet)
    stack(sheet)
    ledge(sheet)
    sheet.dry()
    sheet.end_pass("stone")

    rock_planes(sheet)
    pinnacles(sheet)
    open_water(sheet)
    beds(sheet)
    sheet.dry()
    sheet.unmask()
    sheet.end_pass("strata")

    shelf_lights(sheet)
    fractures(sheet)
    flock(sheet)
    tide(sheet)
    sea_grass(sheet)
    sheet.dry()
    sheet.end_pass("gannets")
    distant_spire(sheet)
