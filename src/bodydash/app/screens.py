"""All menu screens.

Flow (PRD): splash -> camera/AI init -> profile select -> menu.
Every screen is a node under ``aspect2d`` that the app shows or hides; no
screen owns game state, they only call back into the application.
"""

from __future__ import annotations

import logging

from direct.gui.OnscreenImage import OnscreenImage
from direct.gui.DirectGui import DirectWaitBar
from panda3d.core import TextNode, TransparencyAttrib

from ..core.levels import CAMPAIGN
from ..data.config import CAMERA_PREVIEW_CORNERS, CAMERA_PREVIEW_SIZES
from . import widgets as W
from .camera_view import CameraView
from .panda_paths import panda_path

log = logging.getLogger(__name__)


class Screen:
    """Base class: build once, then show/hide."""

    name = "screen"

    def __init__(self, app) -> None:
        self.app = app
        self.base = app
        self.root = app.aspect2d.attachNewNode(self.name)
        self.root.hide()
        self.widgets: list = []
        self.build()

    # -- lifecycle -----------------------------------------------------
    def build(self) -> None:  # pragma: no cover - overridden
        ...

    def on_show(self, **kwargs) -> None:
        ...

    def on_hide(self) -> None:
        ...

    def show(self, **kwargs) -> None:
        self.on_show(**kwargs)
        self.root.show()

    def hide(self) -> None:
        self.on_hide()
        self.root.hide()

    def update(self, dt: float) -> None:
        ...

    def destroy(self) -> None:
        for widget in self.widgets:
            try:
                widget.destroy()
            except Exception:
                pass
        self.widgets.clear()
        self.root.removeNode()

    # -- helpers -------------------------------------------------------
    def track(self, widget):
        self.widgets.append(widget)
        return widget

    def clear_tracked(self, keep: int = 0) -> None:
        for widget in self.widgets[keep:]:
            try:
                widget.destroy()
            except Exception:
                pass
        del self.widgets[keep:]


# ==========================================================================
class SplashScreen(Screen):
    name = "splash"

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.04, 0.06, 0.09, 1.0))
        W.title(self.root, "BODYDASH", pos=(0, 0.30), scale=0.16, color=W.ACCENT)
        self.subtitle = W.label(
            self.root,
            "corra de verdade, jogue com o corpo",
            (0, 0.16),
            scale=0.048,
            color=W.DIM,
            align=TextNode.ACenter,
        )
        self.status = W.label(
            self.root, "Iniciando...", (0, -0.10), scale=0.05, color=W.TEXT, align=TextNode.ACenter
        )
        self.bar = self.track(
            DirectWaitBar(
                parent=self.root,
                value=0,
                range=100,
                pos=(0, 0, -0.22),
                scale=(0.55, 1, 0.35),
                barColor=W.ACCENT,
                frameColor=(0.14, 0.17, 0.22, 1.0),
            )
        )
        self.detail = W.label(
            self.root, "", (0, -0.36), scale=0.036, color=W.DIM, align=TextNode.ACenter
        )

    def set_status(self, text: str, progress: float, detail: str = "") -> None:
        W.set_text(self.status, text)
        self.bar["value"] = max(0.0, min(1.0, progress)) * 100.0
        W.set_text(self.detail, detail)


# ==========================================================================
class ProfileSelectScreen(Screen):
    name = "profile-select"

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.05, 0.07, 0.10, 1.0))
        W.title(self.root, "Perfis", pos=(0, 0.80), scale=0.10)
        self.hint = W.label(
            self.root,
            "Selecione um perfil para jogar",
            (0, 0.68),
            scale=0.045,
            color=W.DIM,
            align=TextNode.ACenter,
        )
        self.frame = self.track(
            W.scrolled(self.root, (-0.75, 0.75, -0.55, 0.30), (-0.72, 0.72, -1.4, 0.0), pos=(0, 0, 0.02))
        )
        self.track(W.button(self.root, "Novo perfil", (-0.45, -0.72), self.app.goto_profile_create, width=7.5))
        self.track(W.button(self.root, "Sair", (0.45, -0.72), self.app.quit_game, width=7.5))
        self._rows: list = []

    def on_show(self, **kwargs) -> None:
        self.refresh()

    def refresh(self) -> None:
        for row in self._rows:
            row.destroy()
        self._rows.clear()

        profiles = self.app.profiles.list()
        canvas = self.frame.getCanvas()
        y = -0.10
        for profile in profiles:
            calib = "calibrado" if profile.has_calibration() else "sem calibração"
            text = f"{profile.name}   -   {profile.weight_kg:.0f} kg, {profile.height_cm:.0f} cm, {profile.age} anos   ({calib})"
            row = W.button(
                canvas,
                text,
                (0.0, y),
                lambda p=profile: self.app.select_profile(p.id),
                width=27.0,
                scale=0.05,
                extra={"text_align": TextNode.ACenter},
            )
            self._rows.append(row)
            delete = W.button(
                canvas,
                "X",
                (0.66, y),
                lambda p=profile: self.app.confirm_delete_profile(p),
                width=1.4,
                scale=0.05,
                color=W.DANGER,
            )
            self._rows.append(delete)
            y -= 0.14

        self.frame["canvasSize"] = (-0.72, 0.72, min(-0.02, y), 0.0)
        W.set_text(
            self.hint,
            "Selecione um perfil para jogar" if profiles else "Nenhum perfil ainda. Crie o primeiro!",
        )


