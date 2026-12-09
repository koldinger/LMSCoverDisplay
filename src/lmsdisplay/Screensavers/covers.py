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

import time

from icecream import ic
from LMSTools import LMSServer
from PIL import ImageEnhance

from lmsdisplay import display, transitions, util, screensaver

ic.configureOutput(includeContext=True)
#from imgcat import imgcat

class CoversScreenSaver(screensaver.ArtMixin, screensaver.ScreenSaver):
    def __init__(self, display: display.Display, brightness: float, server: LMSServer, display_time: int, frame_delay: float, adjuster: util.ImageAdjuster):
        super().__init__(display, brightness, adjuster, server=server)
        self.frame_delay = frame_delay
        self.pause_delta = display_time
        self.display_time = display_time
        self.server = server


    def run(self):
        self.stopped = False
        ic("Covers Starting")
        changetime = time.monotonic()
        waittime = min(10.0, self.display_time)

        last_img = None

        while not self.stopped:
            now = time.monotonic()
            ic(now, changetime, now >= changetime)

            if now >= changetime:
                # Suppress all exceptions.  If anything goes wrong, just go round the loop again.
                try:
                    album = self.random_album()
                    track_id = album.get("artwork_track_id", -1)
                    art = self.get_art(track_id)
                    ic(track_id, art)
                    if not art:
                        ic("No art")
                        continue

                    next_img = self.adjust_image(art)
                    ic(last_img, next_img)
                    self.display.transition(last_img, next_img, transitions.TransitionTypes.PageTurn)
                    changetime = time.monotonic() + self.pause_delta
                    ic(time.monotonic(), self.pause_delta, changetime, waittime)
                    last_img = next_img
                except Exception as e:
                    print(f"{type(e)}: {e}")
                    self.display.refresh()
            else:
                self.display.refresh()

            # now wait for appropriate time, unless we're woken up.
            self.stop_event.wait(timeout=waittime)
            self.stop_event.clear()

        ic()
        self.display.transition(last_img, None, transitions.TransitionTypes.PageTurn)
        ic("Screensaver Done")
