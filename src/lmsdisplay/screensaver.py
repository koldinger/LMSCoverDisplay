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

import random
import threading
import time
import zoneinfo
from datetime import datetime, tzinfo
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin
import importlib.resources

import requests
from icecream import ic
from LMSTools import LMSServer
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

from lmsdisplay import display, transitions, util, aclock, pclock

ic.configureOutput(includeContext=True)
#from imgcat import imgcat

BLANK = Image.new("RGB", (64, 64), color=(0, 0, 0))

class ScreenSaver:
    def __init__(self, display: display.Display, brightness: float):
        self.stopped = False
        self.stop_event = threading.Event()
        self.brightness = brightness
        self.display = display

    def stop(self):
        self.stopped = True
        self.stop_event.set()

    def run(self):
        pass

class ArtMixin:
    """ Mixin to retrieve album covers (art) from the server, usually for random albums. """

    def __init__(self, *args, server: LMSServer, **kwargs):
        self.server = server
        super().__init__(*args, **kwargs)

    def num_albums(self):
        resp = self.server.request(params="info total albums ?")
        return resp["_albums"]

    def album(self, number):
        # TODO:: replace the 'j' with the appropriate LMSTags value
        resp = self.server.request(params=["albums", number, 1, "tags:j"])
        return resp["albums_loop"][0]

    def random_album(self):
        num = random.randint(0, self.num_albums())
        album = self.album(num)
        return album

    def get_art(self, track_id) -> Image.Image:
        url = urljoin(self.server.url, f"music/{track_id}/cover.jpg")
        resp = requests.get(url, timeout=(5, 10))
        img = Image.open(BytesIO(resp.content)) if resp.status_code == requests.codes["ok"] else None
        return img

class CoversScreenSaver(ArtMixin, ScreenSaver):
    def __init__(self, display: display.Display, brightness: float, server: LMSServer, display_time: int, frame_delay: float, adjuster: util.ImageAdjuster):
        super().__init__(display, brightness, server=server)
        self.frame_delay = frame_delay
        self.pause_delta = display_time
        self.display_time = display_time
        self.server = server
        self.adjuster = adjuster
        self.blank = self.adjuster.adjustImage(BLANK)


    def run(self):
        self.stopped = False
        ic("Covers Starting")
        changetime = time.monotonic()
        waittime = min(10.0, self.display_time)

        last_img = self.blank

        while not self.stopped:
            now = time.monotonic()
            ic(now, changetime, now >= changetime)

            if now >= changetime:
                # Suppress all exceptions.  If anything goes wrong, just go round the loop again.
                try:
                    album = self.random_album()
                    track_id = album.get("artwork_track_id", -1)
                    ic(album)
                    art = self.get_art(track_id)
                    if not art:
                        ic("No art")
                        continue

                    next_img = self.adjuster.adjustImage(art)
                    if self.brightness < 1:
                        next_img = ImageEnhance.Brightness(next_img).enhance(self.brightness)
                    self.display.transition(last_img, next_img, transitions.TransitionTypes.PageTurn)
                    changetime = time.monotonic() + self.pause_delta
                    ic(time.monotonic(), self.pause_delta, changetime, waittime)
                    last_img = next_img
                except Exception:
                    self.display.refresh()
            else:
                self.display.refresh()

            # now wait for appropriate time, unless we're woken up.
            self.stop_event.wait(timeout=waittime)
            self.stop_event.clear()

        ic()
        self.display.transition(last_img, self.adjuster.adjustImage(BLANK), transitions.TransitionTypes.PageTurn)
        ic("Screensaver Done")


class DigitalClockScreenSaver(ScreenSaver):
    def __init__(self, display: display.Display, brightness: float, time_fmt: int, date: bool, font: str, color: str|tuple , timezone: tzinfo, adjuster: util.ImageAdjuster):
        super().__init__(display, brightness)
        ic(display, brightness, time_fmt, date, font, date, color, timezone, adjuster)
        self.adjuster = adjuster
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
        last_img = self.adjuster.adjustImage(BLANK)
        images = []

        trans = transitions.TransitionTypes.Fade

        while not self.stopped:
            now = datetime.now(self.timezone)

            # If the minute has chnaged, update the screen.
            if now.minute != minute:
                ic("Updating time", now)
                minute = now.minute
                images = [Image.new("RGB", (200, 200), color="black") for i in range(0, 2)]

                # Generate 2 images, one with a colon, one without.
                for i, fmt in enumerate(self.formats):
                    clk_img = self.makeClockImage(now, fmt)
                    images[i] = self.adjuster.adjustImage(clk_img)

                    if self.brightness < 1:
                        images[i] = ImageEnhance.Brightness(images[i]).enhance(self.brightness)

            n = self.display.transition(last_img, images[0], trans, frames=5)
            trans = transitions.TransitionTypes.Instant
            s = max((1.0 - (n * self.display.frame_delay)), 0)
            # sleep, using time.sleep becoause we don't wat to be interrupted here
            time.sleep(s)
            n = self.display.transition(last_img, images[1], trans, frames=5)
            last_img = images[1]
            self.stop_event.wait(timeout=s)
            self.stop_event.clear()

        self.display.transition(last_img, BLANK, transitions.TransitionTypes.Fade)
        ic("Screensaver Done")