# ==========================================================================
class ProfileFormScreen(Screen):
    name = "profile-form"

    SEX_ITEMS = ("Não informar", "Masculino", "Feminino")
    SEX_CODES = ("O", "M", "F")

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.05, 0.07, 0.10, 1.0))
        self.heading = W.title(self.root, "Novo perfil", pos=(0, 0.78), scale=0.09)

        W.label(self.root, "Nome / apelido", (-0.60, 0.50))
        self.name_entry = self.track(W.entry(self.root, (-0.60, 0.40), width=16))

        W.label(self.root, "Peso (kg)", (-0.60, 0.24))
        self.weight_entry = self.track(W.entry(self.root, (-0.60, 0.14), width=8, initial="70"))

        W.label(self.root, "Altura (cm)", (0.10, 0.24))
        self.height_entry = self.track(W.entry(self.root, (0.10, 0.14), width=8, initial="172"))

        W.label(self.root, "Idade", (-0.60, -0.02))
        self.age_entry = self.track(W.entry(self.root, (-0.60, -0.12), width=8, initial="30"))

        W.label(self.root, "Sexo (para estimar calorias)", (0.10, -0.02))
        self.sex_menu = self.track(W.option_menu(self.root, (0.10, -0.12), list(self.SEX_ITEMS), 0))

        self.error = W.label(
            self.root, "", (0, -0.34), scale=0.042, color=W.DANGER, align=TextNode.ACenter
        )
        self.track(W.button(self.root, "Salvar", (-0.40, -0.62), self.submit, width=7.5, color=W.OK))
        self.track(W.button(self.root, "Cancelar", (0.40, -0.62), self.app.goto_profile_select, width=7.5))
        self._editing = None

    def on_show(self, profile=None, **kwargs) -> None:
        self._editing = profile
        W.set_text(self.error, "")
        W.set_text(self.heading, "Editar perfil" if profile else "Novo perfil")
        self.name_entry.enterText(profile.name if profile else "")
        self.weight_entry.enterText(f"{profile.weight_kg:.0f}" if profile else "70")
        self.height_entry.enterText(f"{profile.height_cm:.0f}" if profile else "172")
        self.age_entry.enterText(str(profile.age) if profile else "30")
        code = profile.sex if profile else "O"
        index = self.SEX_CODES.index(code) if code in self.SEX_CODES else 0
        self.sex_menu.set(index, fCommand=0)

    def submit(self) -> None:
        try:
            name = self.name_entry.get().strip()
            weight = float(self.weight_entry.get().replace(",", "."))
            height = float(self.height_entry.get().replace(",", "."))
            age = int(float(self.age_entry.get()))
            sex = self.SEX_CODES[self.sex_menu.selectedIndex]
        except (ValueError, IndexError):
            W.set_text(self.error, "Verifique os números informados.")
            return
        try:
            if self._editing is not None:
                profile = self._editing
                profile.name = name
                profile.weight_kg = weight
                profile.height_cm = height
                profile.age = age
                profile.sex = sex
                self.app.profiles.update(profile)
                self.app.reload_profile()
                self.app.goto("settings")
            else:
                created = self.app.profiles.create(name, weight, height, age, sex)
                self.app.select_profile(created.id, is_new=True)
        except ValueError as exc:
            W.set_text(self.error, str(exc))


