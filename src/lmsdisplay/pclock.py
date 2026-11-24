# vim: set et sw=4 sts=4 fileencoding=utf-8:
#
# Copyright 2026, Eric Koldinger, All Rights Reserved.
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
#
from datetime import datetime, tzinfo
from calendar import monthrange

from PIL import Image, ImageDraw

from icecream import ic
ic.configureOutput(includeContext=True)
#from imgcat import imgcat

type Color = str|tuple[int, int, int]|tuple[int,int,int,int]
type Number = int|float
type OptColor = Color|None
type OptInt = int|None
type OptNumber = Number|None

def daysInMonth(year, month) -> int:
    data = monthrange(year, month)
    return data[1]

class PolarClock:
    def __init__(self,
                 size = tuple[int, int],
                 *,
                 timezone: tzinfo|None = None,
                 show_time: bool = True,
                 show_seconds: bool = True,
                 show_date: bool = True,
                 show_dow: bool = True,
                 mo_color: Color = "red",
                 dy_color: Color = "blue",
                 dw_color: Color = "green",
                 hr_color: Color = "cyan",
                 mn_color: Color = "magenta",
                 sc_color: Color = "yellow",
                 hours_12: bool = True,
                 ):

        self.size = size
        self.timezone = timezone
        self.time = show_time
        self.seconds = show_seconds
        self.dow = show_dow
        self.date = show_date
        self.mo_color = mo_color
        self.dy_color = dy_color
        self.dw_color = dw_color
        self.hr_color = hr_color
        self.mn_color = mn_color
        self.sc_color = sc_color
        self.hours_12 = hours_12

    def box(self, ratio):
        x, y = self.size
        ratio = 1.0 - ratio
        in_x = int(ratio * x / 2)
        in_y = int(ratio * y / 2)

        box = ((in_x, in_y), (x-in_x, y-in_y))
        return box

    def draw(self, year: int, month: int, day: int, hours:int, minutes:int, seconds:int) -> Image.Image:
        """ Draw the clock for the time specified. """
        TOP = 270

        def mk_angle(ratio):
            angle = (int(ratio * 360) + TOP) % 360
            if angle == TOP:
                angle = angle + 360
            return angle

        mo_angle = mk_angle(month / 12)
        dy_angle = mk_angle(day / daysInMonth(year, month))
        wd_angle = mk_angle(datetime(year, month, day, hours, minutes, seconds).isoweekday() / 7)
        hr_angle = mk_angle((hours % 12) / 12) if self.hours_12 else mk_angle(hours / 24)
        mn_angle = mk_angle(minutes / 60)
        sc_angle = mk_angle(seconds / 60)

        image = Image.new("RGB", self.size, color="black")
        line_width = int(.045 * self.size[0])

        canvas = ImageDraw.Draw(image)
        ratio = 1.0
        if self.date:
            canvas.arc(self.box(ratio := ratio-.1), TOP, mo_angle, fill="red", width=line_width)
            canvas.arc(self.box(ratio := ratio-.1), TOP, dy_angle, fill="blue", width=line_width)
        if self.dow:
            canvas.arc(self.box(ratio := ratio-.1), TOP, wd_angle, fill="green", width=line_width)
        if self.time:
            canvas.arc(self.box(ratio := ratio-.1), TOP, hr_angle, fill="cyan", width=line_width)
            canvas.arc(self.box(ratio := ratio-.1), TOP, mn_angle, fill="magenta", width=line_width)
            if self.seconds:
                canvas.arc(self.box(ratio := ratio-.1), TOP, sc_angle, fill="yellow", width=line_width)
        return image

    def draw_now(self) -> Image.Image:
        """ Convienience method.   Draw the curret time. """
        now = datetime.now(self.timezone)
        return self.draw(now.year, now.month, now.day, now.hour, now.minute, now.second)

    def draw_datetime(self, now: datetime) -> Image.Image:
        """ Draw a time based on a time passed in. """
        return self.draw(now.year, now.month, now.day, now.hour, now.minute, now.second)

if __name__ == "__main__":
    from imgcat import imgcat
    clock = PolarClock((512, 512), show_seconds=True, show_date=True, show_dow=False)
    now = datetime.now()
    print(now)
    #i = clock.draw_now()
    #i = clock.draw(11, 5, 0)
    i = clock.draw_now()
    imgcat(i)
    imgcat(i.resize((64, 64)))

    # i = clock.draw_time(now)
    # imgcat(i)
    # i = clock.draw(12, 32, 45)
    # imgcat(i)
    # imgcat(i.resize((128, 128)))

