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

from LMSTools import LMSServer

from lmsdisplay import display, screensaver, transitions, util
from lmsdisplay.Clocks import AnalogClock

from icecream import ic

class AnalogClockScreenSaver(screensaver.ArtMixin, screensaver.ScreenSaver):
    def __init__(self, display: display.Display, brightness: int, adjuster: util.ImageAdjuster, covers: bool, server: LMSServer, timezone: tzinfo, aclock_args):
        super().__init__(display, brightness, adjuster, server=server)
        self.clock = AnalogClock(display.size(), seconds=False, **aclock_args)
        self.timezone = timezone
        self.server = server
        self.covers = covers

    def run(self):
        ic("Staring AnalogClockScreenSaver")
        self.stopped = False
        next_img = None
        last_img = None

        while not self.stopped:
            now = datetime.now(tz=self.timezone).time()
            # Use the adjuster here?
            clk_img = self.adjust_image(self.clock.draw(now.hour, now.minute, now.second).resize(self.display.imgsize))
            self.display.set_overlay(clk_img)
            if self.covers:
                last_img = next_img
                album = self.random_album()
                track_id = album.get("artwork_track_id", -1)
                art = self.get_art(track_id)
                next_img = self.adjust_image(art) if art else None
            self.display.transition(last_img, next_img, transitions.TransitionTypes.Fade)
            #self.display.show_artwork(art)

            s = 60 - now.second
            self.stop_event.wait(timeout=s)
            self.stop_event.clear()

        self.display.set_overlay(None)
        self.display.transition(next_img, None, transitions.TransitionTypes.Fade)
        ic("Screensaver Done")