# ==========================================================================
class CalibrationScreen(Screen):
    name = "calibration"

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.05, 0.07, 0.10, 1.0))
        W.title(self.root, "Calibração", pos=(0, 0.80), scale=0.09)
        self.prompt = W.label(
            self.root, "", (0, 0.55), scale=0.060, color=W.TEXT, align=TextNode.ACenter, wordwrap=26
        )
        self.detail = W.label(
            self.root,
            "Fique a cerca de 2,5 m da câmera, com o corpo inteiro visível.",
            (0, 0.40),
            scale=0.040,
            color=W.DIM,
            align=TextNode.ACenter,
            wordwrap=40,
        )
        self.bar = self.track(
            DirectWaitBar(
                parent=self.root,
                value=0,
                range=100,
                pos=(0, 0, 0.28),
                scale=(0.50, 1, 0.35),
                barColor=W.ACCENT,
                frameColor=(0.14, 0.17, 0.22, 1.0),
            )
        )
        self.view = CameraView(
            self.app,
            parent=self.root,
            width=0.62,
            corner=None,
            anchor=(0.0, -0.16),
            max_fps=20.0,
            show_label=False,
        )
        self.status = W.label(
            self.root, "", (0, -0.56), scale=0.042, color=W.DIM, align=TextNode.ACenter
        )
        self.track(W.button(self.root, "Pular etapa", (-0.40, -0.74), self.app.calibration_skip_stage, width=8.0))
        self.track(W.button(self.root, "Cancelar", (0.40, -0.74), self.app.calibration_cancel, width=8.0))

    def on_show(self, **kwargs) -> None:
        self.view.show()

    def on_hide(self) -> None:
        self.view.hide()

    def set_stage(self, prompt: str, progress: float, status: str) -> None:
        W.set_text(self.prompt, prompt)
        self.bar["value"] = max(0.0, min(1.0, progress)) * 100.0
        W.set_text(self.status, status)


# ==========================================================================
class CameraScreen(Screen):
    """Choose which webcam to play with, with a live preview."""

    name = "camera"

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.05, 0.07, 0.10, 0.98))
        W.title(self.root, "Câmera", pos=(0, 0.86), scale=0.080)
        W.label(
            self.root,
            "Escolha a câmera e confira o enquadramento: você precisa aparecer inteiro, "
            "da cabeça aos pés, a cerca de 2 a 3 metros.",
            (0, 0.76),
            scale=0.038,
            color=W.DIM,
            align=TextNode.ACenter,
            wordwrap=60,
        )

        self.view = CameraView(
            self.app,
            parent=self.root,
            width=0.86,
            corner=None,
            anchor=(0.52, 0.20),
            max_fps=20.0,
            show_label=False,
        )
        self.view.show()

        self.frame = self.track(
            W.scrolled(self.root, (-0.62, 0.62, -0.42, 0.42), (-0.60, 0.60, -1.4, 0.0), pos=(-0.72, 0, 0.20))
        )
        self.status = W.label(
            self.root, "", (0.52, -0.40), scale=0.036, color=W.DIM, align=TextNode.ACenter, wordwrap=44
        )
        self.hint = W.label(
            self.root, "", (-0.72, -0.40), scale=0.034, color=W.DIM, align=TextNode.ACenter, wordwrap=34
        )
        self.track(W.button(self.root, "Procurar novamente", (-0.72, -0.64), self.app.rescan_cameras, width=11.0))
        self.track(W.button(self.root, "Voltar", (0.52, -0.64), self.app.camera_back, width=9.0))
        self._rows: list = []

    # ------------------------------------------------------------------
    def on_show(self, **kwargs) -> None:
        self.view.show()
        self.refresh()

    def on_hide(self) -> None:
        self.view.hide()

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        for row in self._rows:
            row.destroy()
        self._rows.clear()

        cameras = self.app.available_cameras
        selected = self.app.settings.camera_index
        canvas = self.frame.getCanvas()
        y = -0.10

        options = [(-1, "Automática (escolher a melhor)")]
        best = None
        if cameras:
            best = max(cameras, key=lambda c: c.score())
        for camera in cameras:
            mark = "   ← melhor" if best is not None and camera.index == best.index else ""
            options.append((camera.index, f"[{camera.index}] {camera.label}{mark}"))

        for index, text in options:
            active = index == selected
            row = W.button(
                canvas,
                ("● " if active else "○ ") + text,
                (0.0, y),
                lambda i=index: self.app.choose_camera(i),
                width=25.0,
                scale=0.046,
                color=W.ACCENT if active else W.BUTTON,
                extra={"text_align": TextNode.ACenter},
            )
            self._rows.append(row)
            y -= 0.13

        self.frame["canvasSize"] = (-0.60, 0.60, min(-0.02, y), 0.0)
        if not cameras:
            W.set_text(
                self.hint,
                "Nenhuma câmera encontrada. Feche outros programas que usem a webcam "
                "e clique em Procurar novamente. Você ainda pode jogar pelo teclado.",
            )
        else:
            W.set_text(self.hint, f"{len(cameras)} câmera(s) detectada(s).")
        self.update_status()

    def update_status(self) -> None:
        W.set_text(self.status, self.app.camera_status_text())

    def update(self, dt: float) -> None:
        self.update_status()


