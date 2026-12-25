"""Test the built GTK selector's clock math without creating a display or a window."""
from pathlib import Path
from types import SimpleNamespace as NS
import math
import os
import sys
import unittest
from unittest.mock import patch

for display in ('DISPLAY', 'WAYLAND_DISPLAY', 'WAYLAND_SOCKET'):
    os.environ.pop(display, None)
os.environ.update(GSETTINGS_BACKEND='memory', GDK_BACKEND='x11', GTK_A11Y='none')
import gi
for name, version in [('Adw', '1'), ('Gtk', '4.0'), ('Gdk', '4.0'),
                      ('PangoCairo', '1.0'), ('Graphene', '1.0')]:
    gi.require_version(name, version)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'build/desktop-widgets-next@local/studio'))
import controls


class Motion(unittest.TestCase):
    def setUp(self):
        self.hc = False
        manager = NS(get_high_contrast=lambda: self.hc)
        style = NS(StyleManager=NS(get_default=lambda: manager))
        patcher = patch.object(controls, 'Adw', style)
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def bar():
        b = NS(last=0, p=0., target=2, touch=None, dragged=False, v=0.,
               opening=0., ring=0., landing_due=True, tick=1, labels=[],
               reduced=lambda: False, light=NS(queue_draw=lambda: None))
        b.animate_labels = b.labels.append
        return b

    @staticmethod
    def step(b, time_us):
        return controls.Segments.step(b, None, NS(get_frame_time=lambda: time_us))

    def test_equal_elapsed_at_refresh_rates_and_reversal(self):
        """Jitter must not alter physical position or velocity at a shared instant."""
        samples = []
        for hz in (60, 120, 144, 240):
            b = self.bar()
            trajectory = []
            for i in range(1, hz // 4 + 1):
                if i == hz // 12 + 1:
                    b.target = 0
                self.assertTrue(self.step(b, round(i * 1e6 / hz)))
                if i % (hz // 12) == 0:
                    trajectory.extend([b.p, b.v])
            samples.append(trajectory)
        for sample in samples[1:]:
            for value, expected in zip(sample, samples[0]):
                self.assertAlmostEqual(value, expected, places=9)

    def test_landing_is_once_and_does_not_rearm_on_spring_return(self):
        for hz in (60, 120, 144, 240):
            b = self.bar()
            peaks = 0
            for index in range(1, hz):
                last = b.ring
                moving = self.step(b, round(index * 1e6 / hz))
                peaks += b.ring > last
                if not moving:
                    break
            self.assertEqual(peaks, 1)
            self.assertFalse(b.landing_due)
            self.assertEqual((b.tick, b.ring, b.p, b.v, b.opening), (0, 0, b.target, 0, 0))
            self.assertFalse(b.labels[-1])
            self.assertTrue(any(b.labels))

    def test_delayed_and_irregular_frames_finish_without_duplicate_flare(self):
        b = self.bar()
        times = [8333, 17111, 24980, 58600, 299127, 470100, 512451]
        times.extend(range(520000, 1300000, 8333))
        peaks = 0
        for ts in times:
            last = b.ring
            moving = self.step(b, ts)
            peaks += b.ring > last
            self.assertTrue(all(math.isfinite(v) for v in (b.p, b.v, b.opening, b.ring)))
            if not moving:
                break
        self.assertEqual(peaks, 1)
        self.assertEqual((b.tick, b.p, b.v), (0, b.target, 0))

    def test_high_contrast_and_motion_disabled_during_gesture(self):
        b = self.bar()
        self.hc = True
        b.touch, b.dragged, b.goal = 2, True, .8
        self.assertTrue(self.step(b, 8333))
        self.assertFalse(b.labels[-1])
        b.reduced = lambda: True
        self.assertFalse(self.step(b, 16667))
        self.assertFalse(b.labels[-1])
        self.assertEqual((b.tick, b.p, b.ring, b.opening), (0, b.target, 0, 0))

    def test_fade_respects_fast_slow_and_backward_clocks(self):
        for hz in (60, 120, 144, 240):
            interval = round(1e6 / hz)
            clock = NS(get_refresh_info=lambda now: (interval, 0))
            self.assertEqual(controls.frame_delta(clock, interval, 0), interval)
            self.assertEqual(controls.frame_delta(clock, 250000, 0), 2*interval)
            self.assertEqual(controls.frame_delta(clock, 19, 45), 0)


if __name__ == '__main__':
    unittest.main()

