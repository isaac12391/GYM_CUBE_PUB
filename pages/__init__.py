from pages.complete import CompletePage
from pages.create_workout import CreateWorkoutPage
from pages.edit_exercise import EditExercisePage
from pages.exercises import ExercisesPage
from pages.exercise_complete import ExerciseCompletePage
from pages.history import HistoryPage
from pages.home import HomePage
from pages.progress import ProgressPage
from pages.rest import RestPage
from pages.settings import BodyWeightPage, SettingsPage, SystemSettingsPage
from pages.supersets import SupersetMembersPage, SupersetPlansPage, SupersetsPage
from pages.workout import HistorySetPage, WorkoutPage
from pages.workout_builder import WorkoutBuilderPage
from pages.workouts import WorkoutsPage
from pages.wifi import WifiPage
from pages.updates import UpdatesPage


def create_pages(app):
    return {
        "home": HomePage(app),
        "create_workout": CreateWorkoutPage(app),
        "workout_builder": WorkoutBuilderPage(app),
        "edit_exercise": EditExercisePage(app),
        "workouts": WorkoutsPage(app),
        "exercises": ExercisesPage(app),
        "workout": WorkoutPage(app),
        "history_set": HistorySetPage(app),
        "rest": RestPage(app),
        "exercise_complete": ExerciseCompletePage(app),
        "progress": ProgressPage(app),
        "history": HistoryPage(app),
        "settings": SettingsPage(app),
        "wifi": WifiPage(app),
        "updates": UpdatesPage(app),
        "system_settings": SystemSettingsPage(app),
        "body_weight": BodyWeightPage(app),
        "superset_plans": SupersetPlansPage(app),
        "supersets": SupersetsPage(app),
        "superset_members": SupersetMembersPage(app),
        "complete": CompletePage(app),
    }
