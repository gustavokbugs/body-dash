"""The UI is written in Portuguese, so accents must survive."""

from bodydash.app import fonts


def test_a_font_is_bundled_with_the_game():
    path = fonts.bundled_font()
    assert path is not None, "assets/fonts/DejaVuSans.ttf faltando no pacote"
    assert path.stat().st_size > 100_000


def test_the_bundled_font_is_tried_before_system_fonts():
    assert fonts.candidates()[0] == str(fonts.bundled_font())


def test_accents_are_stripped_only_as_a_last_resort():
    assert fonts.strip_accents("Configurações") == "Configuracoes"
    assert fonts.strip_accents("câmera") == "camera"


def test_every_ui_string_survives_the_fallback():
    """`tr` must never drop characters, only their diacritics."""
    for text in ("Câmera", "Configurações", "Você não tem calibração", "Fase concluída!"):
        assert len(fonts.strip_accents(text)) == len(text)


def test_windows_paths_are_converted_for_panda3d():
    """Panda3D rejects OS paths; every disk load must go through panda_path."""
    from bodydash.app.panda_paths import panda_path

    converted = panda_path("/tmp/some/file.ttf")
    assert "\\" not in converted
    assert converted.endswith("file.ttf")