# ==========================================================================
class MainMenuScreen(Screen):
    name = "menu"

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.05, 0.07, 0.10, 0.97))
        W.title(self.root, "BODYDASH", pos=(0, 0.76), scale=0.11, color=W.ACCENT)
        self.who = W.label(self.root, "", (0, 0.64), scale=0.048, color=W.DIM, align=TextNode.ACenter)

        options = (
            ("Jogar", self.app.start_endless),
            ("Selecionar Fase", lambda: self.app.goto("levels")),
            ("Tutorial", self.app.start_tutorial),
            ("Câmera", lambda: self.app.goto("camera")),
            ("Histórico", lambda: self.app.goto("history")),
            ("Configurações", lambda: self.app.goto("settings")),
            ("Sair", self.app.quit_game),
        )
        y = 0.44
        for text, command in options:
            self.track(W.button(self.root, text, (0.0, y), command, width=11.0))
            y -= 0.150

        self.status = W.label(
            self.root, "", (0, -0.86), scale=0.036, color=W.DIM, align=TextNode.ACenter
        )

    def on_show(self, **kwargs) -> None:
        profile = self.app.profile
        if profile is not None:
            W.set_text(self.who, f"Perfil: {profile.name}")
        W.set_text(self.status, self.app.tracking_status_text())


# ==========================================================================
class LevelSelectScreen(Screen):
    name = "levels"

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.05, 0.07, 0.10, 0.97))
        W.title(self.root, "Selecionar Fase", pos=(0, 0.82), scale=0.085)
        self.frame = self.track(
            W.scrolled(self.root, (-0.85, 0.85, -0.62, 0.55), (-0.82, 0.82, -1.6, 0.0), pos=(0, 0, 0.05))
        )
        self.track(W.button(self.root, "Voltar", (0.0, -0.80), lambda: self.app.goto("menu"), width=8.0))
        self._rows: list = []

    def on_show(self, **kwargs) -> None:
        for row in self._rows:
            row.destroy()
        self._rows.clear()
        unlocked = self.app.profile.unlocked_level if self.app.profile else 1
        records = self.app.records or {"levels": {}}
        canvas = self.frame.getCanvas()
        y = -0.10
        for level in CAMPAIGN:
            available = level.index <= unlocked
            best = records.get("levels", {}).get(level.index)
            goal = level.describe()
            suffix = ""
            if best and best.get("wins"):
                suffix = f"   melhor: {int(best.get('score') or 0)} pts"
            elif not available:
                suffix = "   (bloqueada)"
            text = f"{level.index:02d}. {level.name}   -   {goal}{suffix}"
            row = W.button(
                canvas,
                text,
                (0.0, y),
                (lambda i=level.index: self.app.start_level(i)) if available else None,
                width=30.0,
                scale=0.048,
                color=W.BUTTON if available else W.BUTTON_DISABLED,
                extra={"text_align": TextNode.ACenter, "state": "normal" if available else "disabled"},
            )
            self._rows.append(row)
            y -= 0.135
        self.frame["canvasSize"] = (-0.82, 0.82, min(-0.02, y), 0.0)