class AnalogClockScreenSaver(ArtMixin, ScreenSaver):
    def __init__(self, display: display.Display, brightness: int, covers: bool, server: LMSServer, timezone: tzinfo, adjuster, aclock_args):
        super().__init__(display, brightness, server=server)
        self.clock = aclock.AnalogClock(display.size(), seconds=False, **aclock_args)
        self.timezone = timezone
        self.adjuster = adjuster
        self.server = server
        self.covers = covers
        self.blank = self.adjuster.adjustImage(BLANK)


    def run(self):
        ic("Staring AnalogClockScreenSaver")
        self.stopped = False
        next_img = self.blank
        last_img = self.blank

        while not self.stopped:
            now = datetime.now(tz=self.timezone).time()
            # Use the adjuster here?
            clk_img = self.clock.draw(now.hour, now.minute, now.second).resize(self.display.imgsize)
            self.display.set_overlay(clk_img)
            if self.covers:
                last_img = next_img
                album = self.random_album()
                track_id = album.get("artwork_track_id", -1)
                art = self.get_art(track_id)
                next_img = self.adjuster.adjustImage(art) if art else self.blank
            self.display.transition(last_img, next_img, transitions.TransitionTypes.Fade)
            #self.display.show_artwork(art)

            s = 60 - now.second
            self.stop_event.wait(timeout=s)
            self.stop_event.clear()

        self.display.set_overlay(None)
        self.display.transition(next_img, None, transitions.TransitionTypes.Fade)
        ic("Screensaver Done")

class PolarClockScreenSover(ScreenSaver):
    def __init__(self, display: display.Display, brightness: int, timezone: tzinfo, adjuster, seconds=True, date=False, dow=True, time=True):
        super().__init__(display, brightness)
        self.clock = pclock.PolarClock((512, 512), timezone=timezone, show_seconds=seconds, show_date=date, show_dow=dow, show_time=True)
        self.seconds = seconds
        self.timezone = timezone
        self.adjuster = adjuster
        self.blank = self.adjuster.adjustImage(BLANK)

    def run(self):
        ic("Staring PolarClockScreensaver")
        self.stopped = False

        clk_img = self.adjuster.adjustImage(self.clock.draw_now())
        self.display.transition(self.blank, clk_img, transitions.TransitionTypes.Fade)
        last_img = clk_img

        while not self.stopped:
            # Use the adjuster here?
            now = datetime.now(tz=self.timezone)
            clk_img = self.adjuster.adjustImage(self.clock.draw_datetime(now))
            self.display.transition(last_img, clk_img, transitions.TransitionTypes.Fade, frames=5)
            #self.display.show_artwork(art)
            last_img = clk_img

            timeout = 1 if self.seconds else 60 - now.second
            self.stop_event.wait(timeout=timeout)
            self.stop_event.clear()

        self.display.transition(last_img, None, transitions.TransitionTypes.Fade)
        ic("Screensaver Done")

if __name__ == "__main__":
    from types import SimpleNamespace
    def run_saver(saver):
        t = threading.Thread(target=saver.run, daemon=True)
        t.start()
        time.sleep(65)
        saver.stop()
        t.join()

    tz = zoneinfo.ZoneInfo("America/Los_Angeles")
    server = LMSServer()
    #display = display.FlashenDisplay("localhost", 1337, 64, 64, 0)
    config = {
        "host": "localhost",
        "port": 1337,
    }
    disp = display.FlashenDisplay([], 25, 0.05, (64, 64), 0, SimpleNamespace(**config))
    adjuster = util.ImageAdjuster(1.0, 1.0, 64)
    #s = CoversScreenSaver(disp, 1.0, server, 5, 0.05, adjuster)
    #run_saver(s)
    #s = DigitalClockScreenSaver(disp, 1.0, 12, True, "regular", "red", tz, adjuster)
    #run_saver(s)
    #s = AnalogClockScreenSaver(disp, 1.0, 12, "bolditalic", adjuster)
    #run_saver(s)
    s = PolarClockScreenSaver(disp, 1.0, adjuster)
    run_saver(s)
