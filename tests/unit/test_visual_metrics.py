from app.domain.metrics import FrameObservation, summarise_visual


def _obs(pattern: str, brightness: float = 100.0, similarity: float = 0.5) -> tuple[FrameObservation, ...]:
    """'F' = teacher's face visible, '.' = not; one frame every 30 s."""
    return tuple(
        FrameObservation(i * 30.0, True, brightness, similarity) if c == "F"
        else FrameObservation(i * 30.0, False)
        for i, c in enumerate(pattern)
    )


def test_face_visible_ratio_and_longest_absence():
    m = summarise_visual(_obs("FF...F..FF"), teacher_tile_found=True, min_face_frames=1)
    assert m.frames == 10 and m.face_visible_ratio == 0.5
    assert (m.longest_absence.start, m.longest_absence.seconds) == (60.0, 90.0)


def test_absence_at_the_end_is_counted():
    m = summarise_visual(_obs("FF...."), teacher_tile_found=True, min_face_frames=1)
    assert (m.longest_absence.start, m.longest_absence.seconds) == (60.0, 120.0)


def test_no_absence_when_face_always_visible():
    assert summarise_visual(_obs("FFFF"), teacher_tile_found=True, min_face_frames=1).longest_absence is None


def test_brightness_and_background_need_enough_face_frames():
    few = summarise_visual(_obs("FFF......."), teacher_tile_found=True, background_similarity=0.9,
                           min_face_frames=10)
    assert few.face_brightness_median is None and few.background_similarity is None
    many = summarise_visual(_obs("F" * 12, brightness=80), teacher_tile_found=True, background_similarity=0.6)
    assert many.face_brightness_median == 80 and many.background_similarity == 0.6


def test_no_frames():
    m = summarise_visual((), teacher_tile_found=False)
    assert m.frames == 0 and m.face_visible_ratio == 0.0 and m.longest_absence is None
