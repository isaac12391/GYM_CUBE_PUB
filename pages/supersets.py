from pages.settings import SettingsListPage


class SupersetPlansPage(SettingsListPage):
    title = "EDIT SUPERSETS"
    back_page = "system_settings"

    def items(self):
        return self.app.db.workout_names()

    def activate(self):
        if not self.items():
            self.app.inform("Supersets", "Create a workout first")
            return
        editor = self.app.pages["supersets"]
        editor.plan = self.items()[self.app.selected]
        self.app.go_to("supersets")


class SupersetsPage(SettingsListPage):
    title = "SUPERSETS"
    back_page = "superset_plans"

    def __init__(self, app):
        super().__init__(app)
        self.plan = "Push"

    @property
    def subtitle(self):
        return f"{self.plan} - changes apply next workout"

    def items(self):
        groups = self.app.db.supersets(self.plan)
        return [
            f"Remove Superset {chr(65 + index)} ({len(group)})"
            for index, group in enumerate(groups)
        ] + ["New superset", "Back"]

    def activate(self):
        groups = self.app.db.supersets(self.plan)
        selected = self.app.selected
        if selected < len(groups):
            del groups[selected]
            self.app.db.save_supersets(self.plan, groups)
            self.app.selected = min(selected, len(self.items()) - 1)
            self.app.say("Superset removed")
        elif selected == len(groups):
            picker = self.app.pages["superset_members"]
            picker.plan = self.plan
            picker.chosen = set()
            self.app.go_to("superset_members")
        else:
            self.app.go_to(self.back_page)


class SupersetMembersPage(SettingsListPage):
    title = "NEW SUPERSET"
    subtitle = "Toggle exercises, then Save (2+)"
    back_page = "supersets"

    def __init__(self, app):
        super().__init__(app)
        self.plan = "Push"
        self.chosen = set()

    def available(self):
        used = {name for group in self.app.db.supersets(self.plan) for name in group}
        return [exercise.name for exercise, _ in self.app.db.workout_exercises(self.plan)
                if exercise.name not in used]

    def items(self):
        return [
            f"[{'x' if name in self.chosen else ' '}] {name}"
            for name in self.available()
        ] + ["Save superset", "Cancel"]

    def activate(self):
        names = self.available()
        selected = self.app.selected
        if selected < len(names):
            name = names[selected]
            if name in self.chosen:
                self.chosen.remove(name)
            else:
                self.chosen.add(name)
        elif selected == len(names):
            if len(self.chosen) < 2:
                self.app.inform("Supersets", "Choose at least two exercises")
                return
            groups = self.app.db.supersets(self.plan)
            groups.append([name for name in names if name in self.chosen])
            self.app.db.save_supersets(self.plan, groups)
            self.app.go_to("supersets")
            self.app.say("Superset saved for next workout")
        else:
            self.app.go_to(self.back_page)
