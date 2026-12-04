"""Tests the shared angle maths and the 'is a person really in view?' checks."""
import numpy as np
import pytest

import plank_coach
import single_leg_stance_coach as base
import squat_coach
import walking_coach
from conftest import plank_pose, squat_pose, standing_pose


def test_angle_3pts():
    a = lambda *p: np.array(p, dtype=float)
    assert base.angle_3pts(a(1, 0), a(0, 0), a(0, 1)) == pytest.approx(90.0)    # right angle
    assert base.angle_3pts(a(-1, 0), a(0, 0), a(1, 0)) == pytest.approx(180.0)  # locked knee
    assert base.angle_3pts(a(1, 0), a(0, 0), a(1, 1)) == pytest.approx(45.0)
    # A landmark stacked on the joint has no direction; 180 ("straight") is the safe default.
    assert base.angle_3pts(a(0.5, 0.5), a(0.5, 0.5), a(1, 1)) == 180.0


def test_person_in_view_checks():
    standing_checks = (
        base.is_valid_standing_person,
        walking_coach.is_valid_walking_person,
        squat_coach.is_valid_standing_squat_person,
    )
    for check in standing_checks + (plank_coach.is_valid_horizontal_plank,):
        assert check(None) is False

    standing, plank = standing_pose(), plank_pose()
    for check in standing_checks:
        assert check(standing)
        assert not check(plank)
    assert plank_coach.is_valid_horizontal_plank(plank)
    assert not plank_coach.is_valid_horizontal_plank(standing)

    # The squat check is looser so a deep squat is not "lost".
    assert squat_coach.is_valid_standing_squat_person(squat_pose(knee_flex_deg=100, torso_lean_deg=30))

    standing.vis[:] = 0.2   # MediaPipe unsure where the body is
    for check in standing_checks:
        assert not check(standing)