# ==========================================================================
class HistoryScreen(Screen):
    name = "history"

    PERIODS = ("Tudo", "7 dias", "30 dias", "90 dias")
    PERIOD_DAYS = (None, 7, 30, 90)
    MODES = ("Todos", "Endless", "Fases")
    MODE_VALUES = (None, "ENDLESS", "LEVEL")
    CHARTS = ("score", "distance", "duration", "calories", "steps", "cadence", "activity", "weight")
    CHART_LABELS = (
        "Score",
        "Distância",
        "Duração",
        "Calorias",
        "Passos",
        "Cadência",
        "Atividade",
        "Peso",
    )

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.05, 0.07, 0.10, 0.98))
        W.title(self.root, "Histórico", pos=(0, 0.88), scale=0.075)

        W.label(self.root, "Período", (-1.20, 0.74), scale=0.038, color=W.DIM)
        self.period_menu = self.track(
            W.option_menu(self.root, (-1.20, 0.66), list(self.PERIODS), 0, lambda _: self.refresh(), scale=0.042)
        )
        W.label(self.root, "Modo", (-0.78, 0.74), scale=0.038, color=W.DIM)
        self.mode_menu = self.track(
            W.option_menu(self.root, (-0.78, 0.66), list(self.MODES), 0, lambda _: self.refresh(), scale=0.042)
        )
        W.label(self.root, "Gráfico", (-0.36, 0.74), scale=0.038, color=W.DIM)
        self.chart_menu = self.track(
            W.option_menu(
                self.root, (-0.36, 0.66), list(self.CHART_LABELS), 0, lambda _: self.show_chart(), scale=0.042
            )
        )

        self.totals = W.label(self.root, "", (-1.30, 0.52), scale=0.038, color=W.TEXT, wordwrap=42)

        self.list_frame = self.track(
            W.scrolled(self.root, (-0.66, 0.66, -0.62, 0.30), (-0.64, 0.64, -2.4, 0.0), pos=(-0.68, 0, 0.06))
        )
        self.chart_image: OnscreenImage | None = None
        self.chart_holder = self.root.attachNewNode("chart")
        self.chart_holder.setPos(0.72, 0, 0.10)
        self.chart_note = W.label(
            self.root, "", (0.72, -0.52), scale=0.034, color=W.DIM, align=TextNode.ACenter
        )

        self.track(W.button(self.root, "Voltar", (-0.70, -0.82), lambda: self.app.goto("menu"), width=8.0))
        self.track(
            W.button(self.root, "Apagar tudo", (0.72, -0.82), self.app.confirm_clear_history, width=8.0, color=W.DANGER)
        )
        self._rows: list = []
        self._runs: list = []

    def on_show(self, **kwargs) -> None:
        self.refresh()

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        profile = self.app.profile
        if profile is None:
            return
        days = self.PERIOD_DAYS[self.period_menu.selectedIndex]
        mode = self.MODE_VALUES[self.mode_menu.selectedIndex]
        self._runs = self.app.runs.list(profile.id, mode=mode, since_days=days)

        totals = self.app.runs.totals(profile.id)
        W.set_text(
            self.totals,
            "{runs} partidas  |  {dist:.0f} m  |  {mins:.0f} min  |  {kcal:.0f} kcal  |  "
            "{steps} passos  |  recorde {best:.0f} pts".format(
                runs=int(totals.get("runs", 0)),
                dist=totals.get("distance", 0.0),
                mins=(totals.get("duration", 0.0) or 0) / 60.0,
                kcal=totals.get("calories", 0.0),
                steps=int(totals.get("steps", 0)),
                best=totals.get("best_score", 0.0),
            ),
        )

        for row in self._rows:
            row.destroy()
        self._rows.clear()
        canvas = self.list_frame.getCanvas()
        y = -0.08
        for run in self._runs:
            row = W.button(
                canvas,
                run.label(),
                (-0.06, y),
                lambda r=run: self.app.show_run_details(r),
                width=27.0,
                scale=0.040,
                extra={"text_align": TextNode.ACenter},
            )
            self._rows.append(row)
            delete = W.button(
                canvas,
                "X",
                (0.56, y),
                lambda r=run: self.app.delete_run(r.id),
                width=1.6,
                scale=0.040,
                color=W.DANGER,
            )
            self._rows.append(delete)
            y -= 0.11
        self.list_frame["canvasSize"] = (-0.60, 0.60, min(-0.02, y), 0.0)
        self.app.render_charts(self._runs)
        self.show_chart()

    # ------------------------------------------------------------------
    def show_chart(self) -> None:
        key = self.CHARTS[self.chart_menu.selectedIndex]
        path = self.app.chart_paths.get(key)
        if self.chart_image is not None:
            self.chart_image.destroy()
            self.chart_image = None
        if path is None or not path.exists():
            W.set_text(self.chart_note, "Gráfico indisponivel")
            return
        try:
            texture = self.app.loader.loadTexture(panda_path(path))
            ratio = texture.getYSize() / max(1, texture.getXSize())
            self.chart_image = OnscreenImage(
                image=texture, parent=self.chart_holder, scale=(0.60, 1, 0.60 * ratio)
            )
            self.chart_image.setTransparency(TransparencyAttrib.MAlpha)
            W.set_text(self.chart_note, f"{len(self._runs)} partidas no filtro atual")
        except Exception as exc:  # pragma: no cover
            log.warning("nao foi possivel exibir o grafico: %s", exc)
            W.set_text(self.chart_note, "Gráfico indisponivel")


