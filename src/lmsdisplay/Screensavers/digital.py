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

import importlib.resources
import time
from datetime import datetime, tzinfo

from PIL import Image, ImageDraw, ImageFont, ImageEnhance

from lmsdisplay import display, transitions, util, screensaver
from icecream import ic

class DigitalClockScreenSaver(screensaver.ScreenSaver):
    def __init__(self, display: display.Display, brightness: float, adjuster: util.ImageAdjuster, time_fmt: int, date: bool, font: str, color: str|tuple , timezone: tzinfo):
        super().__init__(display, brightness, adjuster)
        ic(display, brightness, time_fmt, date, font, date, color, timezone, adjuster)
        self.formats = ["%-I:%M", "%-I %M"] if time_fmt == 12 else ["%-H:%M", "%-H %M"]
        self.timezone = timezone
        self.color = color

        # Change the format name from something like bold-italic to BoldItalic
        style = font.title ().replace("_", "")
        fontfamily = "DSEG7Modern"
        fontname = f"{fontfamily}-{style}.woff2"
        fontpath = importlib.resources.files("lmsdisplay").joinpath("fonts").joinpath(fontname)
        #fontpath = Path("./test/Source_Sans_3/static") / fontname
        self.font = ImageFont.truetype(fontpath, 48)
        self.date = date
        self.datefont = ImageFont.truetype(fontpath, 20)

    def makeClockImage(self, now: datetime, fmt: str):
        img = Image.new("RGB", (200, 200), color="black")
        drw = ImageDraw.Draw(img)
        txt = now.strftime(fmt)
        drw.text((100, 100), txt, fill=self.color, font=self.font, anchor="mm")

        if self.date:
            txt = now.strftime("%D")
            drw.text((100, 150), txt, fill=self.color, font=self.datefont, anchor="mm")

        return img


    def run(self):
        self.stopped = False
        ic("DigitalClock Starting")
        minute = -1
        last_img = None
        images = []

        trans = transitions.TransitionTypes.Fade

        while not self.stopped:
            now = datetime.now(self.timezone)

            # If the minute has chnaged, update the screen.
            if now.minute != minute:
                ic("Updating time", now)
                minute = now.minute
                images = []

                # Generate 2 images, one with a colon, one without.
                for fmt in self.formats:
                    clk_img = self.makeClockImage(now, fmt)
                    images.append(self.adjust_image(clk_img))

            n = self.display.transition(last_img, images[0], trans, frames=5)
            trans = transitions.TransitionTypes.Instant
            s = max((1.0 - (n * self.display.frame_delay)), 0)
            # sleep, using time.sleep becoause we don't wat to be interrupted here
            time.sleep(s)
            n = self.display.transition(last_img, images[1], trans, frames=5)
            last_img = images[1]
            self.stop_event.wait(timeout=s)
            self.stop_event.clear()

        self.display.transition(last_img, None, transitions.TransitionTypes.Fade)
        ic("Screensaver Done")
