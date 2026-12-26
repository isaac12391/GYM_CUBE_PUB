"""SQLite storage, compatible with existing gym_logger.db files."""

import json
import math
import sqlite3
from datetime import datetime
from itertools import groupby

from config import DATABASE, PLANS, Exercise
from progression import WorkoutAward, workout_xp


KG_PER_LB = 0.45359237


def convert_weight(value, source_unit, target_unit):
    if source_unit not in (None, "kg", "lb") or target_unit not in ("kg", "lb"):
        raise ValueError("Unknown weight unit")
    if (source_unit or "kg") == target_unit:
        return value
    kg = value * KG_PER_LB if source_unit == "lb" else value
    return kg / KG_PER_LB if target_unit == "lb" else kg


class GymDatabase:
    def __init__(self, path=DATABASE):
        self._connection = sqlite3.connect(path)
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions(
                id INTEGER PRIMARY KEY,
                workout TEXT,
                started TEXT,
                finished TEXT,
                seconds INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS sets(
                id INTEGER PRIMARY KEY,
                session_id INTEGER,
                exercise TEXT,
                set_no INTEGER,
                weight REAL,
                reps INTEGER,
                created TEXT,
                weight_unit TEXT
            );
            CREATE TABLE IF NOT EXISTS superset_members(
                workout TEXT NOT NULL,
                group_no INTEGER NOT NULL,
                position INTEGER NOT NULL,
                exercise TEXT NOT NULL,
                PRIMARY KEY(workout, exercise),
                UNIQUE(workout, group_no, position)
            );
            CREATE TABLE IF NOT EXISTS workouts(
                name TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS workout_exercises(
                workout TEXT NOT NULL,
                position INTEGER NOT NULL,
                name TEXT NOT NULL,
                sets INTEGER NOT NULL,
                low INTEGER NOT NULL,
                high INTEGER NOT NULL,
                kind TEXT NOT NULL,
                rest INTEGER NOT NULL,
                PRIMARY KEY(workout, position),
                UNIQUE(workout, name)
            );
            CREATE TABLE IF NOT EXISTS session_workout_data(
                session_id INTEGER PRIMARY KEY,
                data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS migrations(name TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS settings(
                name TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS experience_awards(
                id INTEGER PRIMARY KEY,
                session_id INTEGER UNIQUE,
                xp INTEGER NOT NULL,
                volume_kg REAL NOT NULL
            );
            """
        )
        with self._connection:
            columns = {row[1] for row in self._connection.execute("PRAGMA table_info(sets)")}
            if "weight_unit" not in columns:
                self._connection.execute("ALTER TABLE sets ADD COLUMN weight_unit TEXT")
            migrated = self._connection.execute(
                "SELECT 1 FROM migrations WHERE name = ?", ("custom_workouts",)
            ).fetchone()
            if not migrated:
                placeholders = ",".join("?" for _ in PLANS)
                self._connection.execute(
                    f"DELETE FROM sets WHERE session_id IN (SELECT id FROM sessions "
                    f"WHERE finished IS NULL AND workout IN ({placeholders}))",
                    tuple(PLANS),
                )
                self._connection.execute(
                    f"DELETE FROM sessions WHERE finished IS NULL "
                    f"AND workout IN ({placeholders})", tuple(PLANS),
                )
                self._connection.execute(
                    f"DELETE FROM superset_members WHERE workout IN ({placeholders})",
                    tuple(PLANS),
                )
                self._connection.execute(
                    "INSERT INTO migrations(name) VALUES (?)", ("custom_workouts",)
                )

    def font_size(self):
        row = self._connection.execute(
            "SELECT value FROM settings WHERE name = ?", ("font_size",)
        ).fetchone()
        return row[0] if row else "Medium"

    def set_font_size(self, size):
        with self._connection:
            self._connection.execute(
                "INSERT OR REPLACE INTO settings(name, value) VALUES (?, ?)",
                ("font_size", size),
            )

    def unit(self):
        row = self._connection.execute(
            "SELECT value FROM settings WHERE name = ?", ("unit",)
        ).fetchone()
        unit = row[0] if row else "kg"
        if unit not in ("kg", "lb"):
            raise ValueError(f"Unknown saved weight unit: {unit}")
        return unit

    def set_unit(self, unit):
        if unit not in ("kg", "lb"):
            raise ValueError(f"Unknown weight unit: {unit}")
        with self._connection:
            self._connection.execute(
                "INSERT OR REPLACE INTO settings(name, value) VALUES (?, ?)", ("unit", unit)
            )

    def body_weight(self, unit="kg"):
        row = self._connection.execute(
            "SELECT value FROM settings WHERE name = ?", ("body_weight_kg",)
        ).fetchone()
        if row is None:
            return None
        weight = float(row[0])
        if not math.isfinite(weight) or weight <= 0:
            raise ValueError("Invalid saved body weight")
        return convert_weight(weight, "kg", unit)

    def set_body_weight(self, weight, unit):
        if not math.isfinite(weight) or weight <= 0:
            raise ValueError("Body weight must be positive and finite")
        kg = convert_weight(weight, unit, "kg")
        with self._connection:
            self._connection.execute(
                "INSERT OR REPLACE INTO settings(name, value) VALUES (?, ?)",
                ("body_weight_kg", str(kg)),
            )

    def rest_length(self):
        row = self._connection.execute(
            "SELECT value FROM settings WHERE name = ?", ("rest_length",)
        ).fetchone()
        rest = int(row[0]) if row else 120
        if rest not in (60, 120, 180):
            raise ValueError(f"Unknown saved rest length: {rest}")
        return rest

    def set_rest_length(self, rest):
        if rest not in (60, 120, 180):
            raise ValueError(f"Unknown rest length: {rest}")
        with self._connection:
            self._connection.execute(
                "INSERT OR REPLACE INTO settings(name, value) VALUES (?, ?)",
                ("rest_length", str(rest)),
            )

    def clear_workouts_and_sessions(self):
        with self._connection:
            for table in ("experience_awards", "sets", "session_workout_data", "sessions",
                          "superset_members", "workout_exercises", "workouts"):
                self._connection.execute(f"DELETE FROM {table}")

    @staticmethod
    def _weight_expression(unit, alias=""):
        if unit not in ("kg", "lb"):
            raise ValueError(f"Unknown weight unit: {unit}")
        prefix = f"{alias}." if alias else ""
        if unit == "lb":
            return (f"(CASE WHEN {prefix}weight_unit = 'lb' THEN {prefix}weight "
                    f"ELSE {prefix}weight / {KG_PER_LB} END)")
        return (f"(CASE WHEN {prefix}weight_unit = 'lb' "
                f"THEN {prefix}weight * {KG_PER_LB} ELSE {prefix}weight END)")

    def workout_names(self):
        return [row[0] for row in self._connection.execute(
            "SELECT name FROM workouts ORDER BY name COLLATE NOCASE"
        )]

    def workout_exercises(self, workout):
        return [
            (Exercise(name, sets, low, high, kind), rest)
            for name, sets, low, high, kind, rest in self._connection.execute(
                "SELECT name, sets, low, high, kind, rest FROM workout_exercises "
                "WHERE workout = ? ORDER BY position", (workout,)
            )
        ]

    def save_workout(self, name, exercises, groups):
        if not name or not exercises:
            raise ValueError("A workout needs a name and at least one exercise")
        names = [exercise.name for exercise in exercises]
        if len(set(names)) != len(names):
            raise ValueError("Each exercise can appear only once")
        for exercise in exercises:
            if (exercise.sets < 1 or exercise.low < 1 or exercise.high < exercise.low
                    or exercise.rest < 0 or exercise.kind not in ("weight_reps", "reps_only")):
                raise ValueError(f"Invalid exercise: {exercise.name}")
        self._validate_supersets(names, groups)
        with self._connection:
            self._connection.execute("INSERT OR IGNORE INTO workouts(name) VALUES (?)", (name,))
            self._connection.execute("DELETE FROM workout_exercises WHERE workout = ?", (name,))
            self._connection.executemany(
                "INSERT INTO workout_exercises(workout, position, name, sets, low, high, kind, rest) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(name, position, e.name, e.sets, e.low, e.high, e.kind, e.rest)
                 for position, e in enumerate(exercises)],
            )
            self._write_supersets(name, groups)

    def delete_workout(self, name):
        with self._connection:
            self._connection.execute("DELETE FROM superset_members WHERE workout = ?", (name,))
            self._connection.execute("DELETE FROM workout_exercises WHERE workout = ?", (name,))
            self._connection.execute("DELETE FROM workouts WHERE name = ?", (name,))

    @staticmethod
    def _validate_supersets(names, groups):
        allowed = set(names)
        seen = set()
        for group in groups:
            if len(group) < 2:
                raise ValueError("A superset needs at least two exercises")
            for name in group:
                if name not in allowed or name in seen:
                    raise ValueError(f"Invalid or duplicate superset exercise: {name}")
                seen.add(name)

    def supersets(self, workout):
        rows = self._connection.execute(
            "SELECT group_no, exercise FROM superset_members "
            "WHERE workout = ? ORDER BY group_no, position", (workout,),
        ).fetchall()
        return [
            [row[1] for row in members]
            for _, members in groupby(rows, key=lambda row: row[0])
        ]

    def save_supersets(self, workout, groups):
        if workout not in self.workout_names():
            raise ValueError(f"Unknown workout: {workout}")
        self._validate_supersets(
            [exercise.name for exercise, _ in self.workout_exercises(workout)], groups
        )
        with self._connection:
            self._write_supersets(workout, groups)

    def _write_supersets(self, workout, groups):
        self._connection.execute(
            "DELETE FROM superset_members WHERE workout = ?", (workout,)
        )
        self._connection.executemany(
            "INSERT INTO superset_members(workout, group_no, position, exercise) "
            "VALUES (?, ?, ?, ?)",
            [(workout, number, position, name)
             for number, group in enumerate(groups)
             for position, name in enumerate(group)],
        )

    def start_session(self, workout, exercises=None, groups=None):
        with self._connection:
            cursor = self._connection.execute(
                "INSERT INTO sessions(workout, started) VALUES (?, ?)",
                (workout, datetime.now().isoformat(timespec="seconds")),
            )
            if exercises is not None:
                data = {"exercises": [[*exercise, rest] for exercise, rest in exercises],
                        "supersets": groups}
                self._connection.execute(
                    "INSERT INTO session_workout_data(session_id, data) VALUES (?, ?)",
                    (cursor.lastrowid, json.dumps(data)),
                )
        return cursor.lastrowid

    def session_workout(self, session_id):
        row = self._connection.execute(
            "SELECT data FROM session_workout_data WHERE session_id = ?", (session_id,)
        ).fetchone()
        if row is None:
            return None
        data = json.loads(row[0])
        return ([(Exercise(*item[:5]), item[5]) for item in data["exercises"]],
                data["supersets"])

    def update_session_workout(self, session_id, exercises, groups):
        data = {"exercises": [[*exercise, rest] for exercise, rest in exercises],
                "supersets": groups}
        with self._connection:
            cursor = self._connection.execute(
                "UPDATE session_workout_data SET data = ? WHERE session_id = ?",
                (json.dumps(data), session_id),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"No workout snapshot for session {session_id}")

    def save_set(self, session_id, exercise, set_no, weight, reps, unit=None):
        if unit not in (None, "kg", "lb"):
            raise ValueError(f"Unknown weight unit: {unit}")
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO sets(session_id, exercise, set_no, weight, reps, created, weight_unit)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id, exercise, set_no, weight, reps,
                    datetime.now().isoformat(timespec="seconds"), unit,
                ),
            )

    def finish_session(self, session_id, seconds):
        with self._connection:
            self._connection.execute(
                "UPDATE sessions SET finished = ?, seconds = ? WHERE id = ?",
                (datetime.now().isoformat(timespec="seconds"), seconds, session_id),
            )

    def experience(self):
        return self._connection.execute(
            "SELECT COALESCE(SUM(xp), 0) FROM experience_awards"
        ).fetchone()[0]

    def finish_session_with_experience(self, session_id, seconds):
        with self._connection:
            cursor = self._connection.execute(
                "UPDATE sessions SET finished = ?, seconds = ? "
                "WHERE id = ? AND finished IS NULL",
                (datetime.now().isoformat(timespec="seconds"), seconds, session_id),
            )
            if cursor.rowcount != 1:
                exists = self._connection.execute(
                    "SELECT 1 FROM sessions WHERE id = ?", (session_id,)
                ).fetchone()
                if exists is None:
                    raise ValueError(f"No session {session_id}")
                return None
            snapshot = self.session_workout(session_id)
            kinds = ({exercise.name: exercise.kind for exercise, _ in snapshot[0]}
                     if snapshot else {})
            catalog = {exercise.name: exercise.kind
                       for exercises in PLANS.values() for exercise in exercises}
            rows = self.session_sets(session_id, "kg")
            sets = [(name, kinds.get(name, catalog.get(name, "weight_reps")), weight, reps)
                    for name, _, weight, reps in rows]
            xp, volume = workout_xp(sets, self.body_weight())
            previous = self.experience()
            self._connection.execute(
                "INSERT INTO experience_awards(session_id, xp, volume_kg) VALUES (?, ?, ?)",
                (session_id, xp, volume),
            )
            return WorkoutAward(xp, volume, previous, previous + xp)

    def finish_unfinished_sessions(self):
        now = datetime.now()
        finished = now.isoformat(timespec="seconds")
        with self._connection:
            rows = self._connection.execute(
                "SELECT id, started FROM sessions WHERE finished IS NULL"
            ).fetchall()
            for session_id, started in rows:
                try:
                    seconds = max(
                        0, int(now.timestamp() - datetime.fromisoformat(started).timestamp())
                    )
                except (TypeError, ValueError, OSError):
                    seconds = 0
                self._connection.execute(
                    "UPDATE sessions SET finished = ?, seconds = ? "
                    "WHERE id = ? AND finished IS NULL",
                    (finished, seconds, session_id),
                )

    def cancel_session(self, session_id):
        with self._connection:
            self._connection.execute("DELETE FROM sets WHERE session_id = ?", (session_id,))
            self._connection.execute(
                "DELETE FROM session_workout_data WHERE session_id = ?", (session_id,)
            )
            self._connection.execute("DELETE FROM sessions WHERE id = ?", (session_id,))

    def delete_completed_session(self, session_id):
        with self._connection:
            cursor = self._connection.execute(
                "DELETE FROM sessions WHERE id = ? AND finished IS NOT NULL", (session_id,)
            )
            if cursor.rowcount != 1:
                raise ValueError(f"No completed session {session_id}")
            self._connection.execute(
                "UPDATE experience_awards SET session_id = NULL WHERE session_id = ?",
                (session_id,),
            )
            self._connection.execute("DELETE FROM sets WHERE session_id = ?", (session_id,))
            self._connection.execute(
                "DELETE FROM session_workout_data WHERE session_id = ?", (session_id,)
            )

    def delete_completed_session_exercise(self, session_id, exercise):
        with self._connection:
            cursor = self._connection.execute(
                "DELETE FROM sets WHERE session_id = ? AND exercise = ? "
                "AND EXISTS (SELECT 1 FROM sessions WHERE id = ? AND finished IS NOT NULL)",
                (session_id, exercise, session_id),
            )
            if cursor.rowcount == 0:
                raise ValueError(f"No recorded exercise {exercise} in completed session {session_id}")

    def unfinished_session(self):
        return self._connection.execute(
            "SELECT id, workout, started FROM sessions "
            "WHERE finished IS NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()

    def unfinished_sessions(self):
        return self._connection.execute(
            "SELECT id, workout, started FROM sessions "
            "WHERE finished IS NULL ORDER BY id DESC"
        ).fetchall()

    def session_sets(self, session_id, unit=None):
        weight = "weight" if unit is None else self._weight_expression(unit)
        return self._connection.execute(
            f"SELECT exercise, set_no, {weight}, reps FROM sets "
            "WHERE session_id = ? ORDER BY id",
            (session_id,),
        ).fetchall()

    def session_exercise_sets(self, session_id, exercise, unit):
        weight = self._weight_expression(unit)
        return self._connection.execute(
            f"SELECT id, set_no, {weight}, reps FROM sets "
            "WHERE session_id = ? AND exercise = ? ORDER BY id",
            (session_id, exercise),
        ).fetchall()

    def update_session_set(self, session_id, set_id, exercise, weight, reps, unit,
                           display_unit, *, completed=False):
        if unit not in (None, "kg", "lb"):
            raise ValueError(f"Unknown weight unit: {unit}")
        status = "IS NOT NULL" if completed else "IS NULL"
        with self._connection:
            cursor = self._connection.execute(
                "UPDATE sets SET weight = ?, reps = ?, weight_unit = ? "
                "WHERE id = ? AND session_id = ? AND exercise = ? "
                f"AND EXISTS (SELECT 1 FROM sessions WHERE id = ? AND finished {status})",
                (weight, reps, unit, set_id, session_id, exercise, session_id),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"No editable set {set_id} in session {session_id}")
            return self.session_sets(session_id, display_unit)

    def previous_exercise_sets(self, session_id, exercise, unit="kg"):
        weight = self._weight_expression(unit)
        return self._connection.execute(
            f"""
            SELECT {weight}, reps FROM sets
            WHERE exercise = ? AND session_id = (
                SELECT MAX(session_id) FROM sets
                WHERE exercise = ? AND session_id < ?
            )
            ORDER BY id
            """,
            (exercise, exercise, session_id),
        ).fetchall()

    def recent_previous_exercise_sets(self, session_id, exercise):
        rows = self._connection.execute(
            """
            SELECT weight, reps, weight_unit FROM sets
            WHERE exercise = ? AND session_id < ?
            ORDER BY id DESC LIMIT 4
            """,
            (exercise, session_id),
        ).fetchall()
        return list(reversed(rows))

    def recent_sets(self):
        return self._connection.execute(
            "SELECT exercise, weight, reps, created FROM sets ORDER BY id DESC LIMIT 7"
        ).fetchall()

    def workout_history(self):
        return self._connection.execute(
            """
            SELECT s.id, s.workout, s.started, s.finished, s.seconds,
                   COUNT(st.id), COUNT(DISTINCT st.exercise)
            FROM sessions AS s
            LEFT JOIN sets AS st ON st.session_id = s.id
            WHERE s.finished IS NOT NULL
            GROUP BY s.id
            ORDER BY s.id DESC
            """
        ).fetchall()

    def completed_workout_summaries(self, unit="kg"):
        weight = self._weight_expression(unit, "st")
        return self._connection.execute(
            f"""
            SELECT s.id, s.workout, s.started, COALESCE(s.seconds, 0),
                   COUNT(DISTINCT st.exercise), COUNT(st.id),
                   COALESCE(SUM({weight} * st.reps), 0)
            FROM sessions AS s
            LEFT JOIN sets AS st ON st.session_id = s.id
            WHERE s.finished IS NOT NULL
            GROUP BY s.id
            ORDER BY s.id DESC
            """
        ).fetchall()

    def completed_exercise_metrics(self, exercise, through_session_id, unit="kg"):
        weight = self._weight_expression(unit, "st")
        return self._connection.execute(
            f"""
            SELECT s.id, SUM({weight} * st.reps), MAX({weight})
            FROM sessions AS s
            JOIN sets AS st ON st.session_id = s.id
            WHERE s.finished IS NOT NULL AND s.id <= ? AND st.exercise = ?
            GROUP BY s.id
            ORDER BY s.id
            """,
            (through_session_id, exercise),
        ).fetchall()

    def session_exercises(self, session_id, unit="kg"):
        weight = self._weight_expression(unit)
        return self._connection.execute(
            f"""
            SELECT exercise, COUNT(*), AVG({weight}), MAX({weight}),
                   SUM({weight} * reps)
            FROM sets
            WHERE session_id = ?
            GROUP BY exercise
            ORDER BY MIN(id)
            """,
            (session_id,),
        ).fetchall()

    def exercise_names(self):
        return [
            row[0]
            for row in self._connection.execute(
                "SELECT DISTINCT exercise FROM sets ORDER BY exercise COLLATE NOCASE"
            ).fetchall()
        ]

    def exercise_history(self, exercise, unit="kg"):
        weight = self._weight_expression(unit, "st")
        return self._connection.execute(
            f"""
            SELECT s.id, s.workout, s.started, COUNT(st.id), MAX({weight}),
                   MAX({weight} * (1 + st.reps / 30.0)),
                   SUM({weight} * st.reps)
            FROM sets AS st
            JOIN sessions AS s ON s.id = st.session_id
            WHERE st.exercise = ?
            GROUP BY s.id
            ORDER BY s.id
            """,
            (exercise,),
        ).fetchall()

    def progress(self, unit="kg"):
        weight = self._weight_expression(unit)
        sessions = self._connection.execute(
            "SELECT COUNT(*) FROM sessions WHERE finished IS NOT NULL"
        ).fetchone()[0]
        sets = self._connection.execute("SELECT COUNT(*) FROM sets").fetchone()[0]
        volume = self._connection.execute(
            f"SELECT COALESCE(SUM({weight} * reps), 0) FROM sets"
        ).fetchone()[0]
        return sessions, sets, volume

    def close(self):
        self._connection.close()