# ==========================================================================
class SettingsScreen(Screen):
    name = "settings"

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.05, 0.07, 0.10, 0.98))
        W.title(self.root, "Configurações", pos=(0, 0.86), scale=0.075)
        s = self.app.settings

        left, right = -1.15, 0.15
        W.label(self.root, "CÂMERA E POSE", (left, 0.70), scale=0.042, color=W.ACCENT)
        self.track(
            W.button(self.root, "Escolher câmera...", (left + 0.30, 0.61), lambda: self.app.goto("camera"), width=10.0)
        )
        self.camera_note = W.label(self.root, "", (left, 0.52), scale=0.034, color=W.DIM, wordwrap=40)
        self.invert_check = self.track(
            W.checkbox(self.root, "Inverter lados (câmera espelhada)", (left, 0.43), s.invert_lateral, self.on_invert)
        )
        W.label(self.root, "Resolução de inferência", (left, 0.34), scale=0.038, color=W.DIM)
        self.inference_menu = self.track(
            W.option_menu(
                self.root,
                (left + 0.50, 0.34),
                ["288 (rápido)", "384", "480 (padrão)", "640 (preciso)"],
                {288: 0, 384: 1, 480: 2, 640: 3}.get(s.inference_width, 2),
                self.on_inference,
                scale=0.040,
                width=10,
            )
        )
        self.track(W.button(self.root, "Recalibrar agora", (left + 0.30, 0.22), self.app.start_calibration_full, width=10.0))
        self.calib_note = W.label(self.root, "", (left, 0.13), scale=0.034, color=W.DIM, wordwrap=34)

        W.label(self.root, "JOGO", (left, 0.02), scale=0.042, color=W.ACCENT)
        self.running_check = self.track(
            W.checkbox(self.root, "Modo Corrida (experimental)", (left, -0.08), s.running_locomotion, self.on_running)
        )
        W.label(
            self.root,
            "Correr parado com joelhos altos aumenta a velocidade.",
            (left + 0.04, -0.15),
            scale=0.032,
            color=W.DIM,
            wordwrap=44,
        )
        self.keyboard_check = self.track(
            W.checkbox(self.root, "Teclado como alternativa", (left, -0.24), s.keyboard_fallback, self.on_keyboard)
        )
        W.label(
            self.root,
            "Setas, espaço e ctrl controlam o jogo sem a câmera.",
            (left + 0.04, -0.31),
            scale=0.032,
            color=W.DIM,
            wordwrap=44,
        )
        self.debug_check = self.track(
            W.checkbox(self.root, "Modo debug (F3)", (left, -0.40), s.debug_mode, self.on_debug)
        )

        W.label(self.root, "VÍDEO E ÁUDIO", (right, 0.70), scale=0.042, color=W.ACCENT)
        self.fullscreen_check = self.track(
            W.checkbox(self.root, "Tela cheia (reinicie o jogo)", (right, 0.60), s.fullscreen, self.on_fullscreen)
        )
        W.label(self.root, "Imagem da câmera", (right, 0.50), scale=0.038, color=W.DIM)
        self.preview_menu = self.track(
            W.option_menu(
                self.root,
                (right + 0.46, 0.50),
                ["Desligada", "Pequena", "Média", "Grande"],
                max(0, list(CAMERA_PREVIEW_SIZES).index(s.camera_preview)),
                self.on_preview_size,
                scale=0.040,
                width=9,
            )
        )
        W.label(self.root, "Canto", (right, 0.41), scale=0.038, color=W.DIM)
        self.corner_menu = self.track(
            W.option_menu(
                self.root,
                (right + 0.46, 0.41),
                ["Inf. direito", "Inf. esquerdo", "Sup. direito", "Sup. esquerdo"],
                max(0, list(CAMERA_PREVIEW_CORNERS).index(s.camera_preview_corner)),
                self.on_preview_corner,
                scale=0.040,
                width=9,
            )
        )
        self.skeleton_check = self.track(
            W.checkbox(self.root, "Desenhar esqueleto sobre a imagem", (right, 0.32), s.camera_preview_skeleton, self.on_preview_skeleton)
        )
        self.sfx_check = self.track(
            W.checkbox(self.root, "Efeitos sonoros", (right, 0.22), s.sfx_enabled, self.on_sfx)
        )
        W.label(self.root, "Volume", (right, 0.13), scale=0.038, color=W.DIM)
        self.volume_slider = self.track(
            W.slider(self.root, (right + 0.55, 0.14), s.sfx_volume, (0.0, 1.0), self.on_volume, scale=0.30)
        )

        W.label(self.root, "PERFIL", (right, -0.02), scale=0.042, color=W.ACCENT)
        self.track(W.button(self.root, "Editar perfil", (right + 0.28, -0.12), self.app.edit_profile, width=10.0))
        self.track(W.button(self.root, "Trocar de perfil", (right + 0.28, -0.26), self.app.goto_profile_select, width=10.0))
        self.track(
            W.button(self.root, "Excluir perfil", (right + 0.28, -0.40), self.app.confirm_delete_current_profile, width=10.0, color=W.DANGER)
        )

        self.diag = W.label(self.root, "", (0, -0.50), scale=0.032, color=W.DIM, align=TextNode.ACenter, wordwrap=90)
        self.track(W.button(self.root, "Voltar", (0.0, -0.82), self.app.settings_back, width=8.0))

    # -- handlers ------------------------------------------------------
    def on_show(self, **kwargs) -> None:
        W.set_text(self.camera_note, self.app.camera_status_text())
        # F3 and the camera screen change settings behind this screen's back,
        # so the controls are re-read on every show instead of being frozen at
        # construction time.
        s = self.app.settings
        for widget, value in (
            (self.invert_check, s.invert_lateral),
            (self.running_check, s.running_locomotion),
            (self.keyboard_check, s.keyboard_fallback),
            (self.debug_check, s.debug_mode),
            (self.fullscreen_check, s.fullscreen),
            (self.skeleton_check, s.camera_preview_skeleton),
            (self.sfx_check, s.sfx_enabled),
        ):
            W.set_checkbox(widget, value)
        self.preview_menu.set(
            max(0, list(CAMERA_PREVIEW_SIZES).index(s.camera_preview)), fCommand=0
        )
        self.corner_menu.set(
            max(0, list(CAMERA_PREVIEW_CORNERS).index(s.camera_preview_corner)), fCommand=0
        )
        self.volume_slider["value"] = s.sfx_volume
        profile = self.app.profile
        if profile and profile.has_calibration():
            calib = profile.calibration
            W.set_text(
                self.calib_note,
                f"Calibração {calib.mode}, qualidade {calib.quality:.2f}, {calib.samples} amostras.",
            )
        else:
            W.set_text(self.calib_note, "Este perfil ainda não tem calibração.")
        W.set_text(self.diag, self.app.diagnostics_line())

    def on_invert(self, value) -> None:
        self.app.settings.invert_lateral = bool(value)
        self.app.recognizer.config.invert_lateral = bool(value)
        self.app.save_settings()

    def on_inference(self, _value) -> None:
        widths = (288, 384, 480, 640)
        self.app.settings.inference_width = widths[self.inference_menu.selectedIndex]
        self.app.save_settings()
        self.app.restart_pose()

    def on_running(self, value) -> None:
        self.app.settings.running_locomotion = bool(value)
        self.app.save_settings()

    def on_keyboard(self, value) -> None:
        self.app.settings.keyboard_fallback = bool(value)
        self.app.save_settings()

    def on_debug(self, value) -> None:
        self.app.settings.debug_mode = bool(value)
        self.app.debug.set_visible(bool(value))
        self.app.save_settings()

    def on_fullscreen(self, value) -> None:
        self.app.settings.fullscreen = bool(value)
        self.app.save_settings()

    def on_preview_size(self, _value) -> None:
        self.app.settings.camera_preview = CAMERA_PREVIEW_SIZES[self.preview_menu.selectedIndex]
        self.app.apply_camera_preview_settings()
        self.app.save_settings()

    def on_preview_corner(self, _value) -> None:
        self.app.settings.camera_preview_corner = CAMERA_PREVIEW_CORNERS[self.corner_menu.selectedIndex]
        self.app.apply_camera_preview_settings()
        self.app.save_settings()

    def on_preview_skeleton(self, value) -> None:
        self.app.settings.camera_preview_skeleton = bool(value)
        self.app.apply_camera_preview_settings()
        self.app.save_settings()

    def on_sfx(self, value) -> None:
        self.app.settings.sfx_enabled = bool(value)
        self.app.sounds.set_enabled(bool(value))
        self.app.save_settings()

    def on_volume(self) -> None:
        value = float(self.volume_slider["value"])
        self.app.settings.sfx_volume = value
        self.app.sounds.set_volume(value)
        self.app.save_settings()


