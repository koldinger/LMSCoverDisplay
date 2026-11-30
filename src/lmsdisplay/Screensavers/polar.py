# vim: set et sw=4 sts=4 fileencoding=utf-8:
#
# Copyright 2025-2026, Eric Koldinger, All Rights Reserved.
# kolding@washington.edu
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
#     * Redistributions of source code must retain the above copyright
#       notice, this list of conditions and the following disclaimer.
#     * Redistributions in binary form must reproduce the above copyright
#       notice, this list of conditions and the following disclaimer in the
#       documentation and/or other materials provided with the distribution.
#     * Neither the name of the copyright holder nor the
#       names of its contributors may be used to endorse or promote products
#       derived from this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.

from datetime import datetime, tzinfo

from icecream import ic

from lmsdisplay import display, screensaver, transitions, util
from lmsdisplay.Clocks import PolarClock

class PolarClockScreenSaver(screensaver.ScreenSaver):
    def __init__(self,
                 display: display.Display,
                 brightness: float,
                 timezone: tzinfo,
                 adjuster: util.ImageAdjuster,
                 show_seconds=True,
                 show_date=False,
                 show_dow=True,
                 show_time=True):

        super().__init__(display, brightness, adjuster)
        self.clock = PolarClock((512, 512), timezone=timezone, show_seconds=show_seconds, show_date=show_date, show_dow=show_dow, show_time=show_time)
        self.seconds = show_seconds
        self.timezone = timezone

    def run(self):
        ic("Staring PolarClockScreensaver")
        self.stopped = False

        clk_img = self.adjust_image(self.clock.draw_now())

        self.display.transition(None, clk_img, transitions.TransitionTypes.Fade)
        last_img = clk_img

        while not self.stopped:
            # Use the adjuster here?
            now = datetime.now(tz=self.timezone)
            clk_img = self.adjust_image(self.clock.draw_datetime(now))

            self.display.transition(last_img, clk_img, transitions.TransitionTypes.Fade, frames=5)
            #self.display.show_artwork(art)
            last_img = clk_img

            timeout = 1 if self.seconds else 60 - now.second
            self.stop_event.wait(timeout=timeout)
            self.stop_event.clear()

        self.display.transition(last_img, None, transitions.TransitionTypes.Fade)
        ic("Screensaver Done")
