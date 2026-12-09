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
from PIL import Image, ImageEnhance

from lmsdisplay import display, util
from lmsdisplay.Screensavers import *

ic.configureOutput(includeContext=True)
#from imgcat import imgcat

class ScreenSaver:
    def __init__(self, display: display.Display, brightness: float|None, adjuster: util.ImageAdjuster):
        self.stopped = False
        self.stop_event = threading.Event()
        self.brightness = brightness
        self.display = display
        self.adjuster = adjuster

    def adjust_image(self, img: Image.Image) -> Image.Image:
        if self.adjuster:
            img = self.adjuster.adjustImage(img)

        if self.brightness:
            # Wish there was some way to cache this.
            img = ImageEnhance.Brightness(img).enhance(self.brightness)

        return img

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