# ==========================================================================
class ResultsScreen(Screen):
    name = "results"

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.05, 0.07, 0.10, 0.96))
        self.heading = W.title(self.root, "Resultado", pos=(0, 0.82), scale=0.09)
        self.subtitle = W.label(self.root, "", (0, 0.70), scale=0.045, color=W.DIM, align=TextNode.ACenter)
        self.left = W.label(self.root, "", (-0.80, 0.50), scale=0.042, color=W.TEXT)
        self.right = W.label(self.root, "", (0.14, 0.50), scale=0.042, color=W.TEXT)
        self.record = W.label(self.root, "", (0, -0.40), scale=0.050, color=W.OK, align=TextNode.ACenter)
        self.note = W.label(
            self.root,
            "Calorias e passos são estimativas, não medições médicas.",
            (0, -0.52),
            scale=0.032,
            color=W.DIM,
            align=TextNode.ACenter,
        )
        self.track(W.button(self.root, "Jogar de novo", (-0.45, -0.72), self.app.replay, width=9.0, color=W.OK))
        self.track(W.button(self.root, "Menu", (0.45, -0.72), lambda: self.app.goto("menu"), width=9.0))

    def on_show(self, title="Resultado", subtitle="", metrics=None, record=False, **kwargs) -> None:
        W.set_text(self.heading, title)
        W.set_text(self.subtitle, subtitle)
        if metrics is None:
            return
        m = metrics
        minutes, seconds = divmod(int(m.duration), 60)
        left = "\n".join(
            [
                f"Score:             {int(m.score)}",
                f"Distância:         {m.distance:.0f} m",
                f"Duração:           {minutes:d}:{seconds:02d}",
                f"Vidas perdidas:    {m.lives_lost}",
                f"Desviados:         {m.obstacles_dodged}",
                f"Atingidos:         {m.obstacles_hit}",
                f"Melhor combo:      {m.best_combo}",
            ]
        )
        source = "detectados" if m.steps_source == "detected" else "estimados"
        right = "\n".join(
            [
                f"Calorias:          {m.calories:.0f} kcal",
                f"Passos:            {m.steps} ({source})",
                f"Cadência:          {m.cadence_spm:.0f} passos/min",
                f"Vel. média:        {m.avg_speed * 3.6:.0f} km/h",
                f"Saltos:            {m.jumps}",
                f"Agachamentos:      {m.squats}",
                f"Mov. laterais:     {m.lateral_moves}",
            ]
        )
        W.set_text(self.left, left)
        W.set_text(self.right, right)
        W.set_text(self.record, "NOVO RECORDE!" if record else "")


