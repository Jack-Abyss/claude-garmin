"""Synthetic workouts and catalog shared by the tests (no personal data)."""

CATALOG = {
    "PULL_UP": {"BAND_ASSISTED_PULL_UP", "PULL_UP", "LAT_PULLDOWN"},
    "PLANK": {"PLANK", "SIDE_PLANK", "PLANK_PIKES"},
    "ROW": {"SEATED_CABLE_ROW"},
    "WARM_UP": {"STRETCH_QUAD"},
    "SQUAT": {"BODY_WEIGHT_WALL_SQUAT", "AIR_SQUAT"},
    "LUNGE": {"LUNGE"},
    "CRUNCH": {"DUP_NAME"},
    "CURL": {"DUP_NAME"},  # same name in two categories
}


def swim_steps():
    return [
        {"type": "warmup", "distance": 300, "description": "300 easy"},
        {"rest": 30},
        {"repeat": 4, "steps": [{"distance": 100, "description": "on 2:00"}, {"rest": 15}]},
        {"rest": 45, "description": "longer rest"},
        {"repeat": 4, "steps": [{"distance": 100, "description": "on 2:00"}, {"rest": 15}]},
        {"type": "cooldown", "distance": 200, "stroke": "any"},
    ]
