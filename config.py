from pathlib import Path
from typing import Literal, NamedTuple


ExerciseType = Literal["weight_reps", "reps_only"]


class Exercise(NamedTuple):
    name: str
    sets: int
    low: int
    high: int
    kind: ExerciseType

WIDTH, HEIGHT = 320, 240
# Vertical centre shared by screen titles, header pills and the battery icon.
HEADER_CENTER_Y = 15
DATABASE = Path.home() / "gym_logger.db"

BACKGROUND = (10, 13, 19)
PANEL = (25, 30, 39)
PANEL_ALT = (34, 40, 51)
BLUE = (20, 112, 240)
LIGHT_BLUE = (65, 155, 255)
WHITE = (245, 247, 250)
MUTED = (157, 168, 184)
GREEN = (20, 185, 93)
BORDER = (57, 66, 80)
HOME_BACKGROUND = (7, 10, 12)
HOME_TILE = (20, 24, 28)
HOME_BLUE = (13, 33, 48)

PLANS = {
    "Push": [
        Exercise("Bench Press", 4, 8, 10, "weight_reps"),
        Exercise("Incline Dumbbell Press", 3, 8, 12, "weight_reps"),
        Exercise("Shoulder Press", 3, 8, 12, "weight_reps"),
        Exercise("Lateral Raises", 3, 12, 15, "weight_reps"),
        Exercise("Triceps Pushdown", 3, 10, 15, "weight_reps"),
        Exercise("Triceps Pull Downs", 3, 10, 15, "weight_reps"),
        Exercise("Skull Crushers", 3, 8, 12, "weight_reps"),
        Exercise("Dips (with weight)", 3, 6, 12, "weight_reps"),
        Exercise("Chest Machine Plates", 3, 8, 12, "weight_reps"),
        Exercise("Chest Machine", 3, 8, 12, "weight_reps"),
        Exercise("Dumbbell Bench Press", 3, 8, 12, "weight_reps"),
        Exercise("Decline Bench Press", 3, 8, 12, "weight_reps"),
        Exercise("Chest Press Machine", 3, 8, 12, "weight_reps"),
        Exercise("Dumbbell Fly", 3, 10, 15, "weight_reps"),
        Exercise("Cable Fly", 3, 10, 15, "weight_reps"),
        Exercise("Pec Deck", 3, 10, 15, "weight_reps"),
        Exercise("Push Up", 3, 8, 15, "reps_only"),
        Exercise("Chest Dip", 3, 6, 12, "reps_only"),
        Exercise("Dumbbell Shoulder Press", 3, 8, 12, "weight_reps"),
        Exercise("Arnold Press", 3, 8, 12, "weight_reps"),
        Exercise("Front Raise", 3, 10, 15, "weight_reps"),
        Exercise("Overhead Triceps Extension", 3, 10, 15, "weight_reps"),
        Exercise("Skull Crusher", 3, 8, 12, "weight_reps"),
        Exercise("Close Grip Bench Press", 3, 8, 12, "weight_reps"),
        Exercise("Triceps Kickback", 3, 10, 15, "weight_reps"),
        Exercise("Triceps Dip", 3, 8, 12, "reps_only"),
    ],
    "Pull": [
        Exercise("Lat Pulldown", 4, 8, 12, "weight_reps"),
        Exercise("Seated Cable Row", 3, 8, 12, "weight_reps"),
        Exercise("Face Pull", 3, 12, 15, "weight_reps"),
        Exercise("Dumbbell Curl", 3, 10, 12, "weight_reps"),
        Exercise("Deadlift", 3, 5, 8, "weight_reps"),
        Exercise("Barbell Row", 3, 8, 12, "weight_reps"),
        Exercise("Dumbbell Row", 3, 8, 12, "weight_reps"),
        Exercise("T-Bar Row", 3, 8, 12, "weight_reps"),
        Exercise("Machine Row", 3, 8, 12, "weight_reps"),
        Exercise("Straight Arm Pulldown", 3, 10, 15, "weight_reps"),
        Exercise("Chin Up", 3, 6, 12, "reps_only"),
        Exercise("Inverted Row", 3, 8, 12, "reps_only"),
        Exercise("Back Extension", 3, 10, 15, "reps_only"),
        Exercise("Reverse Pec Deck", 3, 12, 15, "weight_reps"),
        Exercise("Rear Delt Raise", 3, 12, 15, "weight_reps"),
        Exercise("Dumbbell Shrug", 3, 10, 15, "weight_reps"),
        Exercise("Barbell Shrug", 3, 10, 15, "weight_reps"),
        Exercise("Barbell Curl", 3, 8, 12, "weight_reps"),
        Exercise("Hammer Curl", 3, 10, 12, "weight_reps"),
        Exercise("Cable Curl", 3, 10, 15, "weight_reps"),
        Exercise("Preacher Curl", 3, 8, 12, "weight_reps"),
        Exercise("Incline Dumbbell Curl", 3, 10, 12, "weight_reps"),
        Exercise("Concentration Curl", 3, 10, 12, "weight_reps"),
        Exercise("Pullups", 3, 8, 10, "reps_only"),
    ],
    "Legs": [
        Exercise("Squat", 4, 6, 10, "weight_reps"),
        Exercise("Romanian Deadlift", 3, 8, 10, "weight_reps"),
        Exercise("Leg Press", 3, 10, 12, "weight_reps"),
        Exercise("Calf Raise", 3, 12, 15, "weight_reps"),
        Exercise("Front Squat", 3, 6, 10, "weight_reps"),
        Exercise("Goblet Squat", 3, 8, 12, "weight_reps"),
        Exercise("Hack Squat", 3, 8, 12, "weight_reps"),
        Exercise("Leg Extension", 3, 10, 15, "weight_reps"),
        Exercise("Bulgarian Split Squat", 3, 8, 12, "weight_reps"),
        Exercise("Dumbbell Lunge", 3, 8, 12, "weight_reps"),
        Exercise("Bodyweight Squat", 3, 10, 15, "reps_only"),
        Exercise("Bodyweight Lunge", 3, 8, 12, "reps_only"),
        Exercise("Leg Curl", 3, 10, 15, "weight_reps"),
        Exercise("Seated Leg Curl", 3, 10, 15, "weight_reps"),
        Exercise("Lying Leg Curl", 3, 10, 15, "weight_reps"),
        Exercise("Good Morning", 3, 8, 12, "weight_reps"),
        Exercise("Nordic Curl", 3, 5, 8, "reps_only"),
        Exercise("Barbell Hip Thrust", 3, 8, 12, "weight_reps"),
        Exercise("Cable Glute Kickback", 3, 10, 15, "weight_reps"),
        Exercise("Hip Abduction", 3, 12, 15, "weight_reps"),
        Exercise("Glute Bridge", 3, 10, 15, "reps_only"),
        Exercise("Seated Calf Raise", 3, 12, 15, "weight_reps"),
        Exercise("Standing Calf Raise", 3, 12, 15, "weight_reps"),
    ],
    "Upper Body": [
        Exercise("Overhead Press", 3, 6, 10, "weight_reps"),
        Exercise("Chest-Supported Row", 3, 8, 12, "weight_reps"),
        Exercise("Incline Bench Press", 3, 8, 12, "weight_reps"),
        Exercise("Cable Lateral Raise", 3, 12, 15, "weight_reps"),
        Exercise("Pull Up", 3, 8, 10, "reps_only"),
        Exercise("Cable Crunch", 3, 10, 15, "weight_reps"),
        Exercise("Crunch", 3, 10, 15, "reps_only"),
        Exercise("Reverse Crunch", 3, 10, 15, "reps_only"),
        Exercise("Hanging Knee Raise", 3, 8, 12, "reps_only"),
        Exercise("Hanging Leg Raise", 3, 8, 12, "reps_only"),
        Exercise("Sit Up", 3, 10, 15, "reps_only"),
        Exercise("Bicycle Crunch", 3, 10, 15, "reps_only"),
        Exercise("Dead Bug", 3, 8, 12, "reps_only"),
    ],
}