# ==========================================================================
class ConfirmDialog(Screen):
    name = "confirm"

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.02, 0.03, 0.05, 0.80))
        W.panel(self.root, (-0.80, 0.80, -0.34, 0.34), pos=(0, 0, 0.0))
        self.text = W.label(self.root, "", (0, 0.16), scale=0.050, color=W.TEXT, align=TextNode.ACenter, wordwrap=28)
        self.track(W.button(self.root, "Confirmar", (-0.34, -0.18), self._yes, width=8.0, color=W.DANGER))
        self.track(W.button(self.root, "Cancelar", (0.34, -0.18), self._no, width=8.0))
        self._on_yes = None
        self._return_to = "menu"

    def on_show(self, message="", on_yes=None, return_to="menu", **kwargs) -> None:
        W.set_text(self.text, message)
        self._on_yes = on_yes
        self._return_to = return_to

    def _yes(self) -> None:
        # Act first, then navigate: the destination screen reads the data in
        # on_show(), so navigating first would repopulate it from the state
        # the action is about to change.
        callback, self._on_yes = self._on_yes, None
        if callback:
            callback()
        self.app.goto(self._return_to)

    def _no(self) -> None:
        self._on_yes = None
        self.app.goto(self._return_to)


# ==========================================================================
class RunDetailsScreen(Screen):
    name = "run-details"

    def build(self) -> None:
        W.panel(self.root, (-2.0, 2.0, -1.0, 1.0), color=(0.05, 0.07, 0.10, 0.98))
        self.heading = W.title(self.root, "Partida", pos=(0, 0.82), scale=0.075)
        self.body = W.label(self.root, "", (-0.62, 0.62), scale=0.040, color=W.TEXT)
        self.track(W.button(self.root, "Voltar", (-0.35, -0.78), lambda: self.app.goto("history"), width=8.0))
        self.track(W.button(self.root, "Excluir partida", (0.35, -0.78), self._delete, width=9.0, color=W.DANGER))
        self._run = None

    def on_show(self, run=None, **kwargs) -> None:
        self._run = run
        if run is None:
            return
        when = run.when.astimezone().strftime("%d/%m/%Y %H:%M")
        mode = f"Fase {run.level_index}" if run.level_index else "Endless"
        W.set_text(self.heading, f"{mode}  -  {when}")
        minutes, seconds = divmod(int(run.duration), 60)
        lines = [
            f"Resultado:        {run.result}",
            f"Score:            {int(run.score)}",
            f"Distância:        {run.distance:.0f} m",
            f"Duração:          {minutes}:{seconds:02d}",
            f"Vidas perdidas:   {run.lives_lost}",
            f"Desviados:        {run.obstacles_dodged}",
            f"Atingidos:        {run.obstacles_hit}",
            f"Passos:           {run.steps} ({'detectados' if run.steps_source == 'detected' else 'estimados'})",
            f"Cadência:         {run.cadence_spm:.0f} passos/min",
            f"Calorias:         {run.calories:.0f} kcal",
            f"Vel. média/max:   {run.avg_speed * 3.6:.0f} / {run.max_speed * 3.6:.0f} km/h",
            f"Saltos:           {run.jumps}",
            f"Agachamentos:     {run.squats}",
            f"Mov. laterais:    {run.lateral_moves}",
            f"Melhor combo:     {run.best_combo}",
            f"Tracking perdido: {run.tracking_lost_events}x ({run.tracking_lost_time:.0f}s)",
        ]
        W.set_text(self.body, "\n".join(lines))

    def _delete(self) -> None:
        if self._run is not None:
            self.app.delete_run(self._run.id)
        self.app.goto("history")
